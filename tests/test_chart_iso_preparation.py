# -*- coding: utf-8 -*-
"""核对独立线程求得的等值面、属性、封口和法向与直接构造一致。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import numpy as np
from InstructionX_UIKit.charts.core import default_palette
from InstructionX_UIKit.charts.three import isosurfaces as iso
from InstructionX_UIKit.charts.three.geometry import build_object, Object3D
from InstructionX_UIKit.charts.three.volume_data import Volume
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Preparation(unittest.TestCase):
    def test_preparation(self):
        z,y,x = np.ogrid[-3:4,-4:5,-5:6]
        scalar = x*x+y*y+z*z
        source = dict(values=scalar,attribute=(scalar*.3),spacing=[1.,2.,3.],
                      direction=[[-1.,0,0],[0,1.,0],[0,0,1.]])
        for flat,cap,level in ((False,False,7.8),(True,True,13.5),(True,False,200.)):
            opt = dict(type="isosurface3D",threshold=level,inside="below",cap=cap,
                       flatShading=flat, showEdges=True)
            a = build_object(0,opt,default_palette(),source)
            volume = Volume(source)
            with ThreadPoolExecutor(max_workers=1) as worker:
                state = worker.submit(iso._prepare,volume,opt,{}).result(timeout=3)
            b = Object3D(0,"待绘制","isosurface3D")
            b.meta.update(volume=volume,_prepared=state)
            with patch.object(iso,"_geometry",side_effect=AssertionError):
                iso.isosurface(b,opt,source,default_palette())
            self.assertNotIn("_prepared", b.meta)
            self.assertEqual(len(a.batches),len(b.batches))
            for u,v in zip(a.batches,b.batches):
                for field in ("vertices","colors","values","ids"):
                    np.testing.assert_array_equal(getattr(u,field),getattr(v,field))
            for field in ("indices","normals","ijk","cap","attribute","scalar","levels"):
                np.testing.assert_array_equal(a.meta.get(field),b.meta.get(field))


if __name__ == "__main__":
    unittest.main(verbosity=2)
