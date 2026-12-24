# -*- coding: utf-8 -*-
"""通用长按操作按钮。颜色、图标和各阶段文案由调用方设置。"""

import math

from PySide6.QtCore import QElapsedTimer, QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAccessible, QAccessibleAnnouncementEvent, QColor, QFont, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from shiboken6 import isValid

from ..i18n import bind_default, default_text, resolve, tr, watch
from ..icons import get_pixmap
from ..theme import T, ThemeManager, set_font, set_property
from ..tokens import DARK, LIGHT, TokenState
from ._mixin import SizeMixin
from ._motion import MotionMixin, Spring, blend, unit

__all__ = ["HoldToButton"]

_KEYS = (Qt.Key_Space, Qt.Key_Enter, Qt.Key_Return)
_RETURN_MS = 240
_DONE_MS = 1230
_RESET_MS = 580
_RESET_TEXT_MS = 250
_TEXT_MS = 110
_CHECK_DELAY_MS = 60
_CHECK_MS = 220


def _accent(value):
    if isinstance(value, str):
        key = value.removeprefix("color.")
        if key in ("primary", "success", "warning", "danger"):
            return key
    if isinstance(value, (QColor, str)) and (custom := QColor(value)).isValid():
        return custom
    raise ValueError("请提供主题颜色角色、有效的颜色字符串或 QColor")


def _luminance(color):
    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return sum(linear(c) * k for c, k in zip(color.getRgbF(), (0.2126, 0.7152, 0.0722)))


def _contrast(a, b):
    first, second = _luminance(a), _luminance(b)
    return (max(first, second) + 0.05) / (min(first, second) + 0.05)


def _foreground(fill):
    # 自定义浅色可能用于亮色主题，自定义深色也可能用于暗色主题。
    candidates = [QColor(t["color.on.primary"]) for t in (LIGHT, DARK)]
    return max(candidates, key=lambda item: _contrast(fill, item))


