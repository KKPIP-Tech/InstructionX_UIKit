# -*- coding: utf-8 -*-
"""和宿主共享绘制、时间与输入的非窗口图层。"""

from __future__ import annotations

from collections.abc import Mapping
from time import monotonic

from PySide6.QtCore import QEvent, QObject, Qt, QThread, Signal
from shiboken6 import isValid

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from ..accessibility import set_accessible
from ..i18n import tr
from .channels import Channels, finite
from .model import DataMap, freeze


class Layer(QObject):
    """一个图层只能绑定一个兼容视口，移除后可显式挂到另一个宿主。"""

    quality_changed = Signal(str, str, str, arguments=["field", "old", "new"])
    _hosts = ()
    _title = "title"
    _defaults = {}
    _limits = {}
    _choices = {}
    _fields = {}

    def __init__(self):
        super().__init__()
        self._visible = True
        self._config = freeze(self._defaults)
        self._channels = Channels(self._fields)
        self._texts = {}

    def _check_thread(self):
        if QThread.currentThread() != self.thread():
            raise RuntimeError("图层设置器需要在界面线程运行")

    def _host(self):
        return self.parent()

    def _now(self):
        host = self._host()
        return host._now() if host else monotonic()

    def _paint_key(self):
        """只读视觉状态。默认无法判定，宿主应完整绘制。"""
        return None

    def _update(self):
        host = self._host()
        if host is not None:
            host._schedule(host._now())
            host._accessible()
            host.update()

    def _deadline(self, now):
        return self._channels.deadline

    def _refresh(self, now):
        changes = self._channels.refresh(now)
        if changes or self._channels.member_expired:
            self._changed()
            for change in changes:
                self.quality_changed.emit(*change)
        return bool(changes) or self._channels.member_expired

    def _changed(self):
        """清除不再有效的选中项。"""

    def _deselect(self):
        """释放选中项和拖动状态。"""

    def _text(self, key, default=None):
        if key in self._texts:
            return self._texts[key]
        if default is not None:
            return default
        host = self._host()
        return host._text(key) if host is not None else tr(self, "instrument." + key)

    def set_texts(self, texts: Mapping[str, str] | None = None, **labels) -> None:
        """覆盖图层文字。省略的键从宿主或翻译目录读取。"""
        self._check_thread()
        values = dict(texts or {}) | labels
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in values.items()):
            raise TypeError("文字键值应为字符串")
        self._texts = values
        self._update()

    def activate_session(self, source: str, session: str, channel: str = "") -> None:
        """在接收重连后的首个批次之前激活新会话。"""
        self._check_thread()
        self._channels.gate.activate(source, channel, session)

    def quality(self, field: str) -> str:
        """读取图层的单一字段质量。"""
        return self._channels.states[field]

    def set_visible(self, visible: bool) -> None:
        """显示或隐藏图层。隐藏时不占用键盘或鼠标操作。"""
        self._check_thread()
        self._visible = bool(visible)
        if not self._visible:
            self._deselect()
        self._update()

    def is_visible(self) -> bool:
        """查询显示开关，未接入宿主时也保留显示偏好。"""
        return self._visible

    def config(self) -> Mapping:
        """读取不可变图层选项。"""
        return self._config

    def set_config(self, **options) -> None:
        """原子更新图层显示选项。"""
        self._check_thread()
        if options.keys() - self._defaults.keys():
            raise TypeError("未知图层配置")
        values = freeze(dict(self._config) | options)
        for key, value in values.items():
            if isinstance(self._defaults[key], bool) and not isinstance(value, bool):
                raise ValueError(key)
            if key in self._choices and value not in self._choices[key]:
                raise ValueError(key)
            if key in self._limits:
                low, high = self._limits[key]
                if not finite(value) or not low <= value <= high:
                    raise ValueError(key)
        self._validate_config(values)
        self._config = values
        self._update()

    def _validate_config(self, options):
        pass

    def _input(self, event):
        return False

    def _paint(self, p):
        pass

    def _summary(self):
        return ""


class DataLayer(Layer):
    """共享独立的按字段过期输入，宿主清空显示不会自动重写图层。"""

    def data(self) -> DataMap | None:
        """最近提交的完整图层快照。"""
        return self._channels.packet

    def set_data(self, payload: DataMap | Mapping | None) -> None:
        """替换图层全部数据。None 清空。"""
        self._check_thread()
        now = self._now()
        if self._channels.publish(payload, now):
            changes = self._channels.refresh(now)
            self._changed()
            self._update()
            for change in changes:
                self.quality_changed.emit(*change)

    def reset_stream(self) -> None:
        """重置图层选择和回放序号。"""
        self._check_thread()
        self._channels.gate.clear()
        self.set_data(None)

    def _value(self, key):
        return self._channels.value(key, trusted=True)


