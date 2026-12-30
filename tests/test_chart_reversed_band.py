# -*- coding: utf-8 -*-
"""倒序区间带保持数值语义、断带、两条边的样式和插值命中。"""

from itertools import product
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import ChartWidget, band_rhi
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def axis(reverse):
    return dict(type="value", min=10 if reverse else 0, max=0 if reverse else 10)


def pixels(img, box):
    q = img.convertToFormat(QImage.Format_RGBA8888)
    a = np.frombuffer(q.constBits(), np.uint8).reshape(q.height(), q.width(), 4)
    d = q.devicePixelRatio()
    return a[round(box.top()*d)+4:round(box.bottom()*d)-4,
             round(box.left()*d)+4:round(box.right()*d)-4].astype("i")


class Direction(unittest.TestCase):
    def view(self, data, rx, ry):
        w = ChartWidget()
        self.addCleanup(dispose, w)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(856, 494)
        w.set_option(dict(animation=False, xAxis=axis(rx), yAxis=axis(ry),
                          series=[dict(name="范围", type="rangeArea", data=data,
                                       upperLineStyle=dict(width=3.), lowerLineStyle=dict(width=1.))]))
        w._layout_all()
        return w

    def test_interpolate(self):
        rows = np.array([[0,1,4],[2,3,5],[4,3,7],[5,np.nan,np.nan],[7,0,1],[8,5,9],[10,6,9]],float)
        for rx, ry, numeric in product((True, False), repeat=3):
            with self.subTest(x=rx, y=ry, matrix=numeric):
                w = self.view(rows if numeric else rows.tolist(), rx, ry)
                r, = w.series_renderers
                point = r._coord.map_point
                for x, y, i in ((.4,3,0),(1.7,4,1),(4,3,2),(7.3,2,4),(7.8,5,5),(9.8,7,6)):
                    hit = r.hit_test(point(x,y))
                    self.assertIsNotNone(hit, (x, y))
                    self.assertEqual(hit["dataIndex"], i)
                    self.assertEqual(hit["value"], tuple(rows[i,1:]))
                for x,y in ((2,7),(3,8),(4.3,4),(5,5),(6.7,1),(7.8,3),(7.3,7)):
                    self.assertIsNone(r.hit_test(point(x,y)), (x,y))

    @staticmethod
    def data():
        x = np.linspace(-2.,12.,2801)
        y = 3.+np.sin(x*1.7)
        rows = np.column_stack((x, y, y+3.))
        rows[(x>4.) & (x<5.),1:] = np.nan
        return rows

    def test_device_geometry(self):
        # 仅检查设备命令准备。真实像素另测。
        rows = self.data()
        for rx,ry in product((True,False), repeat=2):
            w = self.view(rows, rx, ry)
            r, = w.series_renderers
            with patch.object(w._viewport, "field_passes", create=True):
                w._layout_all(force=True)
            self.assertIsInstance(r._geometry, band_rhi.DeviceBand)
            band = r._geometry.items[0].arrows
            self.assertEqual(len(band.strips), 2)
            offset = 0
            for x, high, low in band.strips:
                self.assertTrue(np.all(np.diff(x)>0.))
                n = len(x)-1
                fill, upper, lower = band.buffer[offset:offset+3*n].reshape(3,n,8)
                offset += 3*n
                np.testing.assert_allclose(fill[:,1], np.minimum(high,low)[:-1], rtol=1.e-6)
                np.testing.assert_allclose(fill[:,6], np.maximum(high,low)[1:], rtol=1.e-6)
                np.testing.assert_allclose(upper[:,1], high[:-1], rtol=1.e-6)
                np.testing.assert_allclose(lower[:,1], low[:-1], rtol=1.e-6)
                self.assertTrue(np.all(upper[:,7]==3.) and np.all(lower[:,7]==1.))
                a,b = (r._coord.map_point(t,3.).x() for t in (4,5))
                self.assertFalse(np.any((x>min(a,b)+1.) & (x<max(a,b)-1.)))
            self.assertEqual(offset, len(band.buffer))

    def test_display(self):
        w = self.view(self.data(), True, True)
        w.show()
        QTest.qWait(135)
        passes = getattr(w._viewport,"field_passes",None)
        if passes:
            self.assertIsNone(passes.error)
            self.assertGreater(len(passes.layers[0].old), 1500)
        box = w.primary_coord().plot
        got,ref = (pixels(img,box) for img in (w.grab().toImage(), w.export_image()))
        delta = np.max(abs(got-ref),axis=2)
        self.assertLess(delta.mean(),2.)
        self.assertLess(np.mean(delta>64),.005)
        self.assertIsNotNone(w.item_at(w.primary_coord().map_point(3,4)))
        self.assertIsNone(w.item_at(w.primary_coord().map_point(4.5,4)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
