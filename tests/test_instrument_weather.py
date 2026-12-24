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
from InstructionX_UIKit.components import EchoFrame, FrameMeta, Reading, WeatherRadar
from demo.instruments.catalog import _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


def check_atomic():
    now = [0.]
    widget = WeatherRadar(clock=lambda: now[0])

    def scan(n, level, mask, session="A"):
        meta = FrameMeta(source="scan", session=session, sequence=n, ttl_s=2)
        return EchoFrame(scan_id=session+str(n), range=8, sector=(-60, 60), tilt=1, gain="AUTO", mode="WX",
                         intensity=Reading([[level]], sequence=level),
                         valid=Reading([[mask % 2 == 0]], sequence=mask), meta=meta)

    for key in ("vertical", "horizontal"):
        widget.set_slice(key, scan(3, 1, 2))
    initial = widget.echo_frame()
    assert widget.gate_at(0, 3) == 1
    now[0] += 1
    for bad in (scan(4, 2, 1), scan(4, 1, 4), scan(4, 3, 2), scan(5, 4, 5, "B")):
        widget.set_echo_frame(bad)
        assert widget.echo_frame() is initial and widget.gate_at(0, 3) == 1
    now[0] = 2
    widget.refresh_data()
    assert widget.scan_state() == "stale" and widget.gate_at(0, 3) is None
    widget.set_echo_frame(scan(4, 2, 4))
    assert widget.gate_at(0, 3) == 2
    widget.activate_session("scan", "B")
    for key in ("vertical", "horizontal"):
        widget.set_slice(key, scan(1, 3, 6, "B"))
        widget.set_slice(key, scan(98, 4, 8, "A"))
        widget.set_config(projection=key)
        assert widget.echo_frame()["scan_id"] == "B1" and widget.gate_at(0, 3) == 3
    delete(widget)
    print("[通过] 乱序回波不消耗整帧和分路序号，原帧准时失效，横纵切片拒收旧会话")


def check_blocked():
    """同一缺测原因遇到掩码、网格和缺测原因的更新。"""
    from weakref import ref
    widget = WeatherRadar()
    packet = EchoFrame(scan_id="A", mode="WX", sector=(-60, 60), range=40,
                       intensity=[[0, 1], [2, 3]], valid=[[True, True], [False, True]],
                       reason=[["", ""], ["blocked", ""]])
    widget.set_echo_frame(packet)
    old = ref(widget._grid)
    blocked = widget._grid._blocked
    assert widget.gate_at(60, 1) == -2 and not blocked.flags.writeable
    widget.set_echo_frame(dict(packet, valid=[[True, True], [True, True]]))
    assert old() is None and widget._grid._blocked is blocked
    assert widget.gate_at(60, 1) == 2 and not widget._grid.has_blocked
    widget.set_echo_frame(packet)
    assert widget.gate_at(60, 1) == -2
    widget.set_echo_frame(dict(packet, valid=[[False]], intensity=[[3]]))
    assert widget._grid is None and widget.scan_state() == "invalid"
    widget.set_echo_frame(packet)
    widget.set_echo_frame(dict(packet, reason=[["", ""], ["other", ""]]))
    assert widget.gate_at(60, 1) == -1 and not widget._grid.has_blocked
    widget.set_echo_frame(None)
    assert widget._grid is None
    delete(widget)
    print("[通过] 同形缺测原因复用、有效掩码独立更新、变形和旧矩阵释放")


def main():
    check_blocked()
    check_atomic()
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
