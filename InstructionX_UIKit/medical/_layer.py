# -*- coding: utf-8 -*-
"""原生绘制层的唯一宿主、输入与释放边界。"""

from PySide6.QtCore import QObject
from shiboken6 import isValid


class Layer(QObject):
    def __init__(self):
        super().__init__()
        self._visible = True
        self._slot = object()
        self._links = []

    def _attach(self, host):
        if self.parent() is not None:
            raise ValueError("layer.attached")
        self.setParent(host)

    def _connect(self, signal, slot):
        self._links.append(signal.connect(slot))

    def _detach(self, host):
        for connection in self._links:
            QObject.disconnect(connection)
        self._links.clear()
        self.setParent(None)

    def _refresh(self):
        if (view := self.parent()) is not None and isValid(view):
            view._refresh()

    @property
    def visible(self):
        """当前是否参与绘制和交互。"""
        return self._visible

    def set_visible(self, enabled):
        """暂停或恢复此层绘制与交互。"""
        self._visible = bool(enabled)
        self._refresh()

    def detach(self):
        """从宿主移除此层，并断开本层持有的连接。"""
        if (view := self.parent()) is not None:
            view.remove_layer(self)
