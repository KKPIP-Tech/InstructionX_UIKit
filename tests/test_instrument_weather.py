# -*- coding: utf-8 -*-
"""R01 水平零强度、缺测、遮蔽、有效回波、垂直视图与待机。"""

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
    page = _create("R01")
    page.resize(850, 620)
    panel = page.findChild(Playback)
    g = panel.view
    page.show()
    hits = []
    g.cursor_moved.connect(lambda a, d: hits.append((a, d)))
    panel.seek(0)
    assert g.scan_state() == "no_echo" and g.gate_at(-60, 10) == 0
    first = grab(g)
    panel.seek(1)
    assert g.gate_at(0, 45) == -2 and g.gate_at(60, 1) == -1
    assert g.gate_at(-60, 0) == 0
    assert first != grab(g)
    panel.seek(2)
    assert g.gate_at(0, 35) == 3 and g.scan_state() == "echo"
    target = g._axis().project(10, 28)
    img = grab(g)
    assert color(img, target.x(), target.y()) == ink("instrument.echo.3")
    g.set_cursor(15, 31)
    assert not hits
    QTest.mouseClick(g, Qt.LeftButton, pos=target.toPoint())
    assert len(hits) == 1 and abs(hits[0][0]-10) < 1 and abs(hits[0][1]-28) < 1
    QTest.keyClick(g, Qt.Key_Right)
    assert len(hits) == 2 and abs(hits[1][0] - hits[0][0] - 1) < .001
    QTest.keyClick(g, Qt.Key_V)
    assert g.echo_frame()["scan_id"] == "V1" and g._axis().vertical
    assert g.cursor_position() is None and not grab(g).isNull()
    QTest.keyClick(g, Qt.Key_H)
    assert g.echo_frame()["scan_id"] == "W7"
    panel.seek(3)
    assert g.scan_state() == "standby" and g.gate_at(0, 35) is None
    assert "待机" in g._summary() and g.echo_frame()["scan_id"] == "W8"
    g.reset_stream()
    assert g.echo_frame() is None
    g.set_config(projection="vertical")
    assert g.echo_frame() is None
    payload = dict(panel.replay.steps[2].packet)
    for patch in ({"sector": [60, -60]}, {"valid": [[False]]}, {"range": 0},
                  {"intensity": [0, 1]}, {"reason": []}):
        g.set_echo_frame(payload | patch)
        assert g.scan_state() == "invalid" and g.gate_at(0, 5) is None
        assert not grab(g).isNull()
    delete(page)
    print("[通过] R01 整帧掩码、切片、待机、量测信号、异常矩阵和实际颜色")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
