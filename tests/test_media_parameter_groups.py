# -*- coding: utf-8 -*-
"""属性组和关键帧选择只按字段路径同步。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from InstructionX_UIKit.components import ClipInspector
from InstructionX_UIKit.media import ClipParameter


class Groups(unittest.TestCase):
    def test_inspector(self):
        p = ClipInspector()
        self.addCleanup(p.close)
        p.set_schema((ClipParameter("gain", "增益", -60, 20, animatable=True, group="声音"),
                      ClipParameter("height", "高度", 1, 200, animatable=True, group="画面"),
                      ClipParameter("volume", "音量", 0, 120, group="声音")))
        p.set_selection(("A", "B"), primary="B")
        data = {"A": {"gain": 0, "volume": 34, "height": 100},
                "B": {"gain": 2, "volume": 22, "height": 130}}
        p.set_values(data, revision=4)
        p.set_key_context(time=240, keys={"height": "k"})
        p.resize(290, 430)
        p.show()
        APP.processEvents()
        requests, selection = [], []
        p.key_requested.connect(requests.append)
        p.parameter_selected.connect(selection.append)
        self.assertEqual(p.parameter(), "gain")
        self.assertEqual(p._value.value(), 2)
        self.assertFalse(p.request_parameter("gain", 19, mode="delta"))
        self.assertIn("B", p._status.text())
        self.assertTrue(p.select_parameter("height"))
        self.assertEqual(p._grid.entries()[0].property_id, "height")
        self.assertEqual(selection, [])
        self.assertIn("◆", p._key.text())
        p._key.click()
        p._menu.hide()
        self.assertEqual(requests, [])
        p._update_key.trigger()
        self.assertEqual(requests[0].context["action"], "update")
        self.assertEqual(requests[0].context["keys"]["height"], "k")
        p.set_values(data, revision=5, operation_id=requests[0].operation_id)
        p._remove_key.trigger()
        self.assertEqual(requests[-1].context["action"], "remove")
        p.reject_edit(requests[-1].operation_id, "未保存")
        p.select_parameter("volume", notify=True)
        self.assertEqual(selection, ["volume"])
        self.assertFalse(p._key.isEnabled())
        p.set_selection(())
        self.assertEqual(p._grid.entries(), ())
        self.assertNotIn("22", p._value.text())
        self.assertFalse(p.request_key("height"))
        p.set_selection(("A", "B"))
        p.set_values(data, revision=6, locked={"B"})
        self.assertIn("B", p._status.text())
        p.set_values(data, revision=7, limits={"A": {"volume": (2, 20)}, "B": {"volume": (30, 60)}})
        self.assertFalse(p._apply.isEnabled())
        p._mode.set_current(1)
        self.assertTrue(p._apply.isEnabled())


if __name__ == "__main__":
    unittest.main(verbosity=2)
