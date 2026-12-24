# -*- coding: utf-8 -*-
"""专业船舶、风浪与帆船的方位、失效和只读操作。"""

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


def check_m20():
    page = _create("M20")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    assert view._offset() == (2.4, -1.8)
    events = []
    view.frame_changed.connect(events.append)
    lab.choices.setCurrentIndex(1)
    snapshot = view.data()
    QTest.keyClick(view, Qt.Key_Right)
    x, y = view._offset()
    assert events == ["heading"] and abs(x-1.8) < 1.e-6 and abs(y-2.4) < 1.e-6
    QTest.mousePress(view, Qt.LeftButton, pos=QPoint(65, 70))
    QTest.mouseMove(view, pos=QPoint(91, 78))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(91, 78))
    assert view.data() is snapshot and view._pan.x() == 26
    QTest.keyClick(view, Qt.Key_Home)
    assert view._pan.isNull()
    lab.choices.setCurrentIndex(2)
    assert view._readings()[0][1].startswith("↑")
    lab.choices.setCurrentIndex(3)
    assert view._offset() is None
    lab.choices.setCurrentIndex(4)
    assert events[-1] == "north"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._tab().center().toPoint())
    assert view.display_frame() == "north"
    view.set_config(frame="north")
    view.set_data(dict(target=snapshot["target"], position=snapshot["position"], radius=4))
    assert abs(view._offset()[0]-2.4) < .01
    view.set_data(dict(snapshot, position=Reading(snapshot["position"], ttl_s=0)))
    assert view._offset() is None and not grab(view).isNull()
    delete(page)
    print("[通过] M20 动力定位偏移（DP）")


def check_m21():
    page = _create("M21")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit._instruments.channels import member
    assert member(Reading(8, unit="kN"), "kn_force", 0) == (8, "valid")
    assert member(Reading(8, unit="kn"), "kn_force", 0) == (None, "invalid")
    assert member(Reading(8, unit="kN"), "kt", 0) == (None, "invalid")
    assert member(Reading(8, unit="kn"), "kt", 0) == (8, "valid")
    assert view._excess("L3") and not view._excess("L2")
    events = []
    view.line_selected.connect(events.append)
    a, b = view._ropes()["L2"]
    QTest.mouseClick(view, Qt.LeftButton, pos=((a+b)*.5).toPoint())
    assert events == ["L2"] and "76" in view._summary()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded
    lab.choices.setCurrentIndex(1)
    assert view._number("L2", "load") is None and view._number("L2", "peak") == 76
    assert view.selected_id() == "L2" and not view._excess("L2")
    lab.choices.setCurrentIndex(2)
    assert view._number("L1", "load") == 0 and not grab(view).isNull()
    delete(page)
    print("[通过] M21 系泊缆张力")


def check_m24():
    page = _create("M24")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.unit_selected.connect(events.append)
    assert view._error() == 27 and view._kind() == view._text("az_thrust")
    QTest.keyClick(view, Qt.Key_Left)
    assert events == ["AZ1"] and view.data()["unit_id"] == "AZ1"
    assert view._error() == -18 and view._kind() == view._text("az_jet")
    QTest.mouseClick(view, Qt.LeftButton, pos=view._selector().center().toPoint())
    assert events == ["AZ1", "AZ2"] and view.data()["actual"] == 348
    lab.choices.setCurrentIndex(2)
    assert view._error() == 2
    snapshot = view.data()
    QTest.mousePress(view, Qt.LeftButton, pos=QPoint(190, 160))
    QTest.mouseMove(view, pos=QPoint(190, 238))
    QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(190, 238))
    assert snapshot is view.data()
    view.set_config(show_order=False)
    assert view._error() is None
    view.set_data(dict(snapshot, actual=Reading(7, reference="T")))
    assert view._angle("actual") is None and not grab(view).isNull()
    delete(page)
    print("[通过] M24 全回转推进器")


def check_m30():
    page = _create("M30")
    # 此处要验证手动输入时的流向动画，保留原始样本并由场景接管。
    page.instrument_lab.live.release()
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.node_selected.connect(events.append)
    snapshot = view.frame()
    assert view.selected_id() == "P1" and view._pulse.isActive()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()["V1"].center().toPoint())
    assert events == ["V1"] and view.frame() is snapshot
    QTest.keyClick(view, Qt.Key_Right)
    QTest.keyClick(view, Qt.Key_PageDown)
    assert view._page == 1 and view.selected_id() == "P1"
    QTest.keyClick(view, Qt.Key_Down)
    assert events == ["V1", "P1", "V2"] and view._page == 0
    lab.choices.setCurrentIndex(1)
    assert view._cell("V2", "state", "str") == "OPEN" and not view._pulse.isActive()
    assert "→" not in view._summary()
    lab.choices.setCurrentIndex(2)
    assert all(q == -52 for _, _, q, _ in view._pipes) and view._pulse.isActive()
    assert "←" in view._summary()
    real_clock = view._clock
    view._clock = lambda: 1.
    active = grab(view)
    view._clock = lambda: 1.5
    assert active != grab(view)
    view.set_reduced_motion(True)
    still = grab(view)
    view._clock = lambda: 2.
    assert not view._pulse.isActive() and grab(view) == still
    view._clock = real_clock
    view.set_reduced_motion(False)
    view.on_ui_deactivated()
    assert not view._pulse.isActive()
    view.on_ui_activated()
    assert view._pulse.isActive()
    view.hide()
    assert not view._pulse.isActive()
    view.show()
    assert view._pulse.isActive()
    lab.choices.setCurrentIndex(3)
    assert not view._pulse.isActive() and all(q is None for _, _, q, _ in view._pipes)
    view.set_frame(dict(snapshot, pipes=[dict(start="P1", end="V2", flow=Reading(50, ttl_s=0)),
                                       dict(start="V2", end="?", flow=80)]))
    assert len(view._pipes) == 1 and view._pipes[0][2] is None and not view._pulse.isActive()
    delete(page)
    print("[通过] M30 压载泵阀与管路状态")


