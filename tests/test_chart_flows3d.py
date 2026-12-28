# -*- coding: utf-8 -*-
"""零长段、端盖、急弯正交性和旧场版本拒收。"""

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

    def test_split(self):
        p=[[0,0,0],[1,0,0],[1,0,0],[1,1,0],[1,1,1],[1,0,1]]
        data=dict(vertices=p,offsets=[0,4],fieldRevision=1)
        w=self.view(t.single("streamline3D",data,showSeed=True))
        self.assertEqual(w.path_length(),3.)
        with self.assertRaises(ValueError):
            w.set_series_data(0,dict(data,fieldRevision=0))
        self.assertEqual(len(w._objects[0].meta["runs"]),3)
        self.assertTrue(w.set_series_data(0,dict(data,fieldRevision=3)))
        with self.assertRaises(ValueError):
            w.set_series_data(0,dict(data,fieldRevision=2))
        self.assertEqual(w._objects[0].meta["fieldRevision"],3)
        w.reset_data_source()
        self.assertTrue(w.set_series_data(0,dict(data,fieldRevision=0)))

    def test_frame(self):
        p=[[0,0,0],[1,0,0],[1,1,0],[.01,0,.03],[.01,0,1]]
        w=self.view(t.streamtube(p,[.2,.1,.2,.1,.3],sides=10))
        obj,=w._objects
        tangent,left,up=obj.meta["frames"][0]
        np.testing.assert_allclose(np.cross(left,up),tangent,atol=1.e-12)
        self.assertEqual(len(obj.batches[0].vertices),100)
        self.assertTrue(w.update_series(0,dict(caps=False)))
        self.assertEqual(len(w._objects[0].batches[0].vertices),80)
        self.assertFalse(w.export_image().isNull())
        with self.assertRaises(ValueError):
            self.view(t.streamtube(p,[.3]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