_INPUT = {QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
          QEvent.MouseMove, QEvent.MouseButtonDblClick, QEvent.Wheel}


class LayerHost:
    """宿主持有 QObject 图层，绘制顺序按添加顺序，拾取从最上层开始。"""

    def add_layer(self, layer: Layer) -> Layer:
        """绑定兼容的非窗口图层并返回句柄。重复绑定同一图层不重复注册。"""
        self._check_thread()
        if not isinstance(layer, Layer) or self._title not in layer._hosts:
            raise TypeError("图层与宿主不兼容")
        if layer.thread() != self.thread() or layer.parent() not in (None, self):
            raise ValueError("图层已有宿主或处于其他线程")
        if layer not in self.layers():
            if len(self._layers) >= 32:
                raise ValueError("单一宿主最多绑定 32 个图层")
            layer.setParent(self)
            self._layers.append(layer)
            self.refresh_data()
            self._accessible()
            self.update()
        return layer

    def remove_layer(self, layer: Layer) -> None:
        """解绑并清除交互状态，移除后图层所有权回到调用方。"""
        self._check_thread()
        if layer in self.layers():
            layer._deselect()
            self._layers.remove(layer)
            layer.setParent(None)
            self._schedule(self._now())
            self._accessible()
            self.update()

    def _layer_key(self):
        values = []
        for layer in self.layers():
            if layer.is_visible():
                key = layer._paint_key()
                if key is None:
                    return None
                values.append((type(layer), key))
        return tuple(values)

    def layers(self) -> tuple:
        """按绘制顺序返回仍在宿主上的图层。"""
        self._layers[:] = [v for v in self._layers if isValid(v) and v.parent() is self]
        return tuple(self._layers)

    def event(self, event):
        if (event.type() in _INPUT and getattr(self, "_layers", None)
                and self.isEnabled() and not self._details):
            for layer in reversed(self.layers()):
                if layer._visible and layer._input(event):
                    event.accept()
                    self.update()
                    return True
        return super().event(event)


class BadgeHost(LayerHost):
    """为一组主读数的只读标注预留空间。"""

    def add_layer(self, layer):
        """每个主表只接受一个标记。"""
        if self.layers() and layer not in self.layers():
            raise ValueError("主表已有标记")
        return super().add_layer(layer)

    def _value_band(self):
        return next((v._reserved() for v in self.layers() if v.is_visible()), 0)


class VariantHost(LayerHost):
    """共享宿主的焦点、调度与视口，变体仅保存独立的配置和数据。"""

    def _variant_class(self):
        raise NotImplementedError

    def _variant(self):
        return next((v for v in self.layers() if v.is_visible()), None) if self._layers else None

    def add_layer(self, layer):
        """变体只允许一个实例，重复选择时复用同一份数据。"""
        if self.layers() and layer not in self.layers():
            raise ValueError("一个仪表仅允许一个变体")
        return super().add_layer(layer)

    def set_variant(self, key: str | None):
        """启用指定样式并返回变体句柄。传入 None 恢复原始显示与输入。"""
        self._check_thread()
        if key is not None and key != self._variant_key:
            raise ValueError("不支持的变体键")
        self._details = False
        handle = next(iter(self.layers()), None)
        if key is None:
            if handle is not None:
                handle.set_visible(False)
            return None
        if handle is None:
            cls = self._variant_class()
            handle = self.add_layer(cls())
        handle.set_visible(True)
        return handle

    def _title_text(self):
        active = self._variant()
        if active is not None:
            return self._text("title", active._text(active._title))
        return super()._title_text()

    def _accessible(self):
        active = self._variant()
        if active is not None:
            set_accessible(self, self._title_text(), active._summary() or self._text("empty"))
        else:
            super()._accessible()

    def leaveEvent(self, event):
        active = self._variant()
        if active is not None:
            active._deselect()
            self.update()
        super().leaveEvent(event)

    def event(self, event):
        if (getattr(self, "_layers", None) and event.type() in _INPUT and self.isEnabled()):
            active = self._variant()
            if active is not None:
                if event.type() == QEvent.KeyPress:
                    if event.key() in (Qt.Key_Tab, Qt.Key_Backtab):
                        return super().event(event)
                    if event.matches(QKeySequence.Copy):
                        QApplication.clipboard().setText(active._summary())
                        return True
                if active._input(event):
                    event.accept()
                    self.update()
                    return True
                event.ignore()
                return False
        return super().event(event)


class ComparisonHost(VariantHost):
    """发动机和推进设备共用的单量纲比较入口。"""

    _variant_key = "channel_comparison"

    def _variant_class(self):
        from ..components.instrument_controls import ChannelComparison

        return ChannelComparison
