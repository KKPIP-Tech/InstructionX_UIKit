# -*- coding: utf-8 -*-
"""基于事件快照的原生小型状态视图，保留 QWidget 输入和语言作用域。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPixmapCache
from PySide6.QtWidgets import QWidget

from ._display_feed import DisplayFeed
from ..icons import get_pixmap
from ..i18n import tr, watch
from ..theme import T, ThemeManager


class StatusWidget(QWidget):
    snapshot_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._texts = {}
        self._readonly = False
        self._feed = DisplayFeed(self, self._validate)
        self._feed.changed.connect(self._sync)
        self._feed.snapshot.connect(self.snapshot_requested)
        self.setFocusPolicy(Qt.StrongFocus)
        ThemeManager.instance().theme_changed.connect(self._sync)
        watch(self, "_sync")

    def _icon(self, painter, name, x, y, size, role):
        """复用同名、同尺寸与同色的图标。仅标准图标进入 Qt 的有界位图缓存。"""
        if not name:
            return
        color = QColor(T("color."+role))
        key = f"InstructionX.medical.icon/{name}/{size}/{color.rgba()}"
        pixmap = QPixmapCache.find(key)
        if pixmap is None:
            pixmap = get_pixmap(name, size, color)
            QPixmapCache.insert(key, pixmap)
        painter.drawPixmap(int(x), int(y), pixmap)

    def _text(self, key, **fields):
        if key in self._texts:
            return self._texts[key].format(**fields)
        return tr(self, "medical."+key, **fields)

    def _status(self):
        key = {"gap":"eventGap", "offline":"eventOffline", "expired":"eventExpired"}.get(self._feed.state)
        return self._text(key) if key else ""

    def set_texts(self, texts):
        """传入本实例的文案覆盖。空映射恢复作用域翻译。"""
        self._texts = dict(texts or {})
        self._sync()

    def set_read_only(self, enabled):
        """保留显示，停止请求宿主执行操作。"""
        self._readonly = bool(enabled)
        self._sync()

    def set_document(self, event):
        """显式安装完整 DisplayEvent 或传 None 清空当前来源。"""
        self._feed.reset(event)

    def apply_event(self, event):
        """接收同一来源的新修订，跳号的差分需待全量恢复。"""
        return self._feed.apply(event)

    def set_disconnected(self):
        """显式标记来源已失联，等待宿主交付新快照。"""
        self._feed.disconnect_source()

    def source_status(self):
        """返回当前来源引用、版本连续性及等待的修订。"""
        return self._feed.status()
