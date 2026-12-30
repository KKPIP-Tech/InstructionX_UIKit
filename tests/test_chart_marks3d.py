# -*- coding: utf-8 -*-
"""球、圆盘、方块与菱形共用逻辑边界。"""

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
from PySide6.QtGui import QColor, QImage
from InstructionX_UIKit.theme import T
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

    def test_shape(self):
        w = self.view(dict(t.single("scatter3D",[[0,0,0]],symbolSize=60),
                           grid3D=dict(show=False),viewNavigator=dict(show=False)))
        w.show()
        for style,count in (("circle",1),("square",2),("diamond",0),("sphere",1)):
            w.update_series(0,dict(symbol=style))
            QTest.qWait(86)
            image = w.export_image()
            center = w.project([0,0,0])
            hits = 0
            for offset in (18,25):
                pos = center+QPointF(offset,offset)
                picked = w.item_at(pos) is not None
                pixel = image.pixelColor((pos*image.devicePixelRatio()).toPoint())
                self.assertEqual(picked,pixel.name()!=QColor(T("color.bg.base")).name(),(style,pos,pixel))
                hits += picked
            self.assertEqual(hits,count)
        self.assertTrue(w.option()["series"][0]["symbol"]=="sphere")
        with self.assertRaisesRegex(ValueError,"symbol"):
            w.update_series(0,dict(symbol="未知"))
        self.assertEqual(w.option()["series"][0]["symbol"],"sphere")

    def test_labels(self):
        data = dict(ids=["a","b","c","d"],vertices=[[0,0,0],[np.nan,0,0],[2,0,0],[3,0,0]],
                    labels=["水平站","缺测","样本 3","额外点"],sizes=[20,18,32,25])
        w = self.view(t.single("scatter3D",data,label=dict(show=True,maxCount=2)))
        obj = w._objects[0]
        self.assertEqual([x[1] for x in obj.meta["labels"]],["水平站","样本 3"])
        self.assertEqual(obj.meta["labelRadii"],[10,16])
        self.assertEqual(w.item_at(w.project([2,0,0]))["dataIndex"],2)
        with self.assertRaisesRegex(ValueError,"labels"):
            w.set_series_data(0,dict(data,labels=["一项"]))
        w.update_series(0,dict(label={"show":False}))
        self.assertNotIn("labels",w._objects[0].meta)


if __name__ == "__main__":
    unittest.main(verbosity=2)
