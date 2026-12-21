# -*- coding: utf-8 -*-
"""手册顶栏与示例窗口共用的品牌资源。"""

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit.theme import T


_LOGO = str(Path(__file__).resolve().parent / "assets" / "logo.png")


def window_icon() -> QIcon:
    """向平台提供原始正方形图标，由窗口系统选择所需尺寸。"""
    return QIcon(_LOGO)


class BrandMark(QWidget):
    """保留底色和原始比例，绘制时根据目标窗口的像素密度缩放。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source = QPixmap(_LOGO)
        side = T("space.8")
        self.setFixedSize(side, side)
        self.setAccessibleName("InstructionX")

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        radius = T("radius.md")
        mask = QPainterPath()
        mask.addRoundedRect(QRectF(self.rect()), radius, radius)
        painter.setClipPath(mask)
        size = self._source.size().scaled(self.size(), Qt.KeepAspectRatio)
        area = QRectF(0, 0, size.width(), size.height())
        area.moveCenter(QRectF(self.rect()).center())
        painter.drawPixmap(area, self._source, QRectF(self._source.rect()))
        painter.end()