def check_m35():
    page = _create("M35")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.observation_inspected.connect(events.append)
    assert view._bearing() == 120 and view._direction() == "from"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._parts()[0].center().toPoint())
    assert view._details and events == ["from"]
    QTest.keyClick(view, Qt.Key_Escape)
    view.set_config(time_zone="UTC-07:00")
    assert view._format("observed_at").startswith("07:32:00")
    lab.choices.setCurrentIndex(1)
    QTest.keyClick(view, Qt.Key_Return)
    assert events == ["from", "to"] and view._bearing() == 300
    QTest.keyClick(view, Qt.Key_Escape)
    lab.choices.setCurrentIndex(2)
    assert view._bearing() is None and view._value("height") == 2.4 and view._value("period") == 8.2
    view.set_data(dict(view.data(), angle=Reading(90, reference="M")))
    assert view._bearing() is None
    view.set_config(show_crests=False)
    view.set_data(dict(view.data(), angle=-2, direction="to"))
    assert view._bearing() == 358
    with TestCase().assertRaises(ValueError):
        view.set_config(time_zone="UTC+24:00")
    delete(page)
    print("[通过] M35 波高、波向与周期")


def check_m37():
    from InstructionX_UIKit.components import SailingLaylines
    page = _create("R14")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(SailingLaylines)
    view = layer.parent()
    page.ensureWidgetVisible(view)
    QApplication.processEvents()
    events = []
    layer.tack_selected.connect(events.append)
    payload = dict(layer.data())
    snapshot = view.view_state()
    target, paths = layer._geometry()
    assert set(paths) == {"port", "starboard"} and target == view.project(payload["target"])
    assert all(37.04 <= lat <= 38.55 and -123.20 <= lon <= -121.55
               for path in layer._paths().values() for lat, lon in path)
    QTest.mouseClick(view, Qt.LeftButton, pos=paths["starboard"][-2].toPoint())
    assert events == ["starboard"] and view._inspected is None
    QTest.keyClick(view, Qt.Key_Left)
    assert layer._selected == "port" and "14:38 UTC" in layer._summary()
    layer.set_config(time_zone="UTC-07:00")
    assert "07:38" in layer._summary()
    QTest.keyClick(view, Qt.Key_Escape)
    assert not layer._selected
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["starboard", "port", "starboard"] and view.view_state() is snapshot
    layer.set_data(payload | {"starboard": [payload["starboard"][0], Reading(payload["starboard"][1], ttl_s=0)]})
    assert set(layer._geometry()[1]) == {"port"} and not layer._selected
    layer.set_data(payload | {"model_at": Reading(payload["model_at"], ttl_s=0)})
    assert layer._geometry() == (target, {}) and not grab(view).isNull()
    layer.set_data(payload | {"target": Reading(payload["target"], reference="LOCAL")})
    assert layer._geometry() == (None, {})
    layer.set_data(payload)
    view.set_provider(None)
    assert layer._geometry() == (None, {})
    delete(page)
    print("[通过] M37 左右舷换舷线（Laylines）")


def check_m38():
    page = _create("M38")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.angle_selected.connect(events.append)
    snapshot = view.data()
    assert view._speed("target") == 8 and view._points[-60] == 7.4
    pos = view._point(*view._layout_chart()[2], -60, 7.4)
    QTest.mouseClick(view, Qt.LeftButton, pos=pos.toPoint())
    assert events == [-60] and view._angle() == 60 and view.data() is snapshot
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-1] == -45 and view._speed("actual") == 6.8
    lab.choices.setCurrentIndex(1)
    assert view._speed("target") is None and view._selected is None
    assert all(a >= 0 for a in view._points)
    assert view._speed("actual") == 6.8 and not grab(view).isNull()
    lab.choices.setCurrentIndex(2)
    assert view._speed("target") == 7.4
    lab.choices.setCurrentIndex(3)
    assert view._speed("actual") == 12
    view.set_data(dict(snapshot, curve=[dict(angle=45, speed=6),
                                       dict(angle=60, speed=Reading(8, ttl_s=0)),
                                       dict(angle=90, speed=9)]))
    assert not view._segments and view._speed("target") is None
    view.set_data(dict(snapshot, twa=181))
    assert view._angle() is None and view._speed("actual") == 6.8
    with TestCase().assertRaises(ValueError):
        view.set_config(rings=4.2)
    delete(page)
    print("[通过] M38 船速极图与目标船速")


