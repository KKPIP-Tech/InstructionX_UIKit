# -*- coding: utf-8 -*-
"""空中交通来源选择、失去方位、过滤和分批替换。"""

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
from tests.instrument_page import paused_page as _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


def check_r06():
    page = _create("R06")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import AirTrafficDisplay, TargetBatch, FrameMeta
    events = []
    view.traffic_selected.connect(lambda *args: events.append(args))
    pt = view.target_position("TCAS", "301")
    assert pt and view.target_position("TCAS", "402") is None
    QTest.mouseClick(view, Qt.LeftButton, pos=pt.toPoint())
    assert view.selected_target() == ("TCAS", "301")
    data = view.targets()["TCAS"]
    traffic = list(data["traffic"])
    traffic[0] = dict(traffic[0], bearing=None, trend="down")
    view.set_targets({"source": "TCAS", "traffic": traffic})
    assert view.selected_target() == ("TCAS", "301")
    assert view.target_position("TCAS", "301") is None and "+12↓" in view._summary()
    assert "无方位" in view._summary()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded and "TCAS" in view._summary()
    view.set_config(alt_filter="below")
    assert view.target_position("TCAS", "208") is not None
    assert events == [("TCAS", "301")]
    view.set_targets({"source": "ADS-B", "traffic": [traffic[2]]})
    view.set_targets({"source": "TCAS", "traffic": []})
    assert view.target_position("ADS-B", "114") is not None
    QTest.keyClick(view, Qt.Key_Down)
    assert view.selected_target() == ("ADS-B", "114")
    view.set_targets(None)
    assert view.selected_target() is None and not view.targets()
    now = 0
    g = AirTrafficDisplay(clock=lambda: now)
    g.set_targets(TargetBatch(source="A", traffic=traffic, meta=FrameMeta(ttl_s=1, sequence=4)))
    g.set_targets(TargetBatch(source="B", traffic=traffic, meta=FrameMeta(ttl_s=4)))
    now = 2
    g.refresh_data()
    assert ("A", "208") not in g._rows and ("B", "208") in g._rows
    g.set_targets(TargetBatch(source="A", traffic=[], meta=FrameMeta(sequence=2)))
    assert g.targets()["A"].meta.sequence == 4
    g.resize(320, 240)
    g.show()
    QTest.keyClick(g, Qt.Key_Space)
    assert g._list_only and not grab(g).isNull()
    delete(g)
    delete(page)
    print("[通过] R06 空中交通态势")


def main():
    check_r06()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
