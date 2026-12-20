# -*- coding: utf-8 -*-
"""预算滑块组的拖动、限制、实际读数及信号一致性。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit.components.budget_slider import BudgetSliderGroup, BudgetSpec
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def check_drag(host):
    group = BudgetSliderGroup(specs=[BudgetSpec("甲", value=25), BudgetSpec("乙", value=50)],
                              cap=90, parent=host)
    group.resize(620, 315)
    group.show()
    QApplication.processEvents()
    slider = group.row(0).slider
    slider.setFocus()
    bounds, presses, releases = [], [], []
    group.limitReached.connect(bounds.append)
    slider.sliderPressed.connect(lambda: presses.append(True))
    slider.sliderReleased.connect(lambda: releases.append(True))

    def point(value, offset=0):
        return QPoint(round(slider._pos(value)) + offset, slider.height() // 2)

    for value in range(101):
        assert slider._value_at(slider._pos(value)) == value
    for offset in (6, -6):
        QTest.mousePress(slider, Qt.LeftButton, pos=point(25, offset))
        assert slider.isSliderDown() and slider.value() == 25
        QTest.mouseMove(slider, point(30, offset))
        assert slider.value() == 30
        QTest.mouseRelease(slider, Qt.LeftButton, pos=point(25, offset))
        assert not slider.isSliderDown() and slider.value() == 25
    QTest.mouseDClick(slider, Qt.RightButton, pos=point(10))
    assert slider.value() == 25
    QTest.mousePress(slider, Qt.LeftButton, pos=point(25))
    for value in range(25, 90):
        QTest.mouseMove(slider, point(value))
        assert group.values() == [min(40, value), 50]
        assert slider.wall_units() == 40
    QTest.mouseRelease(slider, Qt.LeftButton, pos=point(95))
    assert bounds == [0] and group.total == group.cap
    slider._anim.setCurrentTime(1)
    flash = slider.grab().toImage()
    slider._anim.setCurrentTime(slider._anim.duration())
    still = slider.grab().toImage()
    # 取手柄半径之外的已用轨道，确认预算用尽时闪光仍可见。
    p = point(40, -17)
    x, y = round(p.x() * still.devicePixelRatio()), round(p.y() * still.devicePixelRatio())
    assert flash.pixelColor(x, y) != still.pixelColor(x, y)
    for event in (QEvent.Hide, QEvent.EnabledChange, QEvent.WindowDeactivate, QEvent.UngrabMouse):
        QTest.mousePress(slider, Qt.LeftButton, pos=point(12))
        if event == QEvent.Hide:
            slider.hide()
        elif event == QEvent.EnabledChange:
            slider.setEnabled(False)
        else:
            QApplication.sendEvent(slider, QEvent(event))
        assert not slider.isSliderDown()
        slider.setEnabled(True)
        slider.show()
        QTest.mouseRelease(slider, Qt.LeftButton, pos=point(38))
        assert slider.value() == 12
    slider.setTracking(False)
    QTest.mousePress(slider, Qt.LeftButton, pos=point(24))
    assert slider.sliderPosition() == 24 and slider.value() == 12
    QTest.mouseMove(slider, point(85))
    assert slider.sliderPosition() == 40 and slider.value() == 12
    QApplication.sendEvent(slider, QEvent(QEvent.UngrabMouse))
    QTest.mouseRelease(slider, Qt.LeftButton, pos=point(34))
    assert slider.sliderPosition() == slider.value() == 12
    QTest.mouseClick(slider, Qt.LeftButton, pos=point(31))
    assert slider.sliderPosition() == slider.value() == 31
    assert presses == releases and len(presses) == 9
    group.hide()
    assert slider.get_pulse_level() == 0
    print("[通过] 预算滑块抓取偏移、预算墙、越界反馈、取消与松手提交")


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.resize(660, 390)
    host.show()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        app.processEvents()
        check_drag(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
