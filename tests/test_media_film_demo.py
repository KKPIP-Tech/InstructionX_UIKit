# -*- coding: utf-8 -*-
"""掠览临时切换检视器的监看源，恢复项目帧和选段。"""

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

from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from demo.manual.examples import lessons
from _media_wait import until


class FilmProgram(unittest.TestCase):
    def test_m12_4(self):
        ns = {"__name__": "copy_check"}
        exec(compile(lessons()["filmstrip"].source(runnable=True), "copy.py", "exec"), ns)
        e = ns["filmstrip"]()
        self.addCleanup(e.close)
        v = e.strip.viewport()
        e.show()
        until(lambda: e.viewer.displayed_frame)
        original = e.viewer.displayed_frame
        self.assertEqual((original.source_id, original.frame_id), ("project", 100))
        seek, changes = [], []
        e.strip.seek_requested.connect(seek.append)
        e.strip.range_requested.connect(changes.append)
        e.strip.insert_requested.connect(changes.append)
        for i in range(20):
            xy = QPointF(24+i*34, 75)
            APP.sendEvent(v, QMouseEvent(QEvent.MouseMove, xy, v.mapToGlobal(xy),
                                          Qt.NoButton, Qt.NoButton, Qt.NoModifier))
            until(lambda: e.viewer.displayed_frame and e.viewer.displayed_frame.source_id == "coast"
                  and e.viewer.displayed_frame.frame_id == v.at(xy.x()))
            self.assertEqual(e.position, 100)
        APP.sendEvent(v, QEvent(QEvent.Leave))
        until(lambda: e.viewer.displayed_frame and e.viewer.displayed_frame.identity == original.identity)
        self.assertEqual(e.viewer.displayed_frame.image.cacheKey(), original.image.cacheKey())
        self.assertEqual((seek, changes, e.strip.selection()), ([], [], (180, 720)))
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(500, 70))
        self.assertEqual(seek, [v.at(500)])
        self.assertEqual(e.position, seek[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
