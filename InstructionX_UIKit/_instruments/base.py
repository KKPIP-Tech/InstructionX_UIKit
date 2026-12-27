# -*- coding: utf-8 -*-
"""只读仪表基座。界面线程接收完整快照，状态变化逐次派发，绘制由 Qt 合并。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from math import ceil, isfinite
from time import monotonic

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QKeySequence, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from ..accessibility import set_accessible
from .._viewport_activity import ViewportActivity
from ..i18n import tr, watch
from ..theme import T, ThemeManager
from ..tokens import DENSITY_PROFILES, TokenState
from .channels import Channels, unit_name
from .drawing import StaticLayer, clipped, ink, label, pen
from .model import DataMap, EchoFrame, PanelFrame, freeze


class Instrument(QWidget):
    """可读屏的自绘仪表。业务输入与提示文字均由宿主控制。"""

    quality_changed = Signal(str, str, str, arguments=["field", "old", "new"])
    _fields = {}
    _defaults = {}
    _choices = {}
    _limits = {}
    _title = "title"
    _payload = DataMap
    _defer_data_update = False
    _panel_surface = None
    _preferred = (240, 240)
    _minimum = (160, 160)

    def __init__(self, parent: QWidget | None = None, *, clock: Callable[[], float] | None = None):
        """传入以秒为单位的单调时钟。自定义时钟在暂停或跳转后可调用 refresh_data。"""
        super().__init__(parent)
        self._clock = monotonic if clock is None else clock
        self._channels = Channels(self._fields, self._payload)
        self._layers = []
        self._config = freeze(self._defaults)
        self._texts = {}
        self._static = StaticLayer()
        self._last_data_region = None
        self._active = True
        self._details = False
        self._detail_index = 0
        self._expiry = QTimer(self)
        self._expiry.setSingleShot(True)
        self._expiry.setTimerType(Qt.PreciseTimer)
        self._expiry.timeout.connect(self.refresh_data)
        self._activity = ViewportActivity(self)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setProperty("accessible_role", type(self).__name__)
        ThemeManager.instance().theme_changed.connect(self._invalidate)
        TokenState.instance().token_changed.connect(self._invalidate)
        watch(self)
        self._retranslate()

    def update(self, *args):
        surface = self._panel_surface
        if surface is None or not surface.schedule():
            super().update(*args)

    def _check_thread(self):
        if self.thread() != QThread.currentThread():
            raise RuntimeError("请在仪表所属的界面线程设置数据")

    def _now(self) -> float:
        now = float(self._clock())
        if not isfinite(now):
            raise ValueError("时钟需要返回有限秒数")
        return now

    def set_config(self, **options) -> None:
        """原子覆盖显示选项。未知键抛出 TypeError，非法范围抛出 ValueError。"""
        self._check_thread()
        unknown = options.keys() - self._defaults.keys()
        if unknown:
            raise TypeError(f"未知配置项 {unknown}")
        candidate = freeze(dict(self._config) | options)
        for key, value in candidate.items():
            default = self._defaults[key]
            if isinstance(default, bool) and not isinstance(value, bool):
                raise ValueError(key)
            if isinstance(default, str) and not isinstance(value, str):
                raise ValueError(key)
            if type(default) in (int, float) and (
                type(value) not in (int, float) or abs(value) > 1e100 or not isfinite(value)
            ):
                raise ValueError(key)
            if key in self._choices and value not in self._choices[key]:
                raise ValueError(key)
            if key in self._limits:
                low, high = self._limits[key]
                if not low <= value <= high:
                    raise ValueError(key)
        self._validate_config(candidate)
        old, self._config = self._config, candidate
        self._configured(old)
        self._invalidate()

    def _validate_config(self, candidate):
        pass

    def _configured(self, previous):
        pass

    def config(self) -> Mapping:
        """读取当前不可变的显示配置。清空数据不会重置它。"""
        return self._config

    def set_texts(self, texts: Mapping[str, str] | None = None, **labels: str) -> None:
        """替换实例的标题、字段、单位与状态文字。空字符串保留，省略的键跟随语言。"""
        self._check_thread()
        values = dict(texts or {}) | labels
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in values.items()):
            raise TypeError("仪表文案的键和值必须是字符串")
        self._texts = values
        self._retranslate()

    def _text(self, key: str, fallback=None) -> str:
        if key in self._texts:
            return self._texts[key]
        if fallback is not None:
            return fallback
        return tr(self, "instrument." + key)

    def _name(self, field):
        return self._text(field, tr(self, "instrument." + self._title + "." + field)
                          if self._title != "title" else field)

    def _title_text(self):
        return self._text("title", self._text(self._title))

    def _unit(self, field):
        unit = unit_name(self._fields[field].rstrip("?")) or self._channels.readings[field].unit
        return self._text("unit." + field, self._text("unit." + unit, unit))

    def _retranslate(self):
        self._accessible()
        self._invalidate()

    def _invalidate(self, *_):
        self._last_data_region = None
        self._static.clear()
        self.update()

    def activate_session(self, source: str, session: str, channel: str = "") -> None:
        """显式启用来源的新会话。整帧通道默认为空，分路未指定通道时使用字段名。"""
        self._check_thread()
        self._channels.gate.activate(source, channel, session)

    def reset_stream(self) -> None:
        """在宿主明确重启或跳转时清除时效和序号。保持显示配置。"""
        self._check_thread()
        self._channels.gate.clear()
        self._publish(None)

    def _publish(self, payload):
        self._check_thread()
        now = self._now()
        previous = self._channels.packet
        if not self._channels.publish(payload, now):
            self.refresh_data()
            return
        self._sync(now, previous, True)

    def refresh_data(self) -> None:
        """立即重新判断时效。内置时钟在可见期间自动调度，无需外部轮询。"""
        self._check_thread()
        self._sync(self._now(), self._channels.packet, False)

    def _sync(self, now, previous, published):
        changes = self._channels.refresh(now)
        if self._layers:
            for layer in self.layers():
                if layer._refresh(now):
                    self._accessible()
                    self.update()
        if changes or published or self._channels.member_expired:
            self._changed(previous)
            if changes or self._channels.member_expired or self.hasFocus() or self._channels.packet is None:
                self._accessible()
            if not self._defer_data_update:
                if self._panel_surface is not None and not self._panel_surface.isHidden():
                    self.update()
                else:
                    self._update_data()
        self._schedule(now)
        for change in changes:
            self.quality_changed.emit(*change)

    def _update_data(self):
        """由本次观测触发的绘制。未知影响范围时重画整个仪表。"""
        self.update()

    def _update_marks(self, background, *boxes):
        """仅重画固定底图上变化的标记与读数。连续发布由 Qt 合并每次的旧、新区域。"""
        previous = self._last_data_region
        if not boxes or self._details or self._layers or not self._running():
            self._last_data_region = None
            self.update()
            return
        area = QRegion()
        for box in boxes:
            area |= box.toAlignedRect()
        key = self.size(), self.devicePixelRatioF(), background
        self._last_data_region = key, area
        if previous is None or previous[0] != key:
            self.update()
        else:
            self.update(area | previous[1])

    def _changed(self, previous):
        """在字段失效或整帧发布后更新依赖的显示状态。"""

    def _running(self):
        return self._active and self.isVisible() and not self.window().isMinimized()

    def _schedule(self, now):
        self._expiry.stop()
        end = self._channels.deadline
        if self._layers:
            for layer in self.layers():
                target = layer._deadline(now)
                if target is not None:
                    end = target if end is None else min(target, end)
        if end is not None and self._running():
            delay = min(2_000_000, max(0, end - now))
            self._expiry.start(max(1, ceil(delay * 1000)))

    def quality(self, field: str) -> str:
        """读取指定字段当前的有效性，包含静默过期。"""
        return self._channels.states[field]

    def _value(self, field, *, trusted=False):
        return self._channels.value(field, trusted=trusted)

    def _format(self, field):
        """标量默认格式，结构化读数由相应仪表提供详情。"""
        value = self._value(field)
        if value is None:
            return self._text("blank")
        if isinstance(value, bool):
            return self._text("on" if value else "off")
        if isinstance(value, datetime):
            return value.isoformat(timespec="seconds")
        if isinstance(value, str):
            return value
        if isinstance(value, (int, float)):
            unit = self._unit(field)
            return f"{value:g}" + (("" if unit == "°" else " ") + unit if unit else "")
        return str(len(value))

    def _describe(self, field):
        reading = self._channels.readings[field]
        frame = self._channels.packet
        meta = frame.meta if frame is not None else None
        source = reading.source or (meta.source if meta else "")
        reason = reading.reason or (meta.reason if meta else "")
        return " ".join(filter(None, (self._name(field), self._format(field), reading.reference,
                                      source, self._text(self.quality(field)), reason)))

    def _summary(self):
        return " · ".join(self._describe(field) for field in self._fields)

    def _accessible(self):
        summary = self._summary()
        if self._layers:
            summary = " · ".join(filter(None, (summary, *(v._summary() for v in self.layers()
                                                    if v._visible or getattr(v,"_always_summarize",False)))))
        set_accessible(self, self._title_text(), summary or self._text("empty"))

    def _hit_size(self):
        return DENSITY_PROFILES.get(self.property("density"), DENSITY_PROFILES["standard"]).hit_target

    def sizeHint(self):
        return QSize(*self._preferred)

    def minimumSizeHint(self):
        return QSize(*self._minimum)

    def on_ui_deactivated(self):
        """页面休眠时暂停计时，不积压绘制任务。"""
        self._active = False
        self._last_data_region = None
        self._static.clear()
        self._expiry.stop()

    def on_ui_activated(self):
        """一次重算当前时效，不补播隐藏期间的中间帧。"""
        self._active = True
        self.refresh_data()

    def _suspend(self):
        self._last_data_region = None
        self._static.clear()
        self._expiry.stop()

    def _restore(self):
        self.refresh_data()

    def showEvent(self, event):
        super().showEvent(event)
        if self._activity.attach():
            self._restore()
        self._accessible()

    def hideEvent(self, event):
        self._activity.detach()
        self._suspend()
        super().hideEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if hasattr(self, "_static") and event.type() in (
            QEvent.FontChange, QEvent.PaletteChange, QEvent.EnabledChange, QEvent.LanguageChange
        ):
            self._invalidate()

    def focusInEvent(self, event):
        self._accessible()
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._details = False
        self.update()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if event.matches(QKeySequence.Copy):
            QApplication.clipboard().setText(self._summary())
        elif key in (Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            self._details = not self._details
        elif key == Qt.Key_Escape and self._details:
            self._details = False
        elif self._details and key in (Qt.Key_Up, Qt.Key_Down) and self._fields:
            self._detail_index = (self._detail_index + (1 if key == Qt.Key_Down else -1)) % len(self._fields)
        else:
            return super().keyPressEvent(event)
        event.accept()
        self.update()

    def _draw_details(self, p, area):
        p.fillRect(area, ink("bg.elevated"))
        gap = T("layout.inline.gap")
        area = area.adjusted(gap, gap, -gap, -gap)
        line = self._hit_size()
        fields = tuple(self._fields)
        n = max(1, int(area.height() / line) - 1)
        start = min(max(0, self._detail_index - n + 1), max(0, len(fields) - n))
        head = QRectF(area.x(), area.y(), area.width(), line)
        label(p, head, self._text("details"), align=Qt.AlignLeft, weight="semibold")
        for i, field in enumerate(fields[start:start+n], start=1):
            row = head.translated(0, i * line)
            if self._detail_index == start + i - 1:
                p.fillRect(row, ink("primary.subtle"))
            label(p, row.adjusted(gap, 0, -gap, 0), self._describe(field), align=Qt.AlignLeft)

    def _draw(self, p, area):
        label(p, area, self._text("empty"), "text.secondary")

    def _variant(self):
        return None

    def _draw_layers(self, p):
        if self._layers:
            for layer in self.layers():
                if layer._visible:
                    p.save()
                    try:
                        layer._paint(p)
                    finally:
                        p.restore()

    def paintEvent(self, event):
        with QPainter(self) as p:
            # 不透明背景先覆盖完整设备像素，防止分数缩放时最下行或最右列混入上一帧。
            p.fillRect(self.rect(), ink("bg.base"))
            self._paint_foreground(p, event.region())

    def _draw_visible(self, p, area, region):
        """局部刷新时仍按完整表面布局，复杂的标注可跳过更新范围以外的部分。"""
        self._draw(p, area)

    def _paint_foreground(self, p, region):
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        area = QRectF(self.rect())
        if not self.isEnabled():
            p.setOpacity(.6)
        with clipped(p, area.adjusted(2, 2, -2, -2)):
            if self._variant() is not None:
                self._draw_layers(p)
            elif self._details:
                self._draw_details(p, area)
            else:
                self._draw_visible(p, area, region)
                self._draw_layers(p)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(pen("focus"))
            p.drawRoundedRect(area.adjusted(.5, .5, -.5, -.5), T("radius.sm"), T("radius.sm"))


class DataInstrument(Instrument):
    """接受命名读数的仪表。"""

    def set_data(self, payload: DataMap | Mapping | None) -> None:
        """完整替换当前读数，省略的可选通道被清除。None 清空全部读数。"""
        self._publish(payload)

    def data(self) -> DataMap | None:
        """返回最近接受的不可变快照，保留过期历史，当前有效性见 quality。"""
        return self._channels.packet


class EchoInstrument(Instrument):
    """接受完整回波与覆盖信息的仪表。"""

    _payload = EchoFrame
    _preferred = (640, 400)
    _minimum = (320, 240)

    def set_echo_frame(self, payload: EchoFrame | Mapping | None) -> None:
        """原子替换整个扫描单元。None 清空回波。"""
        self._publish(payload)

    def echo_frame(self) -> EchoFrame | None:
        """返回最近接受的回波快照。"""
        return self._channels.packet


class PanelInstrument(Instrument):
    """同一逻辑时刻的组合显示。"""

    _payload = PanelFrame

    def set_frame(self, payload: PanelFrame | Mapping | None) -> None:
        """替换组合显示所需的全部子数据，保留显示配置。"""
        self._publish(payload)

    def frame(self) -> PanelFrame | None:
        """返回最近接受的完整快照。"""
        return self._channels.packet
