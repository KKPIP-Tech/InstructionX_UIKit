# -*- coding: utf-8 -*-
"""体绘制剔除保留边界采样并支持开关及传递函数重算。"""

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
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three import templates as t
from InstructionX_UIKit.charts.three.raycast import _occupancy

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

    def test_occupancy_delta(self):
        a = np.zeros((33,34,39), np.uint16)
        w = self.view(t.single("volume3D",dict(values=a,mask=np.zeros_like(a,bool)),name="s",
                               transfer=[[0.,0.],[8.,1.]],brickSize=8,colorScale=dict(min=0,max=8)))
        rays = lambda: w._objects[0].meta["rays"]
        for n, (v,key,idx) in enumerate(((8,"values",8), (1,"mask",8),(0,"mask",8),
                                         (0,"values",8),(8,"values",7),(8,"values",32)),1):
            old = rays().occupancy
            saved = old.copy()
            b = dict(start=[idx]*3,values=np.full((1,)*3,v,dtype=bool if key=="mask" else a.dtype),field=key)
            self.assertTrue(w.patch_series_data("s",dict(blocks=[b]),base_revision=n-1,revision=n))
            new = rays()
            expected = _occupancy(new.volume,new.transfer,new.brick)
            np.testing.assert_array_equal(old,saved)
            np.testing.assert_array_equal(new.occupancy,expected)
            if n<=5:
                self.assertEqual(np.count_nonzero(expected), 8 if n%2 else 0)
            self.assertNotIn("_previous",w._objects[0].meta)
        for option in (dict(mode="mip"),dict(mode="absorption"),dict(skipEmpty=False),
                       dict(skipEmpty=True),dict(brickSize=5),dict(transfer=[[0.,1.],[8.,1.]])):
            w.update_series(0,option)
            r = rays()
            if r.pruning:
                np.testing.assert_array_equal(r.occupancy,_occupancy(r.volume,r.transfer,r.brick))
        self.assertTrue(np.all(r.occupancy==255))


if __name__ == "__main__":
    unittest.main(verbosity=2)
