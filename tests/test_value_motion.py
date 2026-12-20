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
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QProgressBar, QSlider, QStyle, QStyleOptionSlider, QToolTip, QWidget,
)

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


def check_slider(host):
    for size in ("sm", "md", "lg", None):
        for vertical in (False, True):
            for direction in (Qt.LeftToRight, Qt.RightToLeft):
                for reverse in (False, True):
                    orientation = Qt.Vertical if vertical else Qt.Horizontal
                    if size:
                        sl = C.Slider(size=size, parent=host)
                        sl.setFixedWidth(230)
                        thickness = sl.height()
                        sl.show()
                        sl.setOrientation(orientation)
                        assert sorted([sl.width(), sl.height()]) == [thickness, 230]
                    else:
                        sl = QSlider(orientation, parent=host)
                        sl.resize(28, 230) if vertical else sl.resize(230, 28)
                    sl.setRange(-25, 75)
                    sl.setLayoutDirection(direction)
                    sl.setInvertedAppearance(reverse)
                    sl.show()
                    flipped = bool(vertical or direction == Qt.RightToLeft) != reverse
                    for enabled in (True, False):
                        sl.setEnabled(enabled)
                        for percent in (0, 25, 50, 75, 100):
                            sl.setValue(percent - 25)
                            opt = QStyleOptionSlider()
                            sl.initStyleOption(opt)
                            knob = sl.style().subControlRect(
                                QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, sl)
                            axis = knob.center().y() if vertical else knob.center().x()
                            span = 230 - (knob.height() if vertical else knob.width())
                            expected = 115 + (50 - percent if flipped else percent - 50) * span / 100
                            assert abs(axis - expected) <= 1.5, (axis, expected)
                            image = sl.grab().toImage()
                            dpr = image.devicePixelRatio()
                            for pos in range(12, 222, 8):
                                if abs(pos - axis) < 15:
                                    continue
                                x, y = (sl.width() // 2, pos) if vertical else (pos, sl.height() // 2)
                                token = "color.bg.muted"
                                if (pos < axis) != flipped:
                                    token = "color.primary" if enabled else "color.text.disabled"
                                got = image.pixelColor(round(x * dpr), round(y * dpr))
                                assert got == QColor(T(token)), (
                                    size, vertical, direction, reverse, enabled, percent, pos, got, token)
                    sl.hide()
    print("[通过] 滑块切换方向、反向、禁用及双向排版，手柄两侧逐段核对")

def check_tracking(host):
    slider = C.Slider(value=10, parent=host)
    slider.resize(240, slider.height())
    slider.setTracking(False)
    slider.show()
    opt = QStyleOptionSlider()
    slider.initStyleOption(opt)
    start = slider.style().subControlRect(
        QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, slider).center()
    end = QPoint(180, start.y())
    QTest.mousePress(slider, Qt.LeftButton, pos=start)
    QTest.mouseMove(slider, end)
    assert slider.value() == 10 and slider.sliderPosition() > 65
    assert QToolTip.text() == str(slider.sliderPosition())
    QTest.mouseRelease(slider, Qt.LeftButton, pos=end)
    assert slider.value() == slider.sliderPosition() > 65
    slider.hide()
    print("[通过] 关闭跟踪时按手柄实时位置提示，松手才提交数值")


def check_native_progress(host):
    for rtl in (False, True):
        for text in (True, False):
            bar = QProgressBar(host)
            bar.setFormat("%p%")
            bar.setTextVisible(text)
            bar.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            bar.resize(240, 28)
            bar.show()
            for enabled in (True, False):
                bar.setEnabled(enabled)
                fill = QColor(T("color.primary" if enabled else "color.text.disabled"))
                for value in (0, 10, 45, 50, 55, 90, 100):
                    bar.setValue(value)
                    image = bar.grab().toImage()
                    dpr = image.devicePixelRatio()
                    split = round((240 - (T("space.12") if text else 0)) * dpr)
                    row = [image.pixelColor(x, image.height() // 2) for x in range(split)]
                    assert abs(row.count(fill) - split * value / 100) < 3, (rtl, enabled, value)
                    if value <= 90:
                        assert QColor(T("color.bg.muted")) in row
                    if text and enabled:
                        ink = QColor(T("color.text.primary"))
                        pixels = [image.pixelColor(x, y) for x in range(split, image.width())
                                  for y in range(image.height())]
                        assert min(abs(c.lightness() - ink.lightness()) for c in pixels) < 50
            bar.hide()
    print("[通过] 原生进度条启用与禁用配色、低值填充和独立百分比文字")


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
        check_native_progress(host)
        check_circle(host)
        check_slider(host)
        check_tracking(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
