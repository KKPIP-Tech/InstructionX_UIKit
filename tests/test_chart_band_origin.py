# -*- coding: utf-8 -*-
"""片元着色中临界样点平移、二次精度冲突和回退恢复。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.field_plane import MAX_CUTS, numeric_range
from InstructionX_UIKit.charts.intensity import Scale
from InstructionX_UIKit.theme import T
import numpy as np
from InstructionX_UIKit.charts.field_plane import display_origin
from InstructionX_UIKit.charts.field_data import Field

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_edges(self):
        raw = np.array([[17.9999999,17.9999999,18.0],[17.9999999,18.0,18.000001]])
        levels = [12.,18.,23.]
        scale = Scale(dict(colorScale=dict(type="piecewise",min=10,max=24,levels=levels)),
                      raw,np.isfinite(raw),[T("color.primary")])
        f = Field.read(raw,1)
        self.assertEqual(display_origin(f,scale),18.)
        adjacent = raw.copy()
        adjacent[-1,-1] = 22.99999999
        self.assertIsNone(display_origin(Field.read(adjacent,1),scale))
        opt = dict(animation=False,series=[dict(type="contour",filled=True,levels=levels,
                    data=raw,showLines=False,interpolation="nearest",colorScale=scale.opt)])
        v = self.view(opt)
        v.show()
        QTest.qWait(190)
        mgr = getattr(v._viewport,"field_passes",None)
        if mgr:
            self.assertIsNone(mgr.error)
            self.assertEqual(mgr.layers[0].frame.origin,18.)
        image = v.grab().toImage()
        for i,expected in enumerate(raw[0]):
            p = v.primary_coord().map_point(i,.2)
            p.setX(min(v.primary_coord().plot.right()-5,max(p.x(),v.primary_coord().plot.left()+5)))
            self.assertEqual(v.probe(i,.2)["value"],expected)
            x,y = (p*image.devicePixelRatio()).toTuple()
            np.testing.assert_allclose(image.pixelColor(round(x),round(y)).getRgb(),
                                       scale.color(expected).getRgb(),atol=2)
        v.set_series_data(0,adjacent)
        QTest.qWait(180)
        if mgr:
            self.assertNotIn(0,mgr.layers)
        v.set_series_data(0,raw)
        QTest.qWait(180)
        if mgr:
            self.assertIsNone(mgr.layers[0].frame._image)


if __name__ == "__main__":
    unittest.main(verbosity=2)
