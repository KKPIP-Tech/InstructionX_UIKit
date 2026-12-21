# -*- coding: utf-8 -*-
"""头像与图片跨屏缩放回归。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import Avatar, ImageView
from InstructionX_UIKit.components._cover_pixmap import CoverPixmap
from InstructionX_UIKit.theme import T, ThemeManager


def check_cover():
    """高分辨率源图、居中裁切、分数缩放、缓存复用及同尺寸替换。"""
    source = QPixmap(720, 320)
    outer = QColor(T("color.primary"))
    center = QColor(T("color.success"))
    source.fill(outer)
    painter = QPainter(source)
    painter.fillRect(200, 0, 320, 320, center)
    painter.end()
    source.setDevicePixelRatio(2)
    original = source.cacheKey()
    cover = CoverPixmap()
    bounds = QRect(0, 0, 113, 113)

    def paint(dpr):
        pixels = bounds.size() * dpr
        pm = QPixmap(pixels)
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        cover.draw(painter, bounds, source)
        painter.end()
        assert cover._image.size() == pixels and cover._image.devicePixelRatio() == dpr
        return pm.toImage()

    for dpr in (1, 1.25, 1.5, 1.75, 2, 2.5, 1.25, 1):
        image = paint(dpr)
        for x in (1, image.width() // 2, image.width() - 2):
            assert image.pixelColor(x, image.height() // 2) == center, (dpr, x)
        key = cover._image.cacheKey()
        assert paint(dpr) == image and cover._image.cacheKey() == key
        assert source.cacheKey() == original and source.devicePixelRatio() == 2
    source.fill(outer)
    assert paint(1).pixelColor(50, 50) == outer
    assert cover._image.cacheKey() != key
    print("[通过] 图像按目标屏幕像素居中裁切，往返缩放且不改动源图")


def check_widgets():
    source = QPixmap(512, 240)
    ink = QColor(T("color.success"))
    source.fill(ink)
    source.setDevicePixelRatio(2)
    avatar = Avatar(size=44)
    avatar.set_image(source)
    view = ImageView(source)
    view.resize(192, 120)
    for widget in (avatar, view):
        rendered = widget.grab().toImage()
        assert widget._cover._image.size() == widget.size() * rendered.devicePixelRatio()
        for x in (1, 2, 3):
            assert rendered.pixelColor(x * rendered.width() // 4, rendered.height() // 2) == ink
        assert widget._pixmap.devicePixelRatio() == 2
        widget.close()
        widget.deleteLater()
    print("[通过] 两倍源图覆盖头像和图片区域的左右两侧")


def main():
    app = QApplication([])
    ThemeManager.instance().apply(app)
    check_cover()
    check_widgets()


if __name__ == "__main__":
    main()
