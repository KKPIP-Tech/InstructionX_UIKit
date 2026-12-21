# -*- coding: utf-8 -*-
"""跨屏动画源、缓存与暂停进度。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from unittest.mock import patch

from PySide6.QtCore import QAbstractAnimation, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget
from shiboken6 import delete

from InstructionX_UIKit.anim import property as anim
from InstructionX_UIKit.theme import T, ThemeManager


class Face(QWidget):
    def __init__(self, parent, color):
        super().__init__(parent)
        self.ink = QColor(T(color))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.ink)
        painter.end()


def switch_ratio(overlay, source, ratio):
    with (patch.object(overlay, "devicePixelRatioF", return_value=ratio),
          patch.object(source, "devicePixelRatioF", return_value=ratio)):
        overlay.grab()
        pm = overlay._pm
        assert pm.devicePixelRatio() == ratio
        assert pm.size() == source.size() * ratio
        assert pm.toImage().pixelColor(pm.rect().center()) == source.ink
        overlay.grab()
        assert overlay._pm.cacheKey() == pm.cacheKey()
        return pm.cacheKey()


def check_sessions(root):
    target = Face(root, "color.primary")
    target.resize(160, 48)
    target.show()
    handles = [anim.float_loop(target, duration=3000), anim.pulse_glow(target, duration=3000)]
    for handle in handles:
        handle.pause()
        handle.setCurrentTime(400)
    layers = root.findChildren(anim._SnapshotOverlay)
    assert len(layers) == 2 and target.isHidden()
    hold = target._uik_snap_hold
    first = 1.75 if hold.pixmap.devicePixelRatio() == 2.0 else 2.0
    for ratio in (first, 1.25, 1.5, 1.0, 2.0):
        for layer in layers:
            layer._blur_level(2)
            layer._glow_image(5, target.ink)
        with patch.object(anim, "_grab_pixmap", wraps=anim._grab_pixmap) as capture:
            keys = [switch_ratio(layer, target, ratio) for layer in layers]
            assert capture.call_count == 1, capture.call_count
        assert keys[0] == keys[1] == hold.pixmap.cacheKey()
        for layer in layers:
            assert not layer._blur_cache
            assert layer._shadow_frames is None or layer._shadow_frames._dpr == ratio
        for handle in handles:
            assert handle.state() == QAbstractAnimation.Paused and handle.currentTime() == 400
    for handle in handles:
        handle.stop()
    assert target.isVisible() and hold.pixmap is None
    delete(target)
    print("[通过] 跨屏浮动与辉光共用一次采样，清除旧缓存并保留暂停进度")


def check_page(root):
    stack = QStackedWidget(root)
    stack.resize(256, 160)
    old = Face(stack, "color.primary")
    new = Face(stack, "color.success")
    stack.addWidget(old)
    stack.addWidget(new)
    stack.show()
    stack.setCurrentIndex(1)
    stack.setCurrentIndex(0)
    handle = anim.page_transition(stack, 1, kind="slide", duration=3000)
    handle.pause()
    handle.setCurrentTime(500)
    layer = stack.findChild(anim._SnapshotOverlay)
    for ratio in (2.0, 1.25, 1.5, 1.0):
        switch_ratio(layer, new, ratio)
        assert stack.currentWidget() is old and handle.currentTime() == 500
    handle.stop()
    assert stack.currentWidget() is old
    delete(stack)
    print("[通过] 滑入动画跨屏继续显示目标页，中止后保留原页")


def main():
    app = QApplication([])
    ThemeManager.instance().apply(app)
    root = QWidget()
    root.setAttribute(Qt.WA_ShowWithoutActivating)
    root.resize(360, 240)
    root.show()
    QTest.qWait(50)
    try:
        check_sessions(root)
        check_page(root)
    finally:
        delete(root)


if __name__ == "__main__":
    main()
