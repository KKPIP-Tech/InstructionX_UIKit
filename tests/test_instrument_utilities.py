# -*- coding: utf-8 -*-
"""计时、能源、事件与读数标注的业务隔离。"""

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


def check_c05():
    page = _create("C05")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.timer_requested.connect(events.append)
    assert view._zone_label().endswith("(-1)") and view._format("elapsed") == "01:32:08"
    assert lab.host.timer.isActive()
    lab.host.anchor -= 3
    lab.host._tick()
    assert view._value("elapsed") == 5531 and view._value("remaining") == 629
    QTest.keyClick(view, Qt.Key_Space)
    assert events == ["pause"] and not lab.host.timer.isActive()
    paused = view.data()
    lab.host.anchor -= 60
    lab.host._tick()
    assert paused is view.data()
    QTest.keyClick(view, Qt.Key_Space)
    assert events[-1] == "resume" and lab.host.timer.isActive()
    lab.host._tick()
    assert view._value("elapsed") == 5531
    QTest.mouseClick(view, Qt.LeftButton, pos=view._rows()["remaining"].center().toPoint())
    assert view._focus_timer == "remaining"
    view.hide()
    assert not lab.host.timer.isActive()
    view.show()
    QApplication.processEvents()
    assert lab.host.timer.isActive()
    lab.choices.setCurrentIndex(2)
    assert view._zone_label().endswith("(+1)")
    lab.choices.setCurrentIndex(3)
    view.set_config(show_seconds=False, use_24h=False)
    assert view._format("utc").count(":") == 1
    lab.host.anchor -= 2
    lab.host._tick()
    assert view._value("elapsed") == 5528
    alone = type(view)()
    alone.set_data(dict(view.data()) | {"zone":"invalid//zone","elapsed":90000})
    before = alone.data()
    alone.timer_requested.connect(events.append)
    QTest.keyClick(alone, Qt.Key_Space)
    assert alone.data() is before and events[-1] == "resume"
    assert alone._stamp(True) is None and alone._format("elapsed").startswith("25:")
    delete(alone)
    delete(page)
    print("[通过] C05 世界时与航程计时")


def check_c06():
    page = _create("C06")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.pack_selected.connect(events.append)
    assert view._charge() == 76 and view._flow() == view._text("cell_discharge")
    assert "24.0 min" in view._remaining() and "BMS 1" in view._summary()
    QTest.mouseClick(view, Qt.LeftButton, pos=view._estimate_box().center().toPoint())
    assert "14:26:08 UTC" in view._remaining()
    QTest.keyClick(view, Qt.Key_Right)
    assert events == ["B2"] and "BMS 2" in view._summary() and not view._expanded
    assert "14:26" not in view._summary() and view._flow() == view._text("cell_charging")
    view.set_config(current_positive="charge")
    assert view._flow() == view._text("cell_discharge")
    lab.choices.setCurrentIndex(1)
    assert view._remaining() == view._text("stale") and view._charge() == 76
    row = dict(lab.initial["packs"][0])
    view.set_data({"packs":[dict(row, charge=111, estimated=Reading(row["estimated"], quality="stale"))]})
    assert view._charge() is None and view._remaining() == view._text("stale")
    view.set_config(show_estimate=False)
    assert "min" not in view._summary() and not grab(view).isNull()
    delete(page)
    print("[通过] C06 电池与能量")


def check_c07():
    page = _create("C07")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    events = []
    view.seek_requested.connect(events.append)
    before = view.data()
    assert view._ordered() == ("E24", "E25", "E26", "E27")
    lab.search_event.setText("gyro")
    QTest.keyClick(lab.search_event, Qt.Key_Return)
    assert view.selected_id() == "E25" and view._delay("E25") == "+4.700 s"
    assert view.find_events("传输延迟") == ("E25",)
    QTest.keyClick(view, Qt.Key_PageDown)
    assert view._history_index == 1
    QTest.keyClick(view, Qt.Key_Return)
    assert events == ["E25"] and "14:26:02.800" in lab.result.text()
    view.set_config(order_by="received_at")
    assert view._ordered() == ("E24", "E26", "E25", "E27") and view.selected_id() == "E25"
    assert view.data() is before and "操作员已阅" in view._summary()
    QTest.keyClick(view, Qt.Key_Right)
    assert view.selected_id() == "E27"
    QTest.mouseClick(view, Qt.LeftButton, pos=view._button().center().toPoint())
    assert events[-1] == "E27"
    lab.choices.setCurrentIndex(1)
    QTest.keyClick(view, Qt.Key_Return)
    assert events == ["E25","E27"] and not grab(view).isNull()
    delete(page)
    print("[通过] C07 仪表事件时间线")