def check_m39():
    page = _create("M39")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.end_selected.connect(events.append)
    snapshot = view.data()
    assert view._values()[0][1] == "01:52" and view._values()[1][1] == "01:44"
    assert view._late() == -8 and view._values()[2][0] == view._text("race_early")
    pt = view._positions()["port_end"].toPoint()
    QTest.mousePress(view, Qt.LeftButton, pos=pt)
    QTest.mouseMove(view, pos=pt+QPoint(34, 12))
    QTest.mouseRelease(view, Qt.LeftButton, pos=pt+QPoint(34, 12))
    assert events == ["port"] and view.data() is snapshot
    QTest.keyClick(view, Qt.Key_Right)
    assert events[-1] == "starboard" and "122.387" in view._selection_text()
    QTest.keyClick(view, Qt.Key_Return)
    assert "122.396" in view._selection_text()
    view.set_config(positive="early")
    assert view._late() == 8 and view._values()[2][0] == view._text("race_late")
    view.set_config(positive="late")
    lab.choices.setCurrentIndex(1)
    assert view._remaining() == -2 and view._values()[0][1] == "−00:02"
    lab.choices.setCurrentIndex(2)
    assert "crossing" not in view._positions() and view._late() is None and view._remaining() == 112
    lab.choices.setCurrentIndex(3)
    assert view._values()[2][0] == view._text("race_exact")
    lab.choices.setCurrentIndex(4)
    assert "crossing" not in view._positions() and view._late() == -8
    view.set_data(dict(snapshot, bow=Reading(snapshot["bow"], reference="LOCAL")))
    assert view._late() is None and "crossing" not in view._positions()
    delete(page)
    print("[通过] M39 起航线与到线时间差")


def check_m40():
    page = _create("M40")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from datetime import timedelta
    events = []
    view.sample_selected.connect(events.append)
    assert view.selected_index() == 90 and tuple(view._changes()) == (30, 60)
    rows = view.data()["samples"]
    QTest.mousePress(view, Qt.LeftButton, pos=view._plot().center().toPoint())
    QTest.mouseMove(view, pos=view._plot().topLeft().toPoint())
    QTest.mouseRelease(view, Qt.LeftButton, pos=view._plot().topLeft().toPoint())
    assert 45 in events and events[-1] == 0
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_index() == 1
    extra = dict(rows[-1], at=rows[-1]["at"]+timedelta(minutes=1))
    view.set_data(dict(samples=[*rows, extra], ref="T"))
    assert view.selected_index() == 1 and view._pinned == rows[1]["at"] and len(view._all) == 92
    view.set_data(dict(samples=[*rows[1:], extra], ref="T"))
    assert view.selected_index() == 0
    QTest.keyClick(view, Qt.Key_End)
    assert view.selected_index() == 90 and not view._pinned and view._all[90][3] == extra["at"]
    lab.choices.setCurrentIndex(1)
    assert view._points[2][1]-view._points[1][1] == 2
    assert view._difference() == 3 and not tuple(view._changes())
    lab.choices.setCurrentIndex(2)
    assert view._points[45][1] is None and tuple(view._changes()) == (30, 60)
    view.set_config(window_min=1, show_tacks=False)
    assert len(view._points) == 7
    view.set_data(dict(samples=[dict(rows[-1], wind=Reading(11, reference="T"))], ref="M"))
    assert view._difference() is None and not grab(view).isNull()
    delete(page)
    print("[通过] M40 风向摆动与换舷记录")


def check_m44():
    page = _create("M44")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.call_selected.connect(events.append)
    snapshot = view.data()
    assert view.selected_index() == 1 and "001234567" in view._summary()
    QTest.keyClick(view, Qt.Key_Down)
    assert events == [0] and view._text("dsc_absent") in view._summary()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded and view.data() is snapshot
    row = view._ordered()[0]
    QTest.mouseClick(view, Qt.LeftButton, pos=view._boxes()[row].center().toPoint())
    assert events == [0, 1] and "37.80800" in view._summary()
    view.set_config(sort="oldest", time_zone="UTC-07:00")
    assert view._ordered()[2] == row and "07:31:00" in view._summary()
    view.set_data(dict(calls=[snapshot["calls"][1], snapshot["calls"][2]]))
    assert view.selected_index() == 0 and view._selected == row and events == [0, 1]
    QTest.keyClick(view, Qt.Key_Escape)
    assert not view._expanded
    lab.choices.setCurrentIndex(2)
    assert len(view._index) == 3 and all(k[0] == "001234567" for k in view._index)
    lab.choices.setCurrentIndex(3)
    assert view.selected_index() is None and not grab(view).isNull()
    delete(page)
    print("[通过] M44 数字选择性呼叫记录（DSC）")


def main():
    check_m44()
    check_m40()
    check_m39()
    check_m38()
    check_m37()
    check_m35()
    check_m30()
    check_m24()
    check_m21()
    check_m20()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
