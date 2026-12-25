# -*- coding: utf-8 -*-
"""瀑布图视口。行进场、收起、刻度和播放头共享组件时钟。"""

from dataclasses import dataclass, field
from math import ceil

from PySide6.QtCore import QElapsedTimer, QEvent, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QScrollBar, QWidget
from shiboken6 import isValid

from ..i18n import bind_text, default_text, tr, watch
from ..theme import T, set_property
from ..tokens import DENSITY_PROFILES
from ._motion import MotionMixin, Spring, unit
from ._trace_model import TraceModel, finite
from ._trace_paint import TracePaint, VisibleRow


@dataclass(slots=True)
class _RowMotion:
    amount: Spring = field(default_factory=lambda: Spring(damping=24))
    emphasis: Spring = field(default_factory=lambda: Spring(1))


class TraceView(TracePaint, MotionMixin, QWidget):
    position_changed = Signal(float)
    playing_changed = Signal(bool)
    span_activated = Signal(str)
    detail_closed = Signal(str)
    collapsed_changed = Signal(str, bool)
    finished = Signal()

    def __init__(self, reduced_motion, parent):
        super().__init__(parent)
        self._init_motion(reduced_motion)
        self._init_paint()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        bind_text(self, "trace.timeline", "accessibleName")
        set_property(self, "role", "plain")
        self._scroll = QScrollBar(Qt.Vertical, self)
        bind_text(self._scroll, "trace.list", "accessibleName")
        self._scroll.valueChanged.connect(self._scrolled)
        self._scroll.setSingleStep(T("space.8"))
        self._manual = QElapsedTimer()
        self._offset = Spring()
        self._scale = Spring(1, stiffness=160, damping=24)
        self._head = Spring(1, damping=17)
        self._badge = Spring(1, damping=19)
        self._pops = [Spring(1, damping=21) for _ in range(6)]
        self._tip_alpha = Spring()
        self._tip_x, self._tip_y = Spring(), Spring()
        self._tip_id = self._current = self._hover = self._pinned = ""
        self._snap_tip = False
        self._query = ""
        self._highlight = ""
        self._legend = None
        self._scrubbing = False
        self._resume_play = False
        self.playing = False
        self.speed = 1.0
        self.show_stats = True
        self.cost_unit = ""
        self.empty_text = default_text("trace.empty")
        self.model = TraceModel(())
        self.position = 0.0
        self.stats, self._costs = self.model.stats_at(0)
        self.set_model(self.model)
        watch(self)

    def _retranslate(self):
        span = self.model.by_id.get(self._current)
        text = (tr(self, "trace.span", name=span.name, subtitle=span.subtitle, duration=span.duration)
                if span else tr(self, "trace.help"))
        self.setAccessibleDescription(text)
        self.update()

    def set_model(self, model):
        was_playing = self.playing
        self.playing = self._scrubbing = self._resume_play = False
        self._follow_append = False
        self.model = model
        self.group_indexes = {name: i for i, name in enumerate(model.groups)}
        self._rows = {s.span_id: _RowMotion() for s in model.spans}
        self._fold = {key: Spring(1) for key in model.by_id if model.children[key]}
        self.collapsed = set()
        self._legend = None
        self._offset.snap(0)
        self._manual.invalidate()
        self._clear_selection()
        if not isValid(self) or self.model is not model:
            return
        self._tip_alpha.snap(0)
        self._tip_id = ""
        self._tip_box = self._close_box = QRectF()
        self._set_time(model.end, instant=True)
        if isValid(self) and was_playing:
            self.playing_changed.emit(False)

    def rows_appended(self, added, follow):
        """沿用原行的弹簧、折叠和选择。每一批只更新一次几何和统计。"""
        model = self.model
        self.group_indexes = {name: i for i, name in enumerate(model.groups)}
        new_rows = {s.span_id: _RowMotion() for s in added}
        self._rows.update(new_rows)
        for span in added:
            parent = span.parent_id
            if parent and parent not in self._fold:
                self._fold[parent] = Spring(1)
        if any(s.parent_id and s.parent_id not in new_rows for s in added):
            self._rows = {s.span_id: self._rows[s.span_id] for s in model.spans}
        old = self.position
        self._follow_append = (follow and not self._pinned and not self._scroll.isSliderDown()
                               and (not self._manual.isValid() or self._manual.elapsed() >= 4000))
        instant = self._reduced_motion or not self._active
        self._set_time(model.end if follow else old, instant=instant)
        if not instant:
            self._geometry()
            self._wake()
            self.update()
            if old != self.position:
                self.position_changed.emit(self.position)

    def _motion_theme(self, _key):
        self._icons.clear()
        self._geometry()
        self.update()

    def _refresh_rows(self, instant):
        self._shown = {s.span_id for s in self.model.visible(self.position, self.collapsed)}
        for key, row in self._rows.items():
            row.amount.target = int(key in self._shown)
            if instant or self._reduced_motion:
                row.amount.snap(row.amount.target)
        if self._current and self._current not in self._shown:
            self._clear_selection()
            if not isValid(self):
                return
        if self._tip_id not in self._shown:
            self._show_tip("")
        self._dim(instant)

    def _dim(self, instant=False):
        q = self._query.strip().casefold()
        for key, row in self._rows.items():
            span = self.model.by_id[key]
            matches = not q or any(q in t.casefold() for t in (span.name, span.subtitle, span.group))
            if self._highlight and not self._legend and not q:
                matches = key == self._highlight
            if self._legend is not None:
                kind, value = self._legend
                if kind == "group":
                    matches &= span.group == value
                elif kind == "failed":
                    matches &= span.status == "failed" and span.end <= self.position
                elif kind == "wait":
                    matches &= bool(self.model.children[key])
            row.emphasis.target = 1 if matches else 0.26
            if instant or self._reduced_motion:
                row.emphasis.snap(row.emphasis.target)

    def filter(self, query, legend):
        self._query, self._legend = query, legend
        self._dim()
        self._wake()

    def set_collapsed(self, key, collapsed):
        if key not in self._fold or (key in self.collapsed) == collapsed:
            return False
        if collapsed:
            self.collapsed.add(key)
        else:
            self.collapsed.discard(key)
        self._fold[key].target = int(not collapsed)
        self._refresh_rows(False)
        if not isValid(self):
            return True
        self._geometry()
        self._wake()
        self.collapsed_changed.emit(key, bool(collapsed))
        return True

    def _pulse(self, spring):
        if not self._reduced_motion:
            spring.snap(1.18)
            spring.target = 1.0

    def _set_time(self, position, *, instant):
        old = self.position
        self.position = position
        prev = self.stats
        self.stats, self._costs = self.model.stats_at(position)
        for i, name in enumerate(("model_calls", "tool_calls", "errors"), 3):
            if not instant and getattr(self.stats, name) > getattr(prev, name):
                self._pulse(self._pops[i])
        if not instant and self.stats.slowest_id != prev.slowest_id:
            self._badge.snap(0)
            self._badge.target = 1
        self._scale.target = self._limit(position)
        if instant or self._reduced_motion:
            self._scale.snap(self._scale.target)
        self._refresh_rows(instant)
        if instant and isValid(self):
            self._geometry()
            self.update()
            if old != position:
                self.position_changed.emit(position)

    def _limit(self, position):
        # 为行尾数值预留空间，毫秒级短调用同样可观察。
        shortest = min(2.0, max(0.001, self.model.end))
        return max(shortest, position * 1.45)

    def _domain(self):
        return self._scrub_domain if self._scrubbing else max(self.position, self._scale.value, 0.001)

    def _x(self, seconds):
        return self._track.left() + (seconds / self._domain()) * self._track.width()

    def seek(self, seconds):
        position = max(0.0, min(self.model.end, finite(seconds, "回放时间")))
        self._follow_append = False
        self._set_time(position, instant=True)
        if isValid(self) and self.position >= self.model.end:
            self.pause()

    def play(self):
        if self.playing or not self.model.end:
            return
        if self.position >= self.model.end:
            self.replay()
            return
        self.playing = True
        self._pulse(self._head)
        self._wake()
        self._elapsed.restart()
        self.playing_changed.emit(True)

    def pause(self):
        if self.playing:
            self.playing = False
            self.playing_changed.emit(False)

    def replay(self):
        self._follow_append = False
        self._clear_selection()
        if not isValid(self):
            return
        self._offset.snap(0)
        self._manual.invalidate()
        self._set_time(0, instant=True)
        if isValid(self):
            self.play()

    def _advance(self, seconds):
        old = self.position
        if self.playing:
            self._set_time(min(self.model.end, self.position + seconds * self.speed), instant=False)
            if not isValid(self):
                return False
        moving = False
        for motion in (self._offset, self._scale, self._head, self._badge, self._tip_alpha,
                       self._tip_x, self._tip_y, *self._pops, *self._fold.values()):
            moving |= motion.advance(seconds, self._reduced_motion)
        for row in self._rows.values():
            moving |= row.amount.advance(seconds, self._reduced_motion)
            moving |= row.emphasis.advance(seconds, self._reduced_motion)
        if self._tip_alpha.value == 0:
            self._tip_id = ""
        # 回放一帧只排一次版，观察者拿到信号时几何与时间已经同步。
        self._geometry()
        if old != self.position:
            self.position_changed.emit(self.position)
            if not isValid(self):
                return False
        if self.playing and self.position >= self.model.end:
            self.pause()
            if not isValid(self):
                return False
            self.finished.emit()
            if not isValid(self):
                return False
        more = self.playing or moving or self._offset.value != self._offset.target
        if not more:
            self._follow_append = False
        return more

    def _bar(self, span, y):
        x = self._x(span.start)
        right = self._x(min(self.position, span.end))
        h = T("space.4")
        return QRectF(x, y - h / 2, max(4, right - x), h)

    def _arrow_x(self, key):
        indent = (0 if self._touch else 4) + self.model.depth[key] * T("space.4")
        return max(0, min(self._track.left() - 68 - self._arrow_w, indent))

    def _geometry(self):
        self._cols = 6 if self.width() >= T("breakpoint.sm") else 3
        self._stats_h = T("space.12") * (6 // self._cols) if self.show_stats else 0
        self._touch = self.property("density") == "touch"
        target = DENSITY_PROFILES["touch"].hit_target
        self._arrow_w = target if self._touch else 20
        self._body_top = self._stats_h + (target if self._touch else T("layout.control.h.md"))
        h = max(0, self.height() - self._body_top)
        rows = [(key, row.amount.value) for key, row in self._rows.items() if row.amount.value > 0.001]
        row_h = self._row_h = target if self._touch else T("layout.control.h.lg")
        total = row_h * sum(min(1, a) for _, a in rows)
        limit = max(0, ceil(total - h))
        if ((self.playing or self._follow_append) and not self._pinned and not self._scroll.isSliderDown()
                and (not self._manual.isValid() or self._manual.elapsed() >= 4000)):
            self._offset.target = limit
        self._offset.target = max(0, min(limit, self._offset.target))
        if self._reduced_motion or (self._follow_append and not self._active):
            self._offset.snap(self._offset.target)
            self._follow_append = False
        elif self._offset.value > limit or self._offset.value < 0:
            scroll_target = self._offset.target
            self._offset.snap(max(0, min(limit, self._offset.value)))
            self._offset.target = scroll_target
        offset = self._offset.value
        bar_w = self._scroll.sizeHint().width() if limit else 0
        with QSignalBlocker(self._scroll):
            self._scroll.setPageStep(h)
            self._scroll.setRange(0, limit)
            self._scroll.setValue(round(offset))
            self._scroll.setGeometry(self.width() - bar_w, self._body_top, bar_w, h)
            self._scroll.setVisible(limit > 0)
        x = min(360, round(self.width() * 0.40))
        self._track = QRectF(x, self._body_top, max(1, self.width() - x - bar_w - 4), h)
        # 屏外仅保留行中心和分支终点，键盘定位及跨边界的父子连线仍能使用。
        self._centers, self._branches = {}, {}
        self._layout, self._visible = {}, []
        y = self._body_top - offset
        bottom = self.height()
        for key, amount in rows:
            span = self.model.by_id[key]
            rh = row_h * min(1, amount)
            center = y + rh / 2
            self._centers[key] = center
            if span.parent_id:
                self._branches[span.parent_id] = center
            if y + rh > self._body_top and y < bottom:
                arrow_h = target if self._touch else 24
                arrow = QRectF(self._arrow_x(key), center - arrow_h / 2, self._arrow_w, arrow_h)
                row = VisibleRow(span, center, amount, rh, arrow, self._bar(span, center))
                self._layout[key] = row
                self._visible.append(row)
            y += rh

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._geometry()

    def _scrolled(self, value):
        self._follow_append = False
        self._manual.start()
        self._offset.snap(value)
        self._geometry()
        self.update()

    def wheelEvent(self, event):  # noqa: N802
        delta = event.pixelDelta().y() or event.angleDelta().y() * self._scroll.singleStep() / 60
        target = max(0, min(self._scroll.maximum(), self._offset.target - delta))
        if event.position().y() < self._body_top or target == self._offset.target:
            event.ignore()
            return
        self._follow_append = False
        self._manual.start()
        self._offset.target = target
        self._wake()
        event.accept()

    def _row_at(self, point):
        if point.y() >= self._body_top:
            for row in self._visible:
                if abs(point.y() - row.y) <= row.height / 2 and row.span.span_id in self._shown:
                    return row
        return None

    def _show_tip(self, key):
        if key:
            if key != self._tip_id:
                self._snap_tip = True
                self._tip_id = key
            self._tip_alpha.target = 1
        else:
            self._tip_alpha.target = 0
        if self._tip_alpha.value != self._tip_alpha.target:
            self._wake()

    def _clear_selection(self):
        previous = self._pinned
        self._current = self._hover = self._pinned = ""
        self._end_highlight()
        self._show_tip("")
        self._retranslate()
        if previous:
            self.detail_closed.emit(previous)

    def _select(self, key):
        previous = self._pinned
        self._current = key
        self._pinned = ""
        self._end_highlight()
        self._show_tip("")
        self._retranslate()
        center = self._centers.get(key)
        if center is not None:
            half = self._row_h * unit(self._rows[key].amount.value) / 2
            top, bottom = center - half, center + half
            if top < self._body_top:
                self._scrolled(max(0, self._offset.value + top - self._body_top))
            elif bottom > self.height():
                self._scrolled(self._offset.value + bottom - self.height())
        self._manual.start()
        self.update()
        if previous:
            self.detail_closed.emit(previous)

    def _end_highlight(self):
        if self._highlight:
            self._highlight = ""
            self._dim()
            self._wake()

    def reveal(self, key, *, pin, highlight=False):
        """一次展开整个祖先链，跳到区间末尾并让所选行进入视口。"""
        model = self.model
        span = model.by_id.get(key)
        if span is None:
            return False
        self.pause()
        if not isValid(self) or model is not self.model:
            return False
        self._scrubbing = self._resume_play = False
        parents = []
        parent = span.parent_id
        while parent:
            if parent in self.collapsed:
                parents.append(parent)
                self.collapsed.remove(parent)
                self._fold[parent].snap(1)
            parent = model.by_id[parent].parent_id
        self._clear_selection()
        if not isValid(self) or model is not self.model:
            return False
        self.seek(span.end)
        if not isValid(self) or model is not self.model or key not in self._shown:
            return False
        self._offset.snap(self._offset.value)
        self._select(key)
        if pin:
            self._pinned = key
            self._show_tip(key)
            if highlight:
                self._highlight = key
                self._dim()
                self._wake()
        for parent in reversed(parents):
            self.collapsed_changed.emit(parent, False)
            if not isValid(self) or model is not self.model:
                return False
        return True

    def _activate(self, key):
        if key == self._pinned:
            self._clear_selection()
        else:
            self._select(key)
            if not isValid(self) or self._current != key:
                return
            self._pinned = key
            self._show_tip(key)
            self.span_activated.emit(key)

    def _scrub_to(self, x):
        proportion = unit((x - self._track.left()) / self._track.width())
        self.seek(proportion * self._scrub_domain)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        pos = event.position()
        if self._tip_alpha.target and self._close_box.contains(pos):
            self._clear_selection()
        elif self._tip_alpha.target and self._tip_box.contains(pos) and self._tip_id:
            if not self._pinned:
                self._activate(self._tip_id)
        elif (self._stats_h <= pos.y() < self._body_top and pos.x() >= self._track.left()
              and self.model.end):
            self._resume_play = self.playing
            self.pause()
            if not isValid(self):
                return
            self._scrub_domain = self._domain()
            self._scrubbing = True
            self._scrub_to(pos.x())
        elif row := self._row_at(pos):
            key = row.span.span_id
            if key in self._fold and row.arrow.contains(pos):
                self.set_collapsed(key, key not in self.collapsed)
            else:
                self._activate(key)
        else:
            self._clear_selection()

    def mouseMoveEvent(self, event):  # noqa: N802
        pos = event.position()
        if self._scrubbing:
            self._scrub_to(pos.x())
            return
        if self._tip_box.contains(pos) and self._tip_alpha.target:
            self.setCursor(Qt.PointingHandCursor)
            return
        row = self._row_at(pos)
        self._hover = row.span.span_id if row else ""
        if not self._pinned:
            hit = row and row.bar.adjusted(-3, -4, 3, 4).contains(pos)
            self._show_tip(self._hover if hit else "")
        ruler = self._stats_h <= pos.y() < self._body_top and pos.x() >= self._track.left()
        self.setCursor(Qt.PointingHandCursor if row or ruler else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self._scrubbing and event.button() == Qt.LeftButton:
            self._scrub_to(event.position().x())
            if not isValid(self):
                return
            self._scrubbing = False
            self._geometry()
            self.update()
            resume = self._resume_play and self.position < self.model.end
            self._resume_play = False
            if resume:
                self.play()
        else:
            super().mouseReleaseEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._hover = ""
        if not self._pinned:
            self._show_tip("")
        self.update()
        super().leaveEvent(event)

    def event(self, event):
        if (event.type() == QEvent.DynamicPropertyChange and event.propertyName() == b"density"
                and hasattr(self, "_rows")):
            self._geometry()
            self.update()
        if (event.type() in (QEvent.WindowDeactivate, QEvent.UngrabMouse)
                and getattr(self, "_scrubbing", False)):
            self._scrubbing = self._resume_play = False
            self._geometry()
            self.update()
        return super().event(event)

    def keyPressEvent(self, event):  # noqa: N802
        key = event.key()
        current = self._current
        if key == Qt.Key_Space:
            if not event.isAutoRepeat():
                self.pause() if self.playing else self.play()
        elif key == Qt.Key_Escape:
            self._clear_selection()
        elif key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End) and self._shown:
            keys = [k for k in self._rows if k in self._shown]
            if key in (Qt.Key_Home, Qt.Key_End) or current not in self._shown:
                index = -1 if key in (Qt.Key_Up, Qt.Key_End) else 0
            else:
                index = min(len(keys) - 1, max(0, keys.index(current) + (1 if key == Qt.Key_Down else -1)))
            self._select(keys[index])
        elif current and key in (Qt.Key_Left, Qt.Key_Right):
            if not self.set_collapsed(current, key == Qt.Key_Left):
                parent = self.model.by_id[current].parent_id
                if key == Qt.Key_Left and parent:
                    self._select(parent)
        elif current and key in (Qt.Key_Return, Qt.Key_Enter):
            self._activate(current)
        else:
            super().keyPressEvent(event)

    def _suspend(self):
        super()._suspend()
        self._scrubbing = self._resume_play = False
        self._hover = ""
        if not self._pinned:
            self._tip_alpha.snap(0)
            self._tip_id = ""
        self._geometry()
