# -*- coding: utf-8 -*-
"""R03 双源相邻目标、独立过期和宿主场景切换。"""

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
    from InstructionX_UIKit.components import MarineRadar, TargetBatch, FrameMeta, VesselTargetLayer
    from demo.instruments.overlay_examples import vessel_target_layer
    from demo.manual.search import find_symbols, normalized
    for key in ("R03", "VesselTargetLayer", "AIS 与雷达跟踪目标"):
        assert find_symbols(normalized(key))["marine_radar"].location == "instrument/VesselTargetLayer"
    now = 0
    host = MarineRadar(clock=lambda: now)
    layer = host.add_layer(VesselTargetLayer())
    events = []
    layer.target_selected.connect(lambda *args: events.append(args))
    host.resize(640, 410)
    host.set_view_state({"own": (37.806, -122.377), "heading": 84, "range_nm": 6})
    row = {"id": "17", "pos": (37.816, -122.357), "age": 0, "state": "live"}
    for source, ttl in (("AIS", 5), ("TT", 2)):
        layer.set_targets(TargetBatch(source=source, tracks=[row], meta=FrameMeta(ttl_s=ttl)))
    host.show()
    assert not grab(host).isNull()
    assert len(layer._rows) == 2 and layer.target_position("TT", "17") == layer.target_position("AIS", "17")
    assert "关联" not in layer._report(("AIS", "17"))
    pt = layer.target_position("AIS", "17")
    recovered = host.position_at(pt)
    assert all(abs(a-b)<1e-7 for a,b in zip(recovered, row["pos"]))
    QTest.keyClick(host, Qt.Key_Down)
    QTest.keyClick(host, Qt.Key_Down)
    assert events == [("AIS", "17"), ("TT", "17")]
    QTest.keyClick(host, Qt.Key_Return)
    assert layer._expanded and not host._details
    now = 2.0
    host.refresh_data()
    assert layer.quality("TT") == "stale" and layer.quality("AIS") == "valid"
    assert not layer.selected_target() and layer.target_position("TT", "17") is None
    assert layer.target_position("AIS", "17") is not None
    layer.set_targets({"source": "TT", "tracks": [dict(row, link="AIS/17", state="sleeping")]})
    assert "关联" in layer._report(("TT", "17")) and "休眠" in layer._report(("TT", "17"))
    layer.set_targets({"source": "AIS", "tracks": []})
    assert list(layer._rows) == [("TT", "17")]
    layer.set_visible(False)
    assert layer.target_position("TT", "17") is None
    delete(host)
    demo = vessel_target_layer()
    demo.show()
    grab(demo)
    target = demo.layers()[0]
    point = target.target_position("AIS","V17")
    QTest.mouseClick(demo, Qt.LeftButton, pos=point.toPoint())
    assert target.selected_target() == ("AIS", "V17")
    QTest.keyClick(demo, Qt.Key_Escape)
    assert target.selected_target() is None
    delete(demo)
    print("[通过] R03 独立目标、输入、按来源到期、配准和导航")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
