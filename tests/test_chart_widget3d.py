# -*- coding: utf-8 -*-
"""三维路径探头同帧提交、导航、交互与导出证据。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class View3D(unittest.TestCase):
    def setUp(self):
        self.w = Chart3DWidget()
        self.w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.w.resize(760, 460)
        self.addCleanup(self.w.close)
        self.w.set_option({"schema_version": 1, "grid3D": {"unit": "mm", "up": "z"},
                           "series": [{"type": "line3D", "name": "path"},
                                      {"type": "scatter3D", "name": "point"}]})
        self.w.set_series_data("path", [[0, 0, 0], [3, 4, 0]], revision=1)
        self.w.set_series_data("point", [[3, 4, 0]], revision=1)

    def test_path(self):
        w = self.w
        self.assertEqual(w.path_length(), 5)
        self.assertEqual(w.measure([0, 0, 0], [3, 4, 0]), 5)
        w.update_option({"camera": {"projection": "perspective"}})
        frame = {"path": [[0, 0, 0], [3, 4, 0], [3, 4, 2]], "point": [[3, 4, 2]]}
        self.assertTrue(w.submit_frame(frame, sequence=2, timestamp_ns=5))
        self.assertEqual(w.path_length(), 7)
        self.assertAlmostEqual(w.item_at(w.project([3, 4, 2]))["world"][2], 2)
        with self.assertRaises(ValueError):
            w.submit_frame({"path": [], "point": [[0, 1]]}, sequence=3, timestamp_ns=6)
        self.assertEqual(w.path_length(), 7)
        self.assertEqual(w.data_status()["lastFrame"][0], 2)
        self.assertTrue(w.append_series_data(0, [[3, 4, 5]], capacity=5, sequence=1))
        self.assertEqual(w.path_length(), 10)

    def test_controls(self):
        w = self.w
        w.show()
        QTest.qWait(40)
        current = w.diagnostics()
        self.assertFalse(w.navigator.isHidden())
        w.update_option({"viewNavigator": {"show": False}})
        self.assertTrue(w.navigator.isHidden())
        old = w.camera.snapshot()
        QTest.mousePress(w, Qt.LeftButton, pos=QPoint(230, 120))
        QTest.mouseMove(w, QPoint(310, 126))
        self.assertNotEqual(w.camera.snapshot(), old)
        QTest.keyClick(w, Qt.Key_Escape)
        QTest.mouseRelease(w, Qt.LeftButton, pos=QPoint(310, 126))
        self.assertEqual(w.camera.snapshot(), old)
        with self.assertRaises(ValueError):
            w.update_option({"camera": {"projection": "unknown"}})
        w.update_option({"camera": {"projection": "perspective"}})
        self.assertEqual(w.camera.pose.projection, "perspective")
        self.assertEqual(w.diagnostics()["geometryRevision"], current["geometryRevision"])
        self.assertEqual(w.path_length(), 5)
        image = w.export_image()
        self.assertFalse(image.isNull())
        self.assertEqual(image.text("unit"), "mm")
        self.assertEqual(image.text("cameraRevision"), str(w.camera.revision))
        self.assertTrue(image.text("dataRevisions"))
        if APP.platformName() == "windows":
            self.assertTrue(w.capabilities()["deviceActive"], w.diagnostics())
            self.assertEqual(w.diagnostics()["geometryBytes"], current["geometryBytes"])

    def test_channel(self):
        channel = self.w.data_channel("path", mode="append", capacity=8)
        self.w.on_ui_deactivated()
        channel.post([[3, 4, 2]], sequence=3)
        self.assertEqual(self.w.path_length(), 5)
        self.w.on_ui_activated()
        self.assertEqual(self.w.path_length(), 7)
        self.w.set_option({"series": []})
        self.assertTrue(channel.status()["closed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
