# -*- coding: utf-8 -*-
"""飞行指引在两种真实宿主上的指令变化与输入隔离。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, accessibility_state, set_language
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import Reading
from demo.instruments.catalog import _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


def main():
    from InstructionX_UIKit.components import Attitude, PrimaryFlightDisplay, FlightDirector, MarineRadar
    for cls in (Attitude, PrimaryFlightDisplay):
        view = cls()
        view.resize(720, 460)
        view.show()
        angles = {"pitch": 5, "roll": 15}
        if cls is Attitude:
            view.set_data(angles)
            attitude = view
        else:
            view.set_frame({"attitude": angles})
            attitude = view.instrument("attitude")
        before = attitude.data()
        layer = view.add_layer(FlightDirector())
        payload = dict(angles, pitch_cmd=14, roll_cmd=10, active=True, mode="FD1")
        layer.set_data(payload)
        assert layer.command_offsets() == (-10, -36)
        a = grab(view)
        layer.set_data(payload | {"roll_cmd": 25, "pitch_cmd": 0})
        assert layer.command_offsets() == (20, 20) and grab(view) != a
        layer.set_data(payload | {"active": False})
        assert layer.command_offsets() is None and grab(view) != a
        assert attitude.data() is before
        layer.set_data(payload | {"pitch_cmd": Reading(quality="invalid")})
        assert layer.command_offsets() is None
        layer.set_config(style="vbar")
        layer.set_data(payload)
        assert layer.command_offsets() and grab(view) != a
        QTest.keyClick(view, Qt.Key_Return)
        assert view._details if cls is Attitude else view._inspecting
        QTest.keyClick(view, Qt.Key_Escape)
        assert attitude.data() is before
        attitude.set_data({})
        assert layer.command_offsets() is None
        view.remove_layer(layer)
        assert layer.command_offsets() is None
        delete(view)
    from InstructionX_UIKit.components import DoubleSpinBox, CheckBox
    page = _create("A02")
    layer = page.findChild(FlightDirector)
    assert layer.command_offsets() == (-10, -36)
    editor = next(w for w in page.findChildren(DoubleSpinBox) if w.accessibleName() == "俯仰指令")
    editor.setValue(12)
    assert layer.command_offsets() == (-10, -28)
    toggle = next(w for w in page.findChildren(CheckBox) if w.text() == "启用指引")
    toggle.click()
    assert layer.command_offsets() is None
    delete(page)
    other = MarineRadar()
    with TestCase().assertRaises(TypeError):
        other.add_layer(FlightDirector())
    delete(other)
    print("[通过] A08 双宿主指令杆、关闭、无效、键盘穿透与实测隔离")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
