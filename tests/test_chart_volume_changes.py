# -*- coding: utf-8 -*-
"""分块范围、有效域与完整等值面重建一致。"""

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

    def test_limits_and_masks(self):
        a = np.zeros((20, 25, 33), np.uint16)
        a[1:19,4:20,7:23] = 8
        source = dict(values=a, mask=np.zeros_like(a,bool))
        w = self.view(t.single("isosurface3D", source, name="s", threshold=4., blockSize=4))
        at = lambda: w._objects[0].meta
        initial = at()["volume"]
        for step,(field, index, new) in enumerate((
                ("values", (4, 8, 8), 0), ("mask", (4, 8, 8), True),
                ("values", (19, 24, 32), 9), ("values", (0, 0, 0), 8),
                ("mask", (4, 8, 8), False)),1):
            before = at()["volume"]
            block = dict(field=field,start=index,values=np.full((1,)*3,new,source[field].dtype))
            self.assertTrue(w.patch_frame({"s":dict(blocks=[block])},base_revision=step-1,
                                          revision=step,sequence=step,timestamp_ns=step))
            current = at()["volume"]
            self.assertLessEqual(at()["rebuilt"],8)
            self.assertEqual(len(current.dirty(before,4,after=1,cells=True)),8 if step in (1,2,5) else 1)
            if step>1:
                self.assertIsNone(current.dirty(initial,4))
            opt = w.option()
            self.assertEqual(set(opt["series"][0]["data"]), {"values","mask"})
            full = self.view(opt)._objects[0]
            self.assertEqual(at()["tiles"].keys(),full.meta["tiles"].keys())
            for key in ("vertices","ijk","scalar","triangleLevels"):
                np.testing.assert_array_equal(at()[key], full.meta[key])
        self.assertEqual(initial.values[4,8,8], 8)

    def test_unmasked_and_reference(self):
        a = np.zeros((19,)*3,np.uint16)
        opt = t.single("slice3D", dict(V=a), name="s")
        opt["series"].append(dict(name="iso", type="isosurface3D", threshold=.5, blockSize=4, fieldRef="s"))
        w = self.view(opt)
        initial = w._objects[0].meta["volume"]
        self.assertTrue(initial.full)
        self.assertFalse(initial.valid.flags.writeable)
        self.assertEqual(initial.valid.strides,(0,0,0))
        delta = dict(blocks=[dict(start=[8]*3, field="V", values=np.ones((1,)*3,np.uint16))])
        self.assertTrue(w.patch_series_data("s",delta,base_revision=0,revision=1))
        current = w._objects[0].meta["volume"]
        self.assertIs(current,w._objects[1].meta["volume"])
        self.assertEqual(w._objects[1].meta["rebuilt"],8)
        self.assertTrue(w.patch_series_data("s",delta,base_revision=1,revision=2))
        self.assertEqual(w._objects[1].meta["rebuilt"],0)
        self.assertTrue(w.set_series_data("s",dict(V=a),revision=3))
        self.assertIsNone(w._objects[0].meta["volume"].dirty(current,4))
        self.assertIsNone(w._objects[1].meta.get("vertices"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
