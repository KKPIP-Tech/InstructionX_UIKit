# -*- coding: utf-8 -*-
"""通过作品集预览不等高卡片的重排、收藏及键盘访问。"""

from PySide6.QtCore import QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from InstructionX_UIKit.components import Dialog, IconButton
from InstructionX_UIKit.layouts import Waterfall
from InstructionX_UIKit.theme import T, ThemeManager

from ...manual.primitives import column, icon, ink, label
from ..layout_samples import WATERFALL_ITEMS
from .common import row
from .landscape import Landscape, paint_scene


class _Photo(QAbstractButton):
    """点击打开同一幅原生矢量图，悬停时仅重绘当前画幅。"""

    def __init__(self, parent, title, style, variant):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName("预览" + title)
        self.style_key, self.variant = style, variant
        self._amount = 0.0
        self._zoom = QVariantAnimation(self)
        self._zoom.setDuration(T("duration.normal"))
        self._zoom.setEasingCurve(T("easing.standard"))
        self._zoom.valueChanged.connect(self._animate)
        ThemeManager.instance().theme_changed.connect(self.update)

    def _animate(self, value):
        self._amount = value
        self.update()

    def _move(self, value):
        self._zoom.stop()
        self._zoom.setStartValue(self._amount)
        self._zoom.setEndValue(value)
        self._zoom.start()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._move(1.)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._move(0.)

    def hideEvent(self, event):
        self._zoom.stop()
        self._amount = 0.
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        paint_scene(painter, area, self.style_key, self.variant, self._amount)
        if self.hasFocus() and self.window().isActiveWindow():
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(ink("focus"), T("layout.indicator.w")))
            painter.drawRoundedRect(area, T("radius.lg"), T("radius.lg"))
        painter.end()


class Artwork(QWidget):
    def __init__(self, index, record):
        super().__init__()
        title, key, ratio, _ = record
        self.title = title
        self.setFixedHeight(T("space.16") + T("space.10") * ratio)
        layout = column(self, "space.1")
        self.cover = _Photo(self, title, key.split(".")[1], index)
        self.cover.clicked.connect(self._enlarge)
        layout.addWidget(self.cover, 1)
        caption = row()
        caption.addWidget(label(self, title, "lg", "semibold"))
        caption.addStretch(1)
        self.save = IconButton(parent=self, accessible_name="收藏" + title)
        self.save.setCheckable(True)
        self.save.setChecked(index in (1, 4))
        self.save.toggled.connect(self._update)
        caption.addWidget(self.save)
        layout.addLayout(caption)
        ThemeManager.instance().theme_changed.connect(self._update)
        self._update()

    def _update(self):
        saved = self.save.isChecked()
        self.save.set_icon(icon("bookmark-solid" if saved else "bookmark", T("space.4"),
                                "primary" if saved else "text.secondary"))
        self.save.setToolTip("移出收藏" if saved else "加入收藏")

    def _enlarge(self):
        dialog = Dialog(self, title=self.title, ok_text="关闭", show_cancel=False)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        cover = Landscape(self.cover.style_key, self.cover.variant, dialog)
        cover.setMinimumSize(T("space.16") * 7, T("space.16") * 4)
        dialog.set_content(cover)
        dialog.show()


class Gallery(Waterfall):
    def __init__(self):
        self.prints = [Artwork(index, item) for index, item in enumerate(WATERFALL_ITEMS)]
        super().__init__(items=self.prints)
