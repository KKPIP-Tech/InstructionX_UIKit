# -*- coding: utf-8 -*-
"""工程通道的频域切片与科学工作台同源场双向剖线。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from demo.chart_lab.engineering import Engineering
from demo.chart_lab.science import Science
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Workbench(unittest.TestCase):
    def create(self, cls):
        w = cls()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.close)
        w.resize(1160, 660)
        w.show()
        APP.processEvents()
        return w

    def test_channels(self):
        w = self.create(Engineering)
        w.set_paused(True)
        w.advance()
        self.assertGreater(np.nanmax(w.intensity), 1.2)
        self.assertLessEqual(np.nanmax(w.intensity), w.slice.primary_coord().y_axis.vmax)
        self.assertFalse(w.map.grab().isNull())
        heat = w.map.series_renderers[0]
        scale = w.map.option()["series"][0]["colorScale"]
        axis = w.slice.primary_coord().y_axis
        self.assertEqual((scale["min"], scale["max"]), (axis.vmin, axis.vmax))
        self.assertEqual(scale["unit"], "V")
        self.assertEqual(heat._cell_scale.domain, (axis.vmin, axis.vmax))
        self.assertFalse(heat._scale_band.isEmpty())
        w.readout(14)
        self.assertIn("缺测", w.status.text())
        w.wave.set_cursor(4)
        self.assertEqual(w.at, 4)
        self.assertIn("Hz", w.status.text())
        self.assertEqual(w.map._links.cursor, 4)
        w.wave.set_view_range(2, 12)
        self.assertEqual(w.map._links.bounds, (2, 12))
        w.resume()
        self.assertFalse(w.paused)

    def test_science(self):
        w = self.create(Science)
        w.set_paused(True)
        w.advance()
        self.assertEqual(w.section.section()["revision"], w.space.data_status()["lastFrame"][0])
        w._locate({"world": [.2, .4, 20]})
        d = w.section.section()
        np.testing.assert_allclose(d["points"][:, 1], .4)
        self.assertAlmostEqual(w.space.surface_section([[-1., .4], [1., .4]], step=.0125)["values"][15],
                               d["values"][15])
        w.advance()
        self.assertEqual(w.section.section()["revision"], w.sequence)
        self.assertFalse(w.space.export_image().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
