# -*- coding: utf-8 -*-
"""检查等值面预算恰好足够、首块超额、缓存复用和增量更新。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from unittest.mock import patch
from InstructionX_UIKit.charts.three import iso_edges, isosurfaces as iso
from InstructionX_UIKit.charts.three.volume_data import Volume
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Bounds(unittest.TestCase):
    def test_stop_before_next_block(self):
        vol = Volume(np.indices((20,20,20))[0].astype(np.uint16) % 2)
        for cap in (False,True):
            module, name = (iso, "_tile") if cap else (iso_edges, "cells")
            with patch.object(module, name, wraps=getattr(module,name)) as build:
                with self.assertRaisesRegex(ValueError, "maxTriangles"):
                    iso._geometry(vol, dict(blockSize=4,maxTriangles=70,cap=cap), [.4], {})
                self.assertEqual(build.call_count, 1)

    def test_exact_budget_and_reuse(self):
        field = np.indices((10,11,12))[0].astype(np.uint16)
        vol = Volume(field)
        opt = dict(blockSize=3)
        levels = [2.3, 6.1]
        for group in (levels[:1], levels):
            state, mesh = iso._geometry(vol, opt, group, {})
            limit = len(mesh[1])
            old = dict(state,volume=vol)
            untouched = Volume(field.copy())
            changed = field.copy()
            changed[0,0,0] += 1
            dirty = Volume(changed,previous=vol,touched={"values":[((0,0,0),(1,1,1))]})
            for data,prev in ((vol,{}),(untouched,old),(dirty,old)):
                s, result = iso._geometry(data, dict(opt,maxTriangles=limit), group, prev)
                self.assertEqual(len(result[1]), limit)
                if data is untouched:
                    self.assertEqual(s["rebuilt"], 0)
                with self.assertRaisesRegex(ValueError,"maxTriangles"):
                    iso._geometry(data,dict(opt,maxTriangles=limit-1), group, prev)


if __name__ == "__main__":
    unittest.main(verbosity=2)