def check_c08():
    from InstructionX_UIKit.components import ReferenceBadge
    page = _create("A03")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(ReferenceBadge)
    view = layer.parent()
    from InstructionX_UIKit.components import Depth
    page.ensureWidgetVisible(view)
    QApplication.processEvents()
    assert layer._status() == "valid" and "ADC 1" in view.accessibleDescription()
    original = dict(layer.data())
    reading = view.data()
    initial = view.config()["pressure_unit"]
    QTest.mouseClick(view, Qt.LeftButton, pos=view._layout()[1][-1].center().toPoint())
    assert view.config()["pressure_unit"] != initial and view.data() is reading
    assert layer._status() == "valid"
    layer.set_data(original | {"unit": "m"})
    assert layer._status() == "badge_unit" and "4500" in view._format("altitude")
    layer.set_data(original | {"reference": "QFE"})
    assert layer._status() == "ref_mismatch"
    layer.set_data(original | {"reference": Reading("QNH", ttl_s=0)})
    assert layer._status() == "stale"
    layer.set_visible(False)
    assert view._value_band() == 0
    view.remove_layer(layer)
    depth = Depth()
    depth.resize(224, 160)
    depth.set_data(dict(depth=Reading(3.048, unit="m", reference="keel", source="T1"),
                        transducer_id="T1", reference="keel"))
    depth.add_layer(layer)
    layer.set_visible(True)
    layer.set_config(compact=True, anchor="below")
    row = dict(reference="keel", unit="m", source="T1", label="龙骨下")
    layer.set_data(row)
    assert layer._status() == "valid"
    depth.show()
    depth.setFocus()
    assert not grab(depth).isNull()
    QTest.keyClick(depth, Qt.Key_Space)
    assert depth._format("depth").startswith("10.0") and layer._status() == "badge_unit"
    layer.set_data(row | {"unit": "ft", "source": "T2"})
    assert layer._status() == "badge_source"
    layer.set_data(row | {"unit": "ft"})
    assert layer._status() == "valid"
    QTest.mouseClick(depth, Qt.LeftButton, pos=QPoint(120, 142))
    assert depth.config()["unit"] == "m" and layer._status() == "badge_unit"
    delete(depth)
    delete(page)
    print("[通过] C08 单位与基准标记")


def check_c10():
    from InstructionX_UIKit.components import ChannelComparison
    page = _create("A10")
    page.resize(845, 740)
    page.show()
    QApplication.processEvents()
    layer = page.findChild(ChannelComparison)
    view = layer.parent()
    from InstructionX_UIKit.components import PropulsionMonitor
    page.ensureWidgetVisible(view)
    QApplication.processEvents()
    events = []
    layer.channel_selected.connect(events.append)
    original = view.frame()
    initial = dict(layer.data())
    assert layer.selected_id() == "B" and "72" in view.accessibleDescription()
    assert layer._reading("C")[0] is None and layer._reading("D")[0] == 0
    QTest.keyClick(view, Qt.Key_Down)
    QTest.mouseClick(view, Qt.LeftButton, pos=layer._boxes()["D"].center().toPoint())
    assert events == ["C", "D"]
    layer.set_data(initial | {"channels": list(reversed(initial["channels"]))})
    assert layer.selected_id() == "D" and view.frame() is original
    layer.set_config(scale_min=-100, scale_max=50, layout="table")
    assert not layer._bars() and "↑" in layer._reading("B")[1]
    with TestCase().assertRaises(ValueError):
        layer.set_config(scale_min=50)
    layer.set_data(initial | {"channels": [
        dict(id="D", value=Reading(55, unit="rpm"), state="valid"),
        dict(id="B", value=48, unit="V", state="valid"),
        dict(id="C", value=Reading(45, ttl_s=0), state="valid"),
        dict(id="A", value=0, state="stale")]})
    assert all(layer._reading(k)[0] is None for k in "ABCD")
    assert "rpm" in layer._reading("D")[1] and "V" in layer._reading("B")[1]
    assert not grab(view).isNull()
    view.set_variant(None)
    assert view._variant() is None and view.frame() is original and view.selected_id() == "A"
    assert view.set_variant("channel_comparison") is layer
    view.remove_layer(layer)
    other = PropulsionMonitor()
    other.add_layer(layer)
    other.resize(230, 270)
    layer.set_data(initial)
    layer.set_config(layout="bars")
    assert not layer._bars() and layer.selected_id() == "D"
    assert not grab(other).isNull()
    QTest.keyClick(other, Qt.Key_Down)
    assert events[-1] == "A"
    layer.set_data(initial | {"channels": initial["channels"]*2})
    assert not layer._boxes()
    delete(other)
    delete(page)
    print("[通过] C10 多设备对比")


def main():
    check_c10()
    check_c08()
    check_c07()
    check_c06()
    check_c05()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
