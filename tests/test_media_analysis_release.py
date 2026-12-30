# -*- coding: utf-8 -*-
"""宿主保留已销毁窗口的包装对象时，GPU 句柄仍须清零。"""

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


from weakref import ref
import numpy as np
from PySide6.QtWidgets import QLabel, QStyle
from shiboken6 import isValid
from InstructionX_UIKit.media import AnalysisKey, SignalRange, SpectrumFormat
from InstructionX_UIKit.components import VideoScopes, SpectrumAnalyzer
from _media_wait import until


class AnalysisResources(unittest.TestCase):
    def test_reopen(self):
        views = []
        for _ in range(3):
            for scope in (True, False):
                view = VideoScopes() if scope else SpectrumAnalyzer(history_rows=96)
                view.resize(864, 420)
                if scope:
                    key = AnalysisKey(("a", 1, 1, 1, 1), (75, 54), 1, 0, None, SignalRange(8))
                    view.set_target(key)
                else:
                    view.set_format(SpectrumFormat(1, 48000, 512, "hann", 64, reference=1, corrected=True))
                    view.set_mode("waterfall")
                    for i in range(12):
                        view.push_bins(np.ones(257), version=1, serial=i, sample=i*64)
                view.show()
                if scope:
                    view.set_planes(key, np.ones((54, 75), np.uint8))
                    until(lambda: view.scope_frame() is not None, 10)
                canvas = view.viewport()._canvas
                views.append((view, canvas))
                if canvas is not None:
                    if scope:
                        self.assertTrue(canvas.compute._objects)
                        handles = [ref(o) for o in canvas.compute._objects]
                    else:
                        until(lambda: canvas._rows.image is not None, 10)
                        handles = [ref(canvas._rows.texture)]
                        initial = canvas._rows.texture.pixelSize()
                        view.resize(626, 380)
                        until(lambda: canvas._rows.texture.pixelSize() != initial, 10)
                        handles.append(ref(canvas._rows.texture))
                view.close()
                view.deleteLater()
                APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                if canvas is not None:
                    self.assertFalse(isValid(canvas))
                    self.assertIsNone(canvas._device)
                    self.assertTrue(all(r() is None for r in handles))
                    if scope:
                        self.assertFalse(canvas.compute._objects)
                    else:
                        self.assertIsNone(canvas._rows.device)
                        self.assertIsNone(canvas._rows.texture)
                        self.assertIsNone(canvas._rows.image)
                self.assertIsInstance(QLabel().style(), QStyle)
        self.assertTrue(all(not isValid(view) for view, _ in views))


if __name__ == "__main__":
    unittest.main(verbosity=2)
