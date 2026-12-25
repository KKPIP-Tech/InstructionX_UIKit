# -*- coding: utf-8 -*-
"""窄面板中的可换行文字，保留原始文案供读取和辅助技术使用。"""

from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QLabel


class WrappedLabel(QLabel):
    """优先按词换行，连续路径和长标识符也可折行。"""

    def __init__(self, parent=None, *, reserve_height=False):
        super().__init__(parent)
        self._reserve_height = reserve_height
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(True)

    def minimumSizeHint(self):  # noqa: N802
        return QSize(self.fontMetrics().height(), self.fontMetrics().height())

    def heightForWidth(self, width):  # noqa: N802
        flags = Qt.TextWordWrap | Qt.TextWrapAnywhere
        return self.fontMetrics().boundingRect(
            QRect(0, 0, max(1, width), 0), flags, self.text()).height()

    def _reserve(self):
        # 滚动布局会压缩 QLabel，按当前可用宽度锁定所需高度。量算不依赖旧高度。
        if self._reserve_height and self.width() > 0:
            height = self.heightForWidth(self.width())
            if self.minimumHeight() != height:
                self.setMinimumHeight(height)

    def setText(self, text):  # noqa: N802
        super().setText(text)
        if self.isVisible():
            self._reserve()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._reserve()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._reserve()

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.FontChange and self.isVisible():
            self._reserve()

    def paintEvent(self, event):  # noqa: N802
        flags = self.alignment().value | Qt.TextWordWrap.value | Qt.TextWrapAnywhere.value
        with QPainter(self) as p:
            p.setPen(self.palette().windowText().color())
            p.drawText(self.rect(), flags, self.text())