class _HoldButton(MotionMixin, SizeMixin, QAbstractButton):
    """长按按钮的输入源互斥，回退进度与实际计时分开。"""

    confirmed = Signal()
    canceled = Signal()
    progress_changed = Signal(float)

    def __init__(self, text, holding_text, done_text, color, duration, size, reduced_motion, parent):
        super().__init__(parent)
        self._init_motion(reduced_motion)
        self.phase = "idle"
        self.progress = 0.0
        self._from = 0.0
        self._source = None
        self._last_count = ""
        self._clock = QElapsedTimer()
        self._hover = Spring()
        self._press = Spring(stiffness=700, damping=44)
        self._cells = None
        self.accent = _accent(color)
        self._holding_text = holding_text
        self._done_text = done_text
        self.set_duration(duration)
        bind_default(self, text)
        bind_default(self, text, "accessibleName")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        set_property(self, "role", "plain")
        self.set_size(size)
        watch(self)

    @property
    def holding_text(self):
        return resolve(self, self._holding_text)

    @property
    def done_text(self):
        return resolve(self, self._done_text)

    def _retranslate(self):
        self.setAccessibleDescription(tr(self, "hold.instructions", seconds=self.duration / 1000))
        if self._last_count:
            self._last_count = self._count(self.progress)
        self.updateGeometry()
        self.update()

    def _apply_size(self, size):
        self.setFixedHeight(self._control_height(size))
        set_font(self, size, "semibold")
        self.updateGeometry()

    def sizeHint(self):  # noqa: N802
        fm = self.fontMetrics()
        texts = (self.text(), self.done_text, self._count(0), self._count(0.99))
        width = max(fm.horizontalAdvance(s) for s in texts)
        return QSize(width + T("space.12"), self.height())

    def set_duration(self, ms):
        if isinstance(ms, bool) or not isinstance(ms, int) or ms <= 0:
            raise ValueError("长按时长必须是正整数毫秒")
        if self.phase != "idle":
            self.reset()
        self.duration = ms
        self._retranslate()

    def _count(self, fraction):
        # 未到阈值时不提前显示零。
        tenths = max(1, math.ceil((1 - fraction) * self.duration / 100))
        return (self.holding_text.replace("{seconds}", f"{tenths / 10:.1f}")
                .replace("{percent}", str(min(99, int(fraction * 100)))))

    def display_text(self):
        if self.phase == "done" or (self.phase == "reset" and self._clock.elapsed() < _RESET_TEXT_MS):
            return self.done_text
        if self.phase == "holding":
            return self._count(self.progress)
        return self.text()

    def color(self):
        return QColor(T("color." + self.accent) if isinstance(self.accent, str) else self.accent)

    def _set_progress(self, value):
        if self.progress != value:
            self.progress = value
            self.progress_changed.emit(value)

    def reset(self):
        self._source = None
        self._last_count = ""
        self.phase = "idle"
        self._press.snap(0)
        self.setDown(False)
        self.update()
        self._set_progress(0.0)

    def _begin(self, source):
        if not self._active or not self.isEnabled() or self.phase not in ("idle", "release"):
            return
        # 回退快结束时即便事件队列繁忙，也不能用滞后的画面抵扣按住时间。
        self._from = self._remaining() if self.phase == "release" else 0.0
        self._source = source
        self.phase = "holding"
        self._clock.start()
        self.setDown(True)
        self._press.target = 1
        self._wake()
        self.update()
        self._set_progress(self._from)

    def _remaining(self):
        t = unit(self._clock.elapsed() / _RETURN_MS)
        return self._from * (1.0 - t * t * (3 - 2 * t))

    def _finish(self):
        self._last_count = self._count(self.progress)
        self._source = None
        self.phase = "done"
        self.setDown(False)
        self._clock.restart()
        self._press.target = 0
        self._wake()
        self._set_progress(1.0)
        if isValid(self) and self.phase == "done":
            self._announce(self.done_text)
            self.confirmed.emit()

    def _announce(self, message):
        if message and self.isVisible() and QAccessible.isActive():
            QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self, message))

    def _release(self, source):
        if source != self._source:
            return
        if self._from + self._clock.elapsed() / self.duration >= 1.0:
            self._finish()
        else:
            self.cancel()

    def cancel(self, *, immediate=False):
        if self.phase != "holding":
            if immediate and self.phase == "release":
                self.reset()
            return
        self._source = None
        self.setDown(False)
        self._press.target = 0
        if immediate or self._reduced_motion:
            self.reset()
        else:
            self._last_count = self._count(self.progress)
            self._from = self.progress
            self.phase = "release"
            self._clock.restart()
            self._wake()
        if isValid(self):
            self._announce(tr(self, "hold.canceled", text=self.text()))
            self.canceled.emit()

    def _suspend(self):
        super()._suspend()
        self._hover.snap(0)
        if self.phase in ("done", "reset"):
            self.reset()
        else:
            self.cancel(immediate=True)

    def event(self, event):
        kind = event.type()
        if hasattr(self, "phase"):
            if kind in (QEvent.WindowDeactivate, QEvent.FocusOut, QEvent.UngrabMouse,
                        QEvent.TouchCancel) or (kind == QEvent.EnabledChange and not self.isEnabled()):
                self.cancel(immediate=True)
                if not isValid(self):
                    return True
            if kind == QEvent.ShortcutOverride and event.key() in _KEYS + (Qt.Key_Escape,):
                if (event.modifiers() in (Qt.NoModifier, Qt.KeypadModifier)
                        and (event.key() != Qt.Key_Escape or self.phase == "holding")):
                    event.accept()
                    return True
        return super().event(event)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and self.hitButton(event.position().toPoint()):
            self._begin("mouse")
            event.accept()
        else:
            event.ignore()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._source == "mouse" and not self.hitButton(event.position().toPoint()):
            self.cancel(immediate=True)
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and self._source == "mouse":
            if self.hitButton(event.position().toPoint()):
                self._release("mouse")
            else:
                self.cancel(immediate=True)
        event.accept()

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key_Escape and self.phase == "holding":
            self.cancel(immediate=True)
        elif event.key() in _KEYS and event.modifiers() in (Qt.NoModifier, Qt.KeypadModifier):
            if not event.isAutoRepeat():
                self._begin(event.key())
        else:
            event.ignore()

    def keyReleaseEvent(self, event):  # noqa: N802
        if event.key() in _KEYS and not event.isAutoRepeat():
            self._release(event.key())
        else:
            event.ignore()

    def enterEvent(self, event):  # noqa: N802
        self._hover.target = 1
        self._wake()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._hover.target = 0
        self._wake()
        super().leaveEvent(event)

    def _advance(self, seconds):
        moving = self._press.advance(seconds, self._reduced_motion)
        moving |= self._hover.advance(seconds, self._reduced_motion)
        ms = self._clock.elapsed() if self._clock.isValid() else 0
        if self.phase == "holding":
            value = self._from + ms / self.duration
            if value >= 1:
                self._finish()
            else:
                self._set_progress(value)
        elif self.phase == "release":
            value = 0.0 if self._reduced_motion else self._remaining()
            if value == 0:
                self.phase = "idle"
            self._set_progress(value)
        elif self.phase == "done" and ms >= _DONE_MS:
            if self._reduced_motion:
                self.reset()
            else:
                self.phase = "reset"
                self._clock.restart()
        elif self.phase == "reset":
            if ms >= _RESET_MS or self._reduced_motion:
                self.reset()
            else:
                self._set_progress(1 - ms / _RESET_MS)
        return moving or self.phase != "idle"

    def _paint_grid(self, p, rect, ms):
        """同一列每个格子有固定阈值。只缓存当前尺寸的格点，不保留帧图。"""
        w, h = self.width(), self.height()
        pitch = max(3, min(6, h // 7))
        if self._cells is None or self._cells[0] != (w, h):
            columns = []
            for col in range(math.ceil(w / pitch)):
                if col % 7 == 6:
                    continue
                cells = []
                for row in range(math.ceil(h / pitch)):
                    noise = (col * 15823 + row * 8273 + col * row * 239) % 997
                    cells.append((QRectF(col * pitch, row * pitch, pitch - 1, pitch - 1),
                                  (noise * noise % 997) / 997))
                columns.append((col * pitch, cells))
            self._cells = (w, h), columns
        base = QColor(T("color.bg.muted"))
        text = QColor(T("color.text.primary"))
        color = self.color()
        if color.alpha() < 255:
            opacity = color.alphaF()
            color.setAlpha(255)
            color = blend(base, color, opacity)
        ink = _foreground(color)
        depth = QColor(DARK["color.on.primary"] if ink.lightnessF() > 0.5
                       else LIGHT["color.on.primary"])
        hover = unit(self._hover.value) if self.isEnabled() else 0.0
        idle_base = blend(base, color, 0.13 + 0.12 * hover) if self.isEnabled() else base
        idle = [blend(idle_base, text, 0.035 + 0.013 * i) for i in range(5)]
        reduced = self._reduced_motion
        reset = self.phase == "reset"
        rag = 0 if reduced else min(w * (0.42 if reset else 0.12), 220 if reset else 24)
        front = self.progress * (w + rag)
        fade = (1 - unit(ms / 60) if self.phase == "release" else
                1 - unit(ms / 80) if self.phase == "done" else 1.0)
        wave = (ms - 60) / 560
        if reset:
            color = blend(color, base, 0.28 * unit(ms / 310))
            ink = _foreground(color)
        elif self.phase == "done" and not reduced:
            color = blend(color, ink, 0.09 * unit(ms / 400))
        p.fillRect(rect, base)
        p.setRenderHint(QPainter.Antialiasing, False)
        grid = [[] for _ in range(5)]
        active = [[] for _ in range(25)]
        for x, cells in self._cells[1]:
            d = front - x
            if d <= 0:
                for cell, noise in cells:
                    grid[int(noise * 5)].append(cell)
                continue
            level = 0
            if not reduced and not reset and w:
                k = max(0, (d - rag) / min(84, w * 0.38))
                light = unit(k * 6) * unit((1 - k) * 1.6) * fade
                if self.phase == "done" and 0 < wave < 1:
                    u = x / w - (wave * 1.45 - 0.2)
                    light = max(light, math.exp(-((u / (0.16 if u < 0 else 0.08)) ** 2)))
                level = round(4 * light)
            for cell, noise in cells:
                index = int(noise * 5)
                if noise * rag < d:
                    active[5 * level + index].append(cell)
                else:
                    grid[index].append(cell)
        edge = max(0.0, front - rag * 0.5)
        p.fillRect(QRectF(0, 0, min(w, edge), h), blend(color, depth, 0.26))
        p.setPen(Qt.NoPen)
        for i, cells in enumerate(grid):
            if cells:
                p.setBrush(idle[i])
                p.drawRects(cells)
        for i, cells in enumerate(active):
            if cells:
                shade = blend(color, depth, 0.055 * (i % 5))
                p.setBrush(blend(shade, ink, 0.055 * (i // 5)))
                p.drawRects(cells)
        p.setRenderHint(QPainter.Antialiasing)
        return edge, ink

    def _labels(self, ms):
        """只在阶段交接时淡入淡出，百分比和倒计时的数字直接更新。"""
        done = self.phase == "done" or (self.phase == "reset" and ms < _RESET_TEXT_MS)
        previous, checked = "", False
        if self.phase == "holding":
            previous = self.text()
        elif self.phase in ("release", "done"):
            previous = self._last_count
        elif self.phase == "reset" and not done:
            previous, checked = self.done_text, True
            ms -= _RESET_TEXT_MS
        if self._reduced_motion or not previous or ms >= _TEXT_MS:
            return ((self.display_text(), done, 1.0, 0.0),)
        t = unit(ms / _TEXT_MS)
        # 交接时错开基线，避免长文案与倒计时叠成一团。
        delta = self.height() * 0.65
        return ((previous, checked, 1 - t, -delta * t),
                (self.display_text(), done, t, delta * (1 - t)))

    def _paint_labels(self, p, rect, edge, filled_text, ms):
        font = p.font()
        font.setFeature(QFont.Tag("tnum"), 1)
        p.setFont(font)
        width, height = rect.width(), rect.height()
        fm = p.fontMetrics()
        normal = QColor(T("color.text.primary"))
        if not self.isEnabled():
            filled_text = normal = QColor(T("color.text.disabled"))
        for text, done, opacity, dy in self._labels(ms):
            if opacity <= 0:
                continue
            reserve = T("space.5") if done else 0
            label = fm.elidedText(text, Qt.ElideRight, max(0, int(width) - 16 - reserve))
            check = QPainterPath()
            if done:
                x = (width - fm.horizontalAdvance(label) - reserve) / 2
                check.moveTo(x + 2, height / 2)
                check.lineTo(x + 6, height / 2 + 4)
                check.lineTo(x + 13, height / 2 - 4)
                if self.phase == "done" and not self._reduced_motion:
                    t = unit((ms - _CHECK_DELAY_MS) / _CHECK_MS)
                    check = check.trimmed(0, 1 - (1 - t) ** 3)
            for left, right, ink in ((0, edge, filled_text), (edge, width, normal)):
                if right <= left:
                    continue
                p.save()
                p.setClipRect(QRectF(left, 0, right - left, height), Qt.IntersectClip)
                p.translate(0, dy)
                p.setOpacity(opacity)
                p.setPen(ink)
                p.drawText(rect.translated(reserve / 2, 0), Qt.AlignCenter, label)
                if done:
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    p.drawPath(check)
                p.restore()

    def paintEvent(self, event):  # noqa: N802
        ms = self._clock.elapsed() if self._clock.isValid() else 0
        width, height = self.width(), self.height()
        rect = QRectF(self.rect())
        radius = T("radius.md")
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            if not self._reduced_motion:
                scale = 1 - 0.02 * unit(self._press.value)
                p.translate(width * (1 - scale) / 2, height * (1 - scale) / 2)
                p.scale(scale, scale)
            shape = QPainterPath()
            shape.addRoundedRect(rect, radius, radius)
            p.setClipPath(shape)
            edge, filled_text = self._paint_grid(p, rect, ms)
            self._paint_labels(p, rect, edge, filled_text, ms)
            focus = self.hasFocus() and self.isEnabled()
            border = QColor(T("color.border"))
            if self.isEnabled():
                border = blend(border, self.color(), 0.36)
            p.setPen(QPen(QColor(T("color.focus")) if focus else border, 2 if focus else 1))
            p.setBrush(Qt.NoBrush)
            margin = 1.0 if focus else 0.5
            p.drawRoundedRect(rect.adjusted(margin, margin, -margin, -margin), radius, radius)


class _PromptLabel(QLabel):
    """长文件名和标识符也要完整展示，保留原始文本供辅助技术读取。"""

    def minimumSizeHint(self):  # noqa: N802
        return QSize(self.fontMetrics().height(), self.fontMetrics().height())

    def heightForWidth(self, width):  # noqa: N802
        flags = Qt.TextWordWrap | Qt.TextWrapAnywhere
        return self.fontMetrics().boundingRect(
            QRect(0, 0, max(1, width), 0), flags, self.text()).height()

    def paintEvent(self, event):  # noqa: N802
        flags = self.alignment().value | Qt.TextWordWrap.value | Qt.TextWrapAnywhere.value
        with QPainter(self) as p:
            p.setPen(self.palette().windowText().color())
            p.drawText(self.rect(), flags, self.text())


class HoldToButton(QWidget):
    """可独立嵌入的长按确认。提供标题、提示或对象时展开卡片。

    监听 confirmed 处理操作，取消发出 canceled。长按文案可插入 {seconds} 和 {percent}。
    """

    confirmed = Signal()
    canceled = Signal()
    progress_changed = Signal(float)

    def __init__(self, text: str = default_text("hold.text"), *, title: str = "", description: str = "",
                 name: str = "", detail: str = "", badge: str = "", done_text: str = default_text("hold.done"),
                 holding_text: str = default_text("hold.holding"), color: str | QColor = "primary",
                 icon: str = "check",
                 duration: int = 1500, size: str = "lg", reduced_motion: bool = False, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._root = QVBoxLayout(self)
        self._root.setSpacing(T("layout.gutter"))
        self._head = QWidget(self)
        self._head.setProperty("role", "plain")
        head = QHBoxLayout(self._head)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(T("layout.gutter"))
        self._icon = QLabel(self._head)
        self._icon_name = icon
        self._icon.setFixedSize(T("space.10"), T("space.10"))
        self._icon.setAlignment(Qt.AlignCenter)
        head.addWidget(self._icon, 0, Qt.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(T("layout.card.title_gap"))
        self._title = self._label(self._head, "title.sm", "semibold")
        self._description = self._label(self._head, "md", "regular", "secondary")
        copy.addWidget(self._title)
        copy.addWidget(self._description)
        head.addLayout(copy, 1)

        self._subject = QWidget(self)
        self._subject.setObjectName("holdSubject")
        subject = QHBoxLayout(self._subject)
        x, y = T("layout.card.pad_x"), T("layout.inset.pad_y")
        subject.setContentsMargins(x, y, x, y)
        subject.setSpacing(T("layout.inline.gap"))
        self._badge = QLabel(self._subject)
        self._badge.setTextFormat(Qt.PlainText)
        self._badge.setAlignment(Qt.AlignCenter)
        self._badge.setFixedSize(T("space.8"), T("space.8"))
        self._name = self._label(self._subject, "md", "semibold")
        self._detail = self._label(self._subject, "sm", "regular", "secondary")
        self._detail.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        subject.addWidget(self._badge)
        subject.addWidget(self._name, 1)
        subject.addWidget(self._detail, 1)

        self._idle_text = text
        self._button = _HoldButton(text, holding_text, done_text, color, duration, size, reduced_motion, self)
        self._button.confirmed.connect(self.confirmed)
        self._button.canceled.connect(self.canceled)
        self._button.progress_changed.connect(self.progress_changed)
        self.setFocusProxy(self._button)
        self._root.addWidget(self._head)
        self._root.addWidget(self._subject)
        self._root.addWidget(self._button)
        self.set_prompt(title, description)
        self.set_subject(name, detail, badge)
        ThemeManager.instance().theme_changed.connect(self._refresh)
        TokenState.instance().token_changed.connect(self._refresh)
        self._refresh()

    @staticmethod
    def _label(parent, scale, weight, role="primary"):
        label = _PromptLabel(parent)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        set_property(label, "role", role)
        set_font(label, scale, weight)
        return label

    def _refresh(self, *_args):
        r = T("radius.md")
        self._icon.setVisible(bool(self._icon_name))
        if self._icon_name:
            accent = self.color()
            role = self._button.accent
            base = QColor(T("color.bg.base"))
            light = (QColor(T(f"color.{role}.subtle")) if isinstance(role, str)
                     else blend(base, accent, 0.14))
            if _contrast(accent, light) < 2.5:
                accent = blend(accent, QColor(T("color.text.primary")), 0.6)
            self._icon.setPixmap(get_pixmap(self._icon_name, T("space.5"), accent))
            self._icon.setStyleSheet(f"background: {light.name()}; border-radius: {r}px;")
        self._button.update()
        self._subject.setStyleSheet(
            f"#holdSubject {{ background: {T('color.bg.subtle')}; border-radius: {r}px; }}")
        set_font(self._badge, "sm", "semibold")
        self._badge.setStyleSheet(self._badge.styleSheet() +
                                  f"background: {T('color.bg.muted')}; border-radius: {r}px;")
        self._fit_height()
        self.update()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit_height()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._fit_height()

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.LayoutRequest:
            # 密度管理器直接调整内部按钮，容器宽度不变时也要同步内容高度。
            self._fit_height()
        return result

    def _fit_height(self):
        # 让正文和对象信息随宽度换行，避免固定高度遮住风险说明。
        width = self.width() if self.isVisible() else max(self.width(), self._root.sizeHint().width())
        height = self._root.totalHeightForWidth(width)
        if height < 0:
            height = self._root.sizeHint().height()
        if self.minimumHeight() != height or self.maximumHeight() != height:
            self.setFixedHeight(height)

    def _sync_card(self):
        expanded = not self._head.isHidden() or not self._subject.isHidden()
        pad = T("layout.page.pad") if expanded else 0
        self._root.setContentsMargins(pad, pad, pad, pad)
        set_property(self, "role", "card" if expanded else "plain")
        self._fit_height()
        self.updateGeometry()

    def set_prompt(self, title: str, description: str = "") -> None:
        """更新确认内容时作废之前的按压。"""
        self.reset()
        bind_default(self, title or self._idle_text, "accessibleName")
        for label, value in ((self._title, title), (self._description, description)):
            label.setText(value)
            label.setVisible(bool(value))
        self._head.setVisible(bool(title or description))
        self._sync_card()

    def set_subject(self, name: str, detail: str = "", badge: str = "") -> None:
        """更新操作对象。标记宜用一到两个字符。"""
        self.reset()
        for label, value in ((self._name, name), (self._detail, detail), (self._badge, badge)):
            label.setText(value)
            label.setVisible(bool(value))
        self._subject.setVisible(bool(name or detail or badge))
        self._sync_card()

    def button(self) -> QAbstractButton:
        """返回可聚焦的实际按钮。确认操作只监听 confirmed。"""
        return self._button

    def set_color(self, color: str | QColor) -> None:
        """设置 primary、success、warning、danger 或调用方颜色。"""
        self._button.accent = _accent(color)
        self._refresh()

    def color(self) -> QColor:
        """返回当前主题下的颜色副本。"""
        return self._button.color()

    def set_icon(self, icon: str) -> None:
        """设置提示图标的名称，空字符串隐藏图标。"""
        if icon:
            get_pixmap(icon, T("space.5"), self.color())
        self._icon_name = icon
        self._refresh()

    def text(self) -> str:
        return self._button.text()

    def holding_text(self) -> str:
        return self._button.holding_text

    def done_text(self) -> str:
        return self._button.done_text

    def display_text(self) -> str:
        """当前阶段完整文案，未应用宽度省略。"""
        return self._button.display_text()

    def set_text(self, text: str, done_text: str | None = None, *,
                 holding_text: str | None = None) -> None:
        """更新文案，作废正在进行的确认。未提供的阶段保留原值。"""
        self.reset()
        self._idle_text = text
        bind_default(self._button, text)
        if done_text is not None:
            self._button._done_text = done_text
        if holding_text is not None:
            self._button._holding_text = holding_text
        bind_default(self._button, text, "accessibleName")
        bind_default(self, self._title.text() or text, "accessibleName")
        self._button.updateGeometry()

    def set_size(self, size: str) -> None:
        self._button.set_size(size)
        self._fit_height()

    def size_name(self) -> str:
        return self._button.size_name()

    def progress(self) -> float:
        return self._button.progress

    def phase(self) -> str:
        return self._button.phase

    def duration(self) -> int:
        return self._button.duration

    def set_duration(self, ms: int) -> None:
        self._button.set_duration(ms)

    def set_reduced_motion(self, reduced: bool) -> None:
        self._button.set_reduced_motion(reduced)

    def reduced_motion(self) -> bool:
        return self._button.reduced_motion()

    def cancel(self) -> None:
        self._button.cancel(immediate=True)

    def reset(self) -> None:
        self._button.reset()
