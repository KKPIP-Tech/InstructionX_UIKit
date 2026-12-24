# -*- coding: utf-8 -*-
"""A02 的平飞、抬头、右倾、独立失效和只读交互。"""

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
    from InstructionX_UIKit.components import Attitude
    g = Attitude()
    g.resize(580, 340)
    g.show()
    assert g.data() is None
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        g.set_data({"pitch": 0, "roll": 0})
        flat = grab(g)
        assert color(flat, 48, 151) == ink("instrument.sky")
        assert color(flat, 48, 180) == ink("instrument.ground")
        assert color(flat, 198, 170) == ink("instrument.airframe")
        g.set_data({"pitch": 10, "roll": 0})
        up = grab(g)
        assert color(up, 48, 210) == ink("instrument.sky")
        assert color(up, 48, 268) == ink("instrument.ground")
        g.set_data({"pitch": 0, "roll": 20})
        right = grab(g)
        assert color(right, 48, 189) == ink("instrument.sky")
        assert color(right, 346, 151) == ink("instrument.ground")
        assert color(right, 198, 170) == ink("instrument.airframe")
        active = g.data()
        QTest.mousePress(g, Qt.LeftButton, pos=QPoint(160, 175))
        QTest.mouseMove(g, QPoint(250, 128))
        QTest.mouseRelease(g, Qt.LeftButton, pos=QPoint(250, 128))
        assert g.data() is active
        g.set_data({"pitch": 0, "roll": 0})
        assert grab(g) == flat
        for bad in (float("nan"), float("inf"), Reading(20, quality="invalid")):
            g.set_data({"pitch": 5, "roll": bad})
            lost = grab(g)
            assert color(lost, 48, 48) == ink("bg.muted")
            assert g.quality("pitch") == "valid" and g.quality("roll") == "invalid"
            assert "5°" in accessibility_state(g)["description"]
        g.set_data({"pitch": 5, "roll": 15})
        assert color(grab(g), 48, 48) == ink("instrument.sky")
    g.resize(g.minimumSizeHint())
    assert not grab(g).isNull()
    set_language("en", root=g)
    assert "Nose up" in g.accessibleDescription() and "Right bank" in g.accessibleDescription()
    with TestCase().assertRaises(ValueError):
        g.set_config(ladder_step=0)
    delete(g)
    page = _create("A02")
    page.resize(780, 600)
    page.show()
    panel = page.findChild(Playback)
    panel.seek(4)
    assert panel.view.quality("roll") == "invalid"
    panel.forward.click()
    assert panel.view.quality("roll") == "valid"
    panel.play.click()
    assert panel._timer.isActive()
    page.hide()
    assert not panel._timer.isActive()
    page.show()
    assert panel._timer.isActive()
    panel.track.setValue(2)
    assert not panel._timer.isActive() and panel.view.data()["roll"] == 20
    # 宿主直接释放可见页，子控件在 hideEvent 中不能再访问已失效的容器。
    panel.play.click()
    QApplication.processEvents()
    delete(page)
    QApplication.processEvents()
    print("[通过] A02 最终像素、固定机身、方向、无效撤下、只读与回放")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
