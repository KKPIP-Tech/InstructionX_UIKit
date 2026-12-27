# -*- coding: utf-8 -*-
"""单份设备反馈的只读切换。请求另一设备后，仍显示实际收到的设备标识。"""

from PySide6.QtCore import QRectF, Qt

from ..theme import T
from .drawing import ink, label, pen


class DeviceSelector:
    """宿主定义可选编号并负责编排切换，不在组件内保存各设备的数据副本。"""

    def _validate_config(self, options):
        super()._validate_config(options)
        keys = options[self._device_list]
        if (not isinstance(keys, tuple) or not all(isinstance(k, str) and k.strip() for k in keys)
                or len(set(keys)) != len(keys)):
            raise ValueError("请提供互不重复的设备标识")

    def _switch_device(self, step):
        keys = self._config[self._device_list]
        current = self._value(self._device_key, trusted=True)
        if keys:
            index = keys.index(current) if current in keys else (-1 if step > 0 else 0)
            target = keys[(index+step) % len(keys)]
        else:
            target = current
        if target:
            getattr(self, self._device_signal).emit(target)

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Left, Qt.Key_Right):
            if not event.isAutoRepeat():
                self._switch_device(1 if event.key() == Qt.Key_Right else -1)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if (event.button() == Qt.LeftButton and not self._details
                and self._selector().contains(event.position())):
            self._switch_device(1)
            return
        super().mousePressEvent(event)

    def _selector(self):
        gap = T("layout.inline.gap")
        return QRectF(gap, gap, min(220, self.width()*.54), self._hit_size())

    def _device_tab(self, p):
        box = self._selector()
        key = self._device_key
        state = self.quality(key)
        name = self._value(key, trusted=True) or self._text(state if state != "valid" else "unknown")
        p.setPen(pen("instrument.actual"))
        p.setBrush(ink("instrument.actual", .08))
        p.drawRoundedRect(box, T("radius.sm"), T("radius.sm"))
        extra = "  ›" if len(self._config[self._device_list]) > 1 else ""
        label(p, box.adjusted(4, 0, -4, 0), self._name(key)+"  "+name+extra,
              "instrument.actual", weight="medium")
        return box
