# -*- coding: utf-8 -*-
"""三维斜面法向、等值线、无效孔洞、单元归属和测量。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_plane(self):
        a = np.arange(5, dtype=float)
        data = dict(x=a, y=a, Z=a[None, :]+2*a[:, None], unit="m")
        w = self.view(t.contour(data, [1, 4.5, 7]))
        o, = w._objects
        self.assertEqual(len(o.batches[0].vertices), 32)
        np.testing.assert_allclose(o.meta["normals"][4], np.array([-1, -2, 1])/np.sqrt(6))
        for z, paths in o.meta["paths"].items():
            for path in paths:
                np.testing.assert_allclose(path @ np.array([1, 2]), z)
        self.assertAlmostEqual(w.item_at(w.project([1.5, 1., 3.5]))["value"], 3.5, places=5)
        mask = np.zeros((5, 5), bool)
        mask[2, 2] = True
        self.assertTrue(w.set_series_data(0, dict(data, mask=mask)))
        self.assertEqual(len(w._objects[0].batches[0].vertices), 24)
        section = w.surface_section([[0, 2], [4, 2]], step=1.)
        self.assertTrue(np.isnan(section["values"][2]))
        w.set_option(t.wireframe(data, interval=3))
        self.assertEqual([b.kind for b in w._objects[0].batches], ["line"])
        w.update_series(0, {"hiddenLine": True})
        self.assertEqual(len(w._objects[0].batches), 2)

    def test_terrain(self):
        w = self.view(t.terrain(dict(Z=[[0, 1], [1, 2]]), exaggeration=3))
        a = w.item_at(w.project([.5, .5, 3]))
        self.assertAlmostEqual(a["value"], 1)
        np.testing.assert_allclose(a["original"], [.5, .5, 1])
        self.assertIn("3", w.export_image().text("legend"))
        self.assertEqual(w.surface_section([[0, 0], [1, 1]], step=1.)["values"][-1], 2.)

    def test_mesh(self):
        data = dict(V=[[0, 0, 0], [1, 0, 1], [0, 1, 0]], F=[[0, 1, 2]], values=[0, 2, 4])
        w = self.view(t.single("mesh3D", data, showEdges=True))
        point = w.project([.2, .3, .2])
        self.assertAlmostEqual(w.item_at(point)["value"], 1.6)
        self.assertTrue(w.set_series_data(0, dict(data, ids=["M"], location="cell", values=[10])))
        self.assertEqual(w.item_at(point)["id"], "M")
        self.assertEqual(w.item_at(point)["value"], 10)
        with self.assertRaises(ValueError):
            w.set_series_data(0, dict(data, F=[[0, 2, 4]]))
        self.assertEqual(w.item_at(point)["id"], "M")
        w.show()
        QTest.qWait(100)
        self.assertFalse(w.export_image().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
