# -*- coding: utf-8 -*-
"""在基础控件页逐帧核对表盘的指针、弧线、数值与原生滑块信号。"""

import math
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDial, QLCDNumber, QProgressBar, QSlider

from demo.main_window import MainWindow
from demo.pages.basic_widgets import _FlatDial
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def point(dial, degrees):
    """用钟面坐标独立计算输入点。十二点为 0°，顺时针为正。"""
    angle = math.radians(degrees)
    radius = min(dial.width(), dial.height()) / 2 - 13
    return QPoint(round(dial.width() / 2 + radius * math.sin(angle)),
                  round(dial.height() / 2 - radius * math.cos(angle)))


def check_frame(dial, degrees):
    image = dial.grab().toImage()

    def color(at):
        return image.pixelColor(point(dial, at) * image.devicePixelRatio()).rgb()

    primary = QColor(T("color.primary")).rgb()
    track = QColor(T("color.border.strong")).rgb()
    assert color(degrees) == primary, ("手柄脱离输入点", degrees, dial.sliderPosition())
    # 从大于手柄直径的距离开始检查，防止仅有蓝色弧线的端帽冒充手柄。
    if degrees >= -110:
        assert color(degrees - 20) == primary, ("进度弧缺失", degrees)
    if degrees <= 110:
        assert color(degrees + 20) == track, ("超前填充", degrees)
    assert color(180) != primary, ("手柄镜像到了缺口", degrees)
    # 还须验证手柄本身。手柄受到凹面色描边分隔，弧线的中段没有这条分隔线。
    sign = -1 if degrees > 0 else 1
    separator = [color(degrees + sign * 0.25 * i) for i in range(10, 61)]
    muted = QColor(T("color.bg.muted"))
    assert any(max(abs(a - b) for a, b in zip(QColor(rgb).getRgb(), muted.getRgb())) < 35
               for rgb in separator), ("未在进度末端找到手柄外圈", degrees)


def drag(dial, reverse):
    path = list(range(-135, 136, 5))
    for angles in (path, path[::-1]):
        QTest.mousePress(dial, Qt.LeftButton, pos=point(dial, angles[0]))
        assert dial.isSliderDown()
        for degrees in angles:
            QTest.mouseMove(dial, point(dial, degrees))
            expected = (degrees + 135) / 2.7
            if reverse:
                expected = 100 - expected
            assert abs(dial.value() - expected) <= 1.1, (degrees, dial.value(), expected)
            check_frame(dial, degrees)
        QTest.mouseRelease(dial, Qt.LeftButton, pos=point(dial, angles[-1]))
        assert not dial.isSliderDown()


def check_gestures(dial):
    for side, bound in ((1, 100), (-1, 0)):
        QTest.mousePress(dial, Qt.LeftButton, pos=point(dial, side * 150))
        assert dial.value() == bound
        for degrees in (170, 180, 190, 200):
            QTest.mouseMove(dial, point(dial, side * degrees))
            assert dial.value() == bound
        QTest.mouseRelease(dial, Qt.LeftButton, pos=point(dial, side * 150))
    dial.setValue(28)
    QTest.mouseClick(dial, Qt.LeftButton, pos=dial.rect().center())
    QTest.mouseClick(dial, Qt.RightButton, pos=point(dial, 0))
    assert dial.value() == 28
    dial.setTracking(False)
    events = []
    dial.sliderPressed.connect(lambda: events.append("按下"))
    dial.sliderReleased.connect(lambda: events.append("松手"))
    dial.sliderMoved.connect(lambda value: events.append(("移动", value)))
    dial.valueChanged.connect(lambda value: events.append(("提交", value)))
    QTest.mousePress(dial, Qt.LeftButton, pos=point(dial, -135))
    QTest.mouseMove(dial, point(dial, 0))
    assert dial.value() == 28 and dial.sliderPosition() == 50
    assert events == ["按下", ("移动", 0), ("移动", 50)], events
    check_frame(dial, 0)
    # 刻意不在最后一个移动点释放，覆盖操作系统合并移动消息的情况。
    QTest.mouseRelease(dial, Qt.LeftButton, pos=point(dial, 135))
    assert dial.value() == 100 and events.count("松手") == 1
    assert [e for e in events if e[0] == "提交"] == [("提交", 100)]
    for interruption in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.Hide,
                         QEvent.EnabledChange):
        dial.setValue(28)
        QTest.mousePress(dial, Qt.LeftButton, pos=point(dial, 0))
        if interruption == QEvent.Hide:
            dial.hide()
        elif interruption == QEvent.EnabledChange:
            dial.setEnabled(False)
        else:
            QApplication.sendEvent(dial, QEvent(interruption))
        assert not dial.isSliderDown() and dial.value() == dial.sliderPosition() == 28
        dial.show()
        dial.setEnabled(True)
        QTest.mouseRelease(dial, Qt.LeftButton, pos=point(dial, 135))
        assert dial.value() == 28
    dial.setTracking(True)
    dial.setRange(-13, 20)
    dial.setSingleStep(5)
    for degrees, expected in ((-135, -13), (0, 2), (135, 20)):
        QTest.mouseClick(dial, Qt.LeftButton, pos=point(dial, degrees))
        assert dial.value() == expected
    QTest.keyClick(dial, Qt.Key_Home)
    assert dial.value() == -13
    QTest.keyClick(dial, Qt.Key_Up)
    assert dial.value() == -8
    QTest.keyClick(dial, Qt.Key_End)
    assert dial.value() == 20


def check_values(page, dial):
    slider = page.findChild(QSlider)
    bar = page.findChild(QProgressBar)
    lcd = page.findChild(QLCDNumber)
    assert slider.value() == dial.value() == bar.value() == lcd.intValue() == 40
    for source in (slider, dial):
        for value in range(101):
            source.setValue(value)
            assert slider.value() == dial.value() == bar.value() == lcd.intValue() == value
    QTest.mousePress(dial, Qt.LeftButton, pos=point(dial, -135))
    for degrees in range(-135, 136, 5):
        QTest.mouseMove(dial, point(dial, degrees))
        assert slider.value() == dial.value() == bar.value() == lcd.intValue()
    QTest.mouseRelease(dial, Qt.LeftButton, pos=point(dial, 135))
    QTest.keyClick(slider, Qt.Key_Home)
    assert slider.value() == dial.value() == bar.value() == lcd.intValue() == 0
    print("[通过] 两个方向逐值设置、拖动中与键盘操作后四个控件同步")


def main():
    app = QApplication.instance() or QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.show()
    window.navigate("basic_widgets")
    page = window._page_cache["basic_widgets"]
    dial = page.findChild(QDial)
    assert isinstance(dial, _FlatDial)
    app.processEvents()
    page.ensureWidgetVisible(dial)
    check_values(page, dial)
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        theme.apply(app)
        for width, height in ((100, 100), (151, 112), (123, 173)):
            dial.setFixedSize(width, height)
            app.processEvents()
            page.ensureWidgetVisible(dial)
            for reverse in (False, True):
                dial.setInvertedAppearance(reverse)
                drag(dial, reverse)
    print(f"[通过] {app.platformName()}，缩放 {dial.devicePixelRatioF():g}，"
          "亮暗主题、三种几何、正反外观与往返拖动共 1320 帧")
    dial.setFixedSize(100, 100)
    dial.setInvertedAppearance(False)
    app.processEvents()
    check_gestures(dial)
    print("[通过] 缺口、圆心、松手提交、中断恢复、非整步端点和键盘")
    window.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
