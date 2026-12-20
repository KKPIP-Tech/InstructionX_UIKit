# -*- coding: utf-8 -*-
"""按实际像素检查数值、填充长度、方向和中间帧。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import math

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import components as C
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def check_progress(host):
    primary = QColor(T("color.primary")).rgb()
    for size in ("sm", "md", "lg"):
        bar = C.ProgressBar(size=size, parent=host)
        bar.show()
        for width in (42, 68, 200, 346):
            bar.resize(width, bar.height())
            for reverse in (False, True):
                bar.setInvertedAppearance(reverse)
                counts = []
                for value in range(101):
                    bar.setValue(value)
                    image = bar.grab().toImage()
                    row = image.height() // 2
                    ink = [x for x in range(image.width()) if image.pixelColor(x, row).rgb() == primary]
                    counts.append(len(ink))
                    if value == 50:
                        middle = ink
                assert counts[0] == 0 and counts[-1] > 0
                assert counts == sorted(counts), (size, width, reverse, counts)
                assert max(abs(counts[-1] * i / 100 - n) for i, n in enumerate(counts)) < 2.5
                if reverse:
                    assert middle[-1] == ink[-1]
                else:
                    assert middle[0] == ink[0]
        bar.hide()
    print("[通过] 三档进度条四种宽度正反向逐点测量，百分比位数变化不后退")


def check_circle(host):
    for width, stroke in ((60, 4), (80, 6), (110, 8)):
        circle = C.CircleProgress(width=width, stroke=stroke, parent=host)
        circle.show()
        for value in range(0, 101, 5):
            circle.set_value(value)
            image = circle.grab().toImage()
            center = image.width() / 2
            radius = (width - stroke) * image.devicePixelRatio() / 2
            for step in range(5, 100, 5):
                if abs(step - value) < 5:
                    continue
                angle = math.tau * step / 100
                point = QPoint(int(center + radius * math.sin(angle)),
                               int(center - radius * math.cos(angle)))
                color = image.pixelColor(point)
                token = "color.primary" if step < value else "color.bg.muted"
                expected = QColor(T(token))
                assert max(abs(a - b) for a, b in zip(color.getRgb(), expected.getRgb())) <= 2, (
                    width, step, value, color)
        circle.hide()
    print("[通过] 三种环形进度条从十二点顺时针推进，检查已填和未填弧段")


def main():
    app = QApplication.instance() or QApplication([])
    manager = ThemeManager.instance()
    manager.apply(app)
    host = QWidget()
    host.resize(480, 380)
    host.show()
    for mode in ("light", "dark"):
        manager.set_mode(mode)
        app.processEvents()
        check_progress(host)
        check_circle(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
