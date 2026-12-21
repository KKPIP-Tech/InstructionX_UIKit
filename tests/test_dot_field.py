# -*- coding: utf-8 -*-
"""点阵进度的像素边界、扫光、失败着色与网格复用。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager, T
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components._dot_field import DotField


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    dots = DotField()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        for dpr in (1, 1.25, 1.5, 2):
            def render(progress, seconds=0, failure=0, sweep=1):
                image = QImage(round(380 * dpr), round(48 * dpr), QImage.Format_ARGB32_Premultiplied)
                image.setDevicePixelRatio(dpr)
                image.fill(Qt.transparent)
                with QPainter(image) as p:
                    p.setRenderHint(QPainter.Antialiasing)
                    dots.paint(p, QRectF(0, 0, 380, 48), QColor(T("color.primary")),
                               progress, seconds=seconds, failure=failure, sweep=sweep)
                return image

            start = render(0)
            cells = dots._cells
            normal = render(0.5)
            assert start != normal and normal == render(0.5)
            assert normal != render(0.5, 0.4)
            assert normal != render(0.5, sweep=0.7)
            assert normal != render(0.5, failure=1)
            assert normal.copy(0, 0, 60, 44) != start.copy(0, 0, 60, 44)
            assert normal.copy(int(290 * dpr), 0, 60, 44) == start.copy(int(290 * dpr), 0, 60, 44)
            assert dots._cells is cells
            assert len(cells) == int(380 * dpr // round(3 * dpr))
            assert abs(cells[0][0].width() * dpr - round(2 * dpr)) < 0.001
            for progress in (0, 0.002, 0.998, 1):
                levels = dots._groups(progress, 34.0, 0.06, 0.2)
                assert sum(map(len, levels)) == dots._cols * dots._rows
    app.processEvents()
    print("[通过] 两套主题、四档缩放、前沿方向、扫光、故障和缓存复用")


if __name__ == "__main__":
    with checked_callbacks():
        main()
