# -*- coding: utf-8 -*-
"""告警出现、请求、确认、解除与断流的独立事件。"""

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


def check_c02():
    page = _create("C02")
    page.resize(820, 640)
    page.show()
    QApplication.processEvents()
    lab = page.instrument_lab
    view = lab.view
    from InstructionX_UIKit.components import AlertList
    items = view.data()["events"]
    assert view._ordered() == ("E27", "E18", "E11")
    view._ack.click()
    updated = view.data()["events"][0]
    assert updated["ack"] and "cleared" not in updated and updated["state"] == "active"
    QTest.keyClick(view, Qt.Key_Down)
    assert view.selected_id() == "E18" and not view._ack.isEnabled()
    QTest.keyClick(view, Qt.Key_Return)
    assert view._expanded
    view.set_config(show_cleared=False)
    with TestCase().assertRaises(KeyError):
        view.set_selected_id("E11")
    lab.choices.setCurrentIndex(2)
    assert view.quality("events") == "stale" and not view._ack.isEnabled()
    g = AlertList()
    log, requests = [], []
    g.event_changed.connect(lambda *args: log.append(args))
    g.ack_requested.connect(requests.append)
    g.set_data({"events": [items[0]]})
    g.request_ack()
    g.request_ack()
    assert requests == ["E27"] and "ack" not in g.data()["events"][0]
    g.release_ack("E27")
    g.request_ack()
    assert requests == ["E27", "E27"]
    g.set_data({"events": [updated]})
    g.set_data({"events": Reading([updated], quality="stale")})
    assert len(log) == 2 and g.quality("events") == "stale"
    for i in range(64):
        g.set_data({"events": [dict(updated, state=str(i))]})
    assert [item[-1] for item in log[2:]] == list(map(str, range(64)))
    g.set_data({"events": []})
    assert g.selected_id() is None and len(log) == 66
    delete(g)
    delete(page)
    print("[通过] C02 集中告警与确认")


def main():
    check_c02()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
