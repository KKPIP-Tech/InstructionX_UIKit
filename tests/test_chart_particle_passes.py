# -*- coding: utf-8 -*-
"""粒子断段、孤立点、混合标识与年龄编码。"""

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
from InstructionX_UIKit.theme import T
import numpy as np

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

    def test_breaks(self):
        points = [["a",i,i,1.] for i in range(81)]
        points[5] = ["a",5,5,None]
        points[7] = ["a",7,7,None]
        points.append(dict(value=["a",81,81,.8],breakBefore=True))
        points.extend([["b",i,i,.2] for i in range(81)])
        series = dict(type="particleTrace",name="T",data=points,lineStyle=dict(width=2.,opacity=.7),
                      ageColor=T("color.warning"),tailLength=128)
        opt = dict(animation=False,series=[series],xAxis=dict(type="value",min=-1,max=85),
                   yAxis=dict(min=-.1,max=1.5))
        w = self.view(opt)
        w.show()
        QTest.qWait(230)
        r = w._series[0]
        def check():
            QTest.qWait(90)
            mgr = getattr(w._viewport,"field_passes",None)
            if mgr:
                self.assertIsNone(mgr.error)
                self.assertIsNone(mgr.layers[0].frame._image)
            def pixels(img):
                q = img.convertToFormat(QImage.Format_RGBA8888)
                return np.frombuffer(q.constBits(),np.uint8).reshape(q.height(),q.width(),4).astype("i")
            live = w.grab().toImage()
            base = w.export_image()
            delta = np.abs(pixels(live)-pixels(base)).max(axis=-1)
            self.assertLess(np.mean(delta>85),.01)
            c = w.primary_coord()
            hit = w.item_at(c.map_point(81,.8))
            self.assertEqual(hit["dataIndex"],81)
            self.assertTrue(hit["head"])
            self.assertEqual(hit["rawValue"],["a",81,81,.8])
            self.assertIsNone(w.item_at(c.map_point(80.5,.9)))
            head = w.item_at(c.map_point(80.,.2))
            self.assertEqual(head["particleId"],"b")
            self.assertEqual(head["age"],1)
            self.assertTrue(head["head"])
            self.assertEqual(w.item_at(c.map_point(6,1))["time"],6)
        check()
        self.assertEqual([i["dataIndex"] for _,i in r._hits if i["head"]],[81,162])
        w.set_option(dict(opt,series=[dict(series,showDirection=False,ageColor=None)]))
        check()
        w.set_option(dict(opt,series=[dict(series,lifetime=.1)]))
        QTest.qWait(120)
        self.assertEqual(len(w._series[0]._hits),1)
        self.assertTrue(w.item_at(w.primary_coord().map_point(81,.8))["head"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
