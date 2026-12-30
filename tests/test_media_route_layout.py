# -*- coding: utf-8 -*-
"""声道路由面板在高密度触控和长端口名下保留操作区与当前发送。"""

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


from dataclasses import replace
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.media import Channel
from demo.manual.examples import lessons


class RoutePanel(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.addCleanup(set_language, "zh")
        self.v = v = lessons()["channel_matrix"].window()
        self.addCleanup(self.dispose)
        self.d = DensityManager(v)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(1120, 492)
        v.show()
        QTest.qWait(50)

    def dispose(self):
        self.v.close()
        self.v.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def verify(self, width):
        v = self.v
        v.resize(width, 494)
        QTest.qWait(75)
        self.assertEqual(v.width(), width)
        buttons = (v._connect, v._disconnect, v._set)
        for control in (v._panel, *buttons, v._draft, v._warn, v._status):
            self.assertTrue(control.isVisible())
            self.assertTrue(control.parentWidget().rect().contains(control.geometry()),
                            (control, control.geometry(), control.parentWidget().rect()))
        for label in (v._draft, v._warn, v._status):
            self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
        self.assertEqual(v._pair, (6, 104))
        self.assertEqual(len(v.changes()), 2)

    def test_wrap(self):
        self.d.apply("touch")
        for width in (1120, 480, 822, 1110):
            self.verify(width)
        self.assertTrue(self.v._set.isEnabled())
        QTest.mouseClick(self.v._set, Qt.LeftButton)
        self.assertIn("-3", self.v._gain.text())

    def test_long_port_names(self):
        v = self.v
        ports = v._map.ports
        outputs = tuple(Channel(c.id, "Studio_A_"*6+c.name, c.name) for c in ports.outputs)
        self.assertTrue(v.set_ports(replace(ports, version=2, outputs=outputs)))
        self.d.apply("touch")
        self.verify(1080)
        self.assertIn("Studio_A_", v._draft.text())
        self.assertEqual(v._to.currentData(), 104)
        self.d.apply("standard")
        self.verify(480)


if __name__ == "__main__":
    unittest.main(verbosity=2)
