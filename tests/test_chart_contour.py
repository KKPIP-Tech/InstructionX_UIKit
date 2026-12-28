# -*- coding: utf-8 -*-
"""等值交点精度、鞍点、分片更新与共享源一致性。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.field_data import Field
from InstructionX_UIKit.charts import templates as t
from InstructionX_UIKit.charts.isolines import Contours
from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ContourTest(unittest.TestCase):
    def test_gaussian(self):
        x = np.linspace(-1, 1, 513)
        z = 20 + 60 * np.exp(-4*(x[None, :]**2+x[:, None]**2))
        grid = {"x": x, "y": x, "values": z}
        c = Contours()
        loops = c.extract(Field.read(grid), [50])
        path, = loops[50]
        np.testing.assert_allclose(path[0], path[-1])
        self.assertLess(np.abs(np.linalg.norm(path, axis=1) - np.sqrt(np.log(2)/4)).max(), 1e-5)
        mask = np.zeros(z.shape, bool)
        mask[256, 362] = True
        grid["mask"] = mask
        path, = c.extract(Field.read(grid), [50])[50]
        self.assertFalse(np.allclose(path[0], path[-1]))
        self.assertEqual(c.changed, 2)
        c.extract(Field.read(grid), [50])
        self.assertEqual(c.changed, 0)

    def test_decider(self):
        c = Contours(1)
        for values, expected in (([[3, -1], [-1, 3]], 1.), ([[1, -3], [-3, 1]], 0.)):
            paths = c.extract(Field.read({"values": values}), [0])[0]
            self.assertEqual(len(paths), 2)
            a, b = paths[0]
            self.assertEqual(a[1], 0.)
            self.assertEqual(b[0], expected)
        grid = {"values": [[-1, 0, 1], [-1, 0, 1], [-1, 0, 1]]}
        line, = c.extract(Field.read(grid), [0])[0]
        self.assertEqual(len(line), 3)
        self.assertTrue(np.all(line[:, 0] == 1.))

    def test_ref(self):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        grid = {"values": [[0, 10, 20], [0, 10, 20]]}
        v.set_option(dict(animation=False, series=[
            dict(name="f", type="scalarField", data=grid),
            dict(name="c", type="contour", fieldRef="f", levels=[5, 10, 15])]))
        self.assertEqual(v.probe(1, .4, series="c")["level"], 10.)
        self.assertTrue(v.set_series_data("f", {"values": [[10, 15, 20], [10, 15, 20]]}, revision=2))
        info = v.probe(1, .4, series="c")
        self.assertEqual((info["level"], info["fieldRevision"]), (15, 2))
        self.assertEqual(v.series_renderers[1].paths[5], [])
        v.set_option(t.filled_contour(grid, [3, 5, 9], focusLevel=5))
        self.assertEqual(v.probe(.5, .5)["band"], 2)
        self.assertFalse(ready_image(v).isNull())
        with self.assertRaises(ValueError):
            v.set_option(t.filled_contour(grid, [3, 2]))
        with self.assertRaises(ValueError):
            v.set_option(dict(series=[dict(type="contour", name="loop", fieldRef="loop", levels=[1])]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
