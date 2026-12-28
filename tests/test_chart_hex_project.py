# -*- coding: utf-8 -*-
"""并行分箱的原始数据下标、空窗、对数轴和权重守恒。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from unittest.mock import patch
import numpy as np
from InstructionX_UIKit.charts import hex_project as hp

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Buckets(unittest.TestCase):
    def test_compare(self):
        rng = np.random.default_rng(129)
        data = rng.uniform(1,100.,(400000,3))
        data[:140000,0] = 25.
        for x,y,w in (((1.,100.,False),(1.,100.,False),3),
                      ((20.,48.,True),(1.,100.,False),2),
                      ((-5.,0.,False),(1.,100.,False),3)):
            a = data[:,:w]
            with patch.object(hp,"_WORKERS",1):
                slow,before = hp.group(a,(x,y),1761.,1000.,11.)
            with patch.object(hp,"_WORKERS",3):
                got,after = hp.group(a,(x,y),1761.,1000.,11.)
            np.testing.assert_equal(slow,got)
            for i in (0,1,2,3,4):
                np.testing.assert_equal(before[i],after[i])
            np.testing.assert_allclose(before[5],after[5],rtol=1.e-12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
