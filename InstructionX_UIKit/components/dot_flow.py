# -*- coding: utf-8 -*-
"""宿主驱动的点阵步骤进度，展示当前阶段和最近的完成记录。"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget
from shiboken6 import isValid

from .._draw import draw_arc
from ..icons import get_pixmap
from ..theme import T, set_property
from ..tokens import TokenState
from ._dot_field import DotField
from ._motion import MotionMixin, Spring, blend, unit

__all__ = ["DotFlow", "DotFlowStep"]


@dataclass(frozen=True, slots=True)
class DotFlowStep:
    """阶段名称、UIKit 图标名和主题色角色。"""

    title: str
    icon: str = "circle"
    color: str = "primary"

    def __post_init__(self):
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("步骤标题不能为空")
        if not isinstance(self.icon, str):
            raise TypeError("图标名称应为字符串")
        if self.color not in ("primary", "success", "warning", "danger", "text.secondary"):
            raise ValueError("请使用有效的步骤颜色角色")


def _number(value, label, maximum=math.inf):
    if not isinstance(value, bool) and isinstance(value, (float, int)):
        if 0 <= value <= maximum and math.isfinite(value):
            return float(value)
    raise ValueError(f"{label}超出范围")


def _ink(role):
    return QColor(T("color." + role))


def _time_text(value):
    return "—" if value is None else f"{value:.1f} s"


def _label(p, rect, text, ink, align=Qt.AlignLeft):
    if rect.width() > 0:
        p.setPen(ink)
        p.drawText(rect, align | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(text, Qt.ElideRight, int(rect.width())))


class DotFlow(MotionMixin, QWidget):
    """可切换阶段的点阵进度。

    时间和进度均由宿主提供。用 set_step 直接定位，或调用 advance 记录当前耗时
    后进入下一步。组件只根据显示状态推进动画，不执行任务或虚构日志。
    """

    step_changed = Signal(int)
    status_changed = Signal(str)
    progress_changed = Signal(float)

    def __init__(self, steps: Iterable[DotFlowStep | Mapping | str] = (), *,
                 empty_text: str = "暂无步骤", done_text: str = "已完成",
                 reduced_motion: bool = False, parent=None):
        super().__init__(parent)
        set_property(self, "role", "plain")
        self._init_motion(reduced_motion)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._empty_text = empty_text
        self._done_text = done_text
        self._steps = ()
        self._index = -1
        self._times = []
        self._state = "idle"
        self._paused = False
        self._progress = self._elapsed_s = 0.0
        self._log = self._old_log = ("", "")
        self._display_seconds = self._old_seconds = ""
        self._grid = DotField()
        self._icons = {}
        self._fill = Spring(stiffness=470, damping=42)
        self._step_blend = Spring(1, stiffness=220, damping=26)
        self._log_blend = Spring(1)
        self._roll = Spring(1)
        self._sweep = 0.0
        self._wave = self._transition = 0.0
        self._stack = Spring(stiffness=220, damping=26)
        self._future = Spring(stiffness=220, damping=26)
        self.set_steps(steps)

    def sizeHint(self):  # noqa: N802
        return QSize(T("breakpoint.sm"), self._height())

    def minimumSizeHint(self):  # noqa: N802
        return QSize(T("space.16") * 3, self._height())

    def _height(self):
        if not self._steps:
            return T("space.16") * 2
        return (T("space.16") * 2 + min(3, len(self._steps)) * T("space.8")
                + min(3, len(self._steps) - 1) * T("layout.inline.gap") + T("space.2"))

    def _motion_theme(self, _key):
        self._icons.clear()
        self.updateGeometry()
        self.update()

    def steps(self) -> tuple[DotFlowStep, ...]:
        return self._steps

    def set_steps(self, steps: Iterable[DotFlowStep | Mapping | str]) -> None:
        if isinstance(steps, str):
            raise TypeError("请传入步骤序列")
        records = []
        for item in steps:
            if isinstance(item, str):
                item = DotFlowStep(item)
            elif isinstance(item, Mapping):
                item = DotFlowStep(**item)
            if not isinstance(item, DotFlowStep):
                raise TypeError("步骤必须是 DotFlowStep、名称或字段映射")
            records.append(item)
        self._steps = tuple(records)
        self._icons.clear()
        self.updateGeometry()
        self.reset()

    def current_step(self) -> int:
        return self._index

    def status(self) -> str:
        return self._state

    def progress(self) -> float:
        return self._progress

    def elapsed(self) -> float:
        return self._elapsed_s

    def step_durations(self) -> tuple[float | None, ...]:
        return tuple(self._times)

    def log(self) -> tuple[str, str]:
        """当前日志的时间戳与文案。"""
        return self._log

    def is_paused(self) -> bool:
        return self._paused

    def set_paused(self, paused: bool) -> None:
        """暂停或恢复点阵流动。宿主自行控制任务的运行和数据推送。"""
        self._paused = bool(paused)
        self._wake()

    def _notify(self, before):
        rows = min(3, max(0, self._index + int(self._state == "done")))
        future = max(0, min(3, len(self._steps) - max(0, self._index) - 1))
        self._stack.target = rows
        self._future.target = 0 if self._state == "done" else future
        if self._reduced_motion or self._state == "idle" or not self.isVisible():
            self._stack.snap(self._stack.target)
            self._future.snap(self._future.target)
        self._describe()
        self._wake()
        self.update()
        after = self._index, self._state, self._progress
        for i, signal in enumerate((self.step_changed, self.status_changed, self.progress_changed)):
            if before[i] != after[i]:
                signal.emit(after[i])
                if not isValid(self) or self._values() != after:
                    break

    def _values(self):
        return self._index, self._state, self._progress

    def _describe(self):
        title = self._steps[self._index].title if self._index >= 0 else self._empty_text
        if self._state == "done":
            title = self._done_text
        elif self._state == "failed":
            title += "，失败"
        self.setAccessibleName(title)
        self.setAccessibleDescription(f"{round(100 * self._progress)}%，{self._log[0]} {self._log[1]}")

    def reset(self) -> None:
        before = self._values()
        self._times = [None] * len(self._steps)
        self._index = -1
        self._state = "idle"
        self._paused = False
        self._progress = self._elapsed_s = 0.0
        self._display_seconds = self._old_seconds = ""
        self._log = self._old_log = ("", "")
        self._wave = self._sweep = self._transition = 0.0
        self._fill.snap(0)
        for spring in (self._step_blend, self._roll, self._log_blend):
            spring.snap(1)
        self._notify(before)

    def _enter(self, index, progress, elapsed, message, timestamp):
        animate = not self._reduced_motion and self._state in ("running", "failed")
        self._index = index
        self._state = "running"
        self._progress, self._elapsed_s = progress, elapsed
        self._paused = False
        self._fill.snap(progress)
        self._sweep = self._transition = 0.0
        self._step_blend.snap(0 if animate else 1)
        self._step_blend.target = 1
        self._set_clock(f"{int(elapsed)} s")
        self._set_log(message, timestamp)

    def set_step(self, index: int, *, progress: float = 0.0, elapsed: float = 0.0,
                 message: str = "", timestamp: str = "") -> None:
        """切换至指定步骤。耗时单位为秒，进度范围为 0 到 1。"""
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(self._steps):
            raise IndexError("步骤下标越界")
        progress = _number(progress, "进度", 1)
        elapsed = _number(elapsed, "耗时")
        before = self._values()
        if index > self._index >= 0 and self._state == "running":
            self._times[self._index] = self._elapsed_s
        self._times[index:] = [None] * (len(self._steps) - index)
        self._enter(index, progress, elapsed, message, timestamp)
        self._notify(before)

    def _set_clock(self, label):
        if self._display_seconds != label:
            self._old_seconds, self._display_seconds = self._display_seconds, label
            self._roll.snap(1 if self._reduced_motion or not self._old_seconds else 0)
            self._roll.target = 1

    def _set_log(self, message, timestamp):
        new = str(timestamp), str(message)
        if self._log != new:
            self._old_log, self._log = self._log, new
            self._log_blend.snap(1 if self._reduced_motion else 0)
            self._log_blend.target = 1

    def set_log(self, message: str, timestamp: str = "") -> None:
        self._set_log(message, timestamp)
        self._describe()
        self._wake()
        self.update()

    def set_progress(self, progress: float, *, elapsed: float | None = None) -> None:
        """只更新当前步骤，填满不会擅自进入下一步。"""
        if self._state != "running":
            raise RuntimeError("请先选择正在运行的步骤")
        progress = _number(progress, "进度", 1)
        elapsed = self._elapsed_s if elapsed is None else _number(elapsed, "耗时")
        before = self._values()
        self._progress, self._elapsed_s = progress, elapsed
        self._fill.target = progress
        if self._reduced_motion or self._paused:
            self._fill.snap(progress)
        self._set_clock(f"{int(elapsed)} s")
        self._notify(before)

    def advance(self, *, elapsed: float | None = None, message: str = "", timestamp: str = "") -> None:
        """记录上一步耗时，进入下一步。最后一步调用后进入完成态。"""
        if self._state != "running":
            raise RuntimeError("当前没有运行中的步骤")
        elapsed = self._elapsed_s if elapsed is None else _number(elapsed, "耗时")
        before = self._values()
        self._times[self._index] = elapsed
        if self._index + 1 == len(self._steps):
            self._finish(message, timestamp, sum(t for t in self._times if t is not None))
        else:
            self._enter(self._index + 1, 0.0, 0.0, message, timestamp)
        self._notify(before)

    def _finish(self, message, timestamp, total):
        self._state = "done"
        self._paused = False
        self._progress = 1
        self._fill.snap(1)
        self._transition = 0.0
        self._elapsed_s = total
        self._set_clock(_time_text(total))
        self._set_log(message, timestamp)

    def finish(self, message: str = "", *, timestamp: str = "", total: float | None = None) -> None:
        """完成流程，可显式指定总耗时。未记录的步骤不补造耗时。"""
        if self._state != "running":
            raise RuntimeError("当前没有运行中的步骤")
        if total is not None:
            total = _number(total, "总耗时")
        before = self._values()
        self._times[self._index] = self._elapsed_s
        if total is None:
            total = sum(t for t in self._times if t is not None)
        self._finish(message, timestamp, total)
        self._notify(before)

    def fail(self, message: str, *, timestamp: str = "") -> None:
        if self._state != "running":
            raise RuntimeError("当前没有运行中的步骤")
        before = self._values()
        self._state = "failed"
        self._paused = False
        self._fill.snap(self._progress)
        self._set_clock(_time_text(self._elapsed_s))
        self._transition = 0
        self._set_log(message, timestamp)
        self._notify(before)

    def _advance(self, seconds):
        moving = False
        for motion in (self._fill, self._step_blend, self._roll, self._log_blend,
                       self._stack, self._future):
            moving |= motion.advance(seconds, self._reduced_motion)
        if self._reduced_motion:
            self._transition, self._sweep = 1.0, 1.0
            return False
        self._transition += seconds
        if self._state == "running" and not self._paused:
            self._wave = (self._wave + seconds) % 3600
            self._sweep = min(1.0, self._sweep + seconds / 0.53)
            return True
        return moving or (self._state in ("done", "failed") and self._transition < 0.9)

    def _icon(self, p, name, ink, center, size=16, scale=1.0):
        key = name, ink.rgba(), size
        if key not in self._icons:
            if len(self._icons) >= 48:
                self._icons.clear()
            try:
                self._icons[key] = get_pixmap(name, size, ink, 1.8)
            except ValueError:
                self._icons[key] = get_pixmap("circle", size, ink, 1.8)
        p.save()
        p.translate(center)
        p.scale(scale, scale)
        p.drawPixmap(QPointF(-size / 2, -size / 2), self._icons[key])
        p.restore()

    @staticmethod
    def _panel(p, box, fill, border):
        p.setBrush(fill)
        p.setPen(QPen(border, 1))
        r = T("radius.lg")
        p.drawRoundedRect(box, r, r)

    def _history(self, p, main, transition, done):
        count = self._index + int(done)
        line = T("space.8")
        inset = T("layout.gutter")
        for age in range(min(3, count), 0, -1):
            index = count - age
            step = self._steps[index]
            depth = age - (1 - transition)
            box = QRectF(main.left() + depth * inset, main.top() - depth * line,
                         main.width() - depth * inset * 2, line + 4)
            p.save()
            visibility = transition if age == 1 else 1
            if count <= 3:
                visibility *= unit(self._stack.value - age + 1)
            p.setOpacity((1 - 0.08 * age) * visibility)
            self._panel(p, box, _ink("bg.base"), _ink("border"))
            y = box.top() + line / 2
            x = box.left() + T("space.4")
            self._icon(p, step.icon, _ink(step.color), QPointF(x, y), 14)
            p.setFont(TokenState.instance().font("sm", "medium"))
            duration = _time_text(self._times[index])
            w = p.fontMetrics().horizontalAdvance(duration) + 4
            _label(p, QRectF(x + 14, y - 12, box.width() - w - 48, 24),
                   step.title, _ink("text.secondary"))
            _label(p, QRectF(box.right() - w - 12, y - 12, w, 24),
                   duration, _ink("text.secondary"), Qt.AlignRight)
            p.restore()

    def _header(self, p, box, step, accent, transition):
        done = self._state == "done"
        failed = self._state == "failed"
        y = box.top() + T("space.5")
        start = box.left() + T("layout.card.pad_x")
        end = box.right() - T("layout.card.pad_x")
        if not done:
            ring = QRectF(end - 16, y - 8, 16, 16)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(_ink("border.strong"), 2))
            p.drawEllipse(ring)
            if failed:
                self._icon(p, "xmark", _ink("danger"), ring.center(), 12)
            if self._fill.value > 0:
                draw_arc(p, ring, 90, -360 * unit(self._fill.value),
                         QPen(accent, 2, Qt.SolidLine, Qt.RoundCap))
            end -= 24
        p.setFont(TokenState.instance().font("md", "medium"))
        clock_w = max(p.fontMetrics().horizontalAdvance(v) for v in
                      (self._display_seconds, self._old_seconds)) + 3
        clock_w = min(clock_w, max(36, box.width() * 0.35))
        clock = QRectF(end - clock_w, y - 12, clock_w, 24)
        self._crossfade(p, clock, self._old_seconds, self._display_seconds, unit(self._roll.value),
                        _ink("text.primary"), Qt.AlignRight)
        title = self._done_text if done else step.title
        icon = "check" if done else step.icon
        p.setFont(TokenState.instance().font("title.sm", "semibold"))
        size = 1.0 + (0.23 * math.sin(transition * math.pi) if done else 0)
        p.save()
        p.setOpacity(transition)
        p.translate(0, 6 * (1 - transition))
        self._icon(p, icon, accent, QPointF(start + 9, y), 18, size)
        _label(p, QRectF(start + 26, y - 14, clock.left() - start - 34, 28),
               title, _ink("danger" if failed else "text.primary"))
        p.restore()

    @staticmethod
    def _crossfade(p, box, old, new, t, ink, align):
        p.save()
        p.setClipRect(box, Qt.IntersectClip)
        for label, opacity, dy in ((old, 1 - t, -t), (new, t, 1 - t)):
            if opacity > 0:
                p.setOpacity(opacity)
                _label(p, box.translated(0, dy * box.height()), label, ink, align)
        p.restore()

    def _log_line(self, p, box, failure):
        t = unit(self._log_blend.value)
        p.save()
        p.setClipRect(box, Qt.IntersectClip)
        for (stamp, message), opacity, dy in ((self._old_log, 1 - t, -t), (self._log, t, 1 - t)):
            if opacity <= 0:
                continue
            p.setOpacity(opacity)
            rect = box.translated(0, dy * 12)
            if stamp:
                p.setFont(TokenState.instance().font("sm", "medium"))
                width = min(rect.width() * 0.42, p.fontMetrics().horizontalAdvance(stamp) + 2)
                _label(p, QRectF(rect.left(), rect.top(), width, rect.height()),
                       stamp, _ink("text.primary"))
                rect.adjust(width + T("layout.inline.gap"), 0, 0, 0)
            p.setFont(TokenState.instance().font("sm"))
            _label(p, rect, message, blend(_ink("text.secondary"), _ink("danger"), failure))
        p.restore()

    def _pills(self, p, box, seconds):
        ts = TokenState.instance()
        p.setFont(ts.font("sm", "medium"))
        widths = []
        gap = T("layout.icon.gap")
        remaining = box.width()
        records = [(i, t) for i, t in enumerate(self._times) if t is not None]
        for i, value in records:
            w = p.fontMetrics().horizontalAdvance(_time_text(value)) + 38
            if w + gap > remaining:
                break
            widths.append(w)
            remaining -= w + gap
        if len(widths) < len(records) and remaining < 48 and widths:
            widths.pop()
        x = box.left()
        y = box.center().y()
        for j, w in enumerate(widths):
            i, value = records[j]
            item = self._steps[i]
            t = unit((seconds - 0.12 - min(j, 7) * 0.045) / 0.23)
            p.save()
            p.setOpacity(t)
            p.translate(0, 6 * (1 - t))
            pill = QRectF(x, y - 14, w, 28)
            p.setBrush(blend(_ink("bg.base"), _ink(item.color), 0.12))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(pill, 14, 14)
            self._icon(p, item.icon, _ink(item.color), QPointF(x + 15, y), 14)
            _label(p, pill.adjusted(26, 0, -4, 0), _time_text(value), _ink("text.primary"))
            p.restore()
            x += w + gap
        extra = len(records) - len(widths)
        if extra > 0:
            _label(p, QRectF(x, y - 14, box.right() - x, 28), f"+{extra}", _ink("text.secondary"))

    def paintEvent(self, event):  # noqa: N802
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            done = self._state == "done"
            failed = self._state == "failed"
            age = 1.0 if self._reduced_motion else self._transition
            fail_mix = unit((age - 0.09) / 0.22) if failed else 0
            transition = (unit(age / 0.33) if done else unit(self._step_blend.value))
            rows = max(0, self._stack.value)
            future = max(0, self._future.value)
            h = T("space.16") * 2
            # 只在绘制中移动内容，避免每个阶段改变外层布局。
            pad = T("space.1")
            y = (self.height() - h - future * T("layout.inline.gap") + rows * T("space.8")) / 2
            main = QRectF(pad, y, self.width() - pad * 2, h)
            if failed and age < 0.38:
                shake = 2.7 * math.sin(age * 86) * (1 - age / 0.38)
                main.translate(shake, 0)
            gap = T("layout.inline.gap")
            for level in range(min(3, math.ceil(future)), 0, -1):
                inset = level * T("layout.gutter")
                box = main.adjusted(inset, 0, -inset, 0).translated(0, min(future, level) * gap)
                self._panel(p, box, _ink("bg.subtle"), _ink("border"))
            self._history(p, main, transition, done)
            surface = blend(_ink("bg.base"), _ink("danger.subtle"), fail_mix * 0.62)
            self._panel(p, main, surface, blend(_ink("border"), _ink("danger"), fail_mix * 0.48))
            if not self._steps:
                p.setFont(TokenState.instance().font("md"))
                _label(p, main, self._empty_text, _ink("text.secondary"), Qt.AlignCenter)
                return
            step = self._steps[max(0, self._index)]
            ink = blend(_ink(step.color), _ink("danger"), fail_mix)
            self._header(p, main, step, _ink("success") if done else ink, transition)
            x = T("layout.card.pad_x")
            band = main.adjusted(x, T("space.10"), -x, -T("space.10"))
            if done:
                self._pills(p, band, age)
            else:
                p.save()
                p.setOpacity(transition)
                p.translate(0, (1 - transition) * gap)
                sweep = 1.0 if (failed or self._reduced_motion or self._state == "idle") else self._sweep
                self._grid.paint(p, band, _ink(step.color), unit(self._fill.value),
                                 seconds=self._wave, sweep=sweep, failure=fail_mix)
                p.restore()
            log_box = QRectF(band.left(), band.bottom() + 6, band.width(), 28)
            self._log_line(p, log_box, fail_mix)
