# -*- coding: utf-8 -*-
"""标量、子类、映射和数组的跨帧所有权。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Own(unittest.TestCase):
    def test_types(self):
        from InstructionX_UIKit.charts.frames import owned
        from collections import UserDict
        class Scalar(float):
            pass
        value = Scalar(4.)
        value.extra = [1]
        data = UserDict(dict(points=[dict(a=np.array([1,2]),b=[value],c=(2.,np.int64(8)))],
                             other=[None,0,True,4.,'a']))
        snapshot = owned(data)
        data["points"][0]["a"][0] = 9
        value.extra[0] = 7
        data["points"].clear()
        out = snapshot["points"][0]
        self.assertEqual(out["a"][0],1)
        self.assertFalse(out["a"].flags.writeable)
        self.assertEqual(out["c"],[2.,8])
        self.assertIs(type(out["c"][1]),np.int64)
        self.assertEqual(out["b"][0].extra,[1])
        with self.assertRaises(TypeError):
            owned(dict(values=np.array(["a"],object)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
