# -*- coding: utf-8 -*-
"""核验深层、共享和循环子树及关系边计数。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.geometry_stats import _raw
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Counts(unittest.TestCase):
    def test_depth(self):
        data = [{"name":"叶"}]
        for _ in range(2500):
            data = [{"children":data}]
        self.assertEqual(_raw("icicle",data),2501)

    def test_shared_and_recursive(self):
        shared = [{"name":"叶"}]
        tree = [{"children":shared},{"children":shared}]
        for kind in ("tree","treemap","sunburst","icicle"):
            self.assertEqual(_raw(kind,tree),4)
            shared[0]["children"] = tree
            with self.assertRaises(ValueError):
                _raw(kind,tree)
            del shared[0]["children"]

    def test_edges(self):
        for key in ("links", "edges"):
            self.assertEqual(_raw("graph",{"nodes":[{},{}],key:[[1,0]]}),3)
        self.assertEqual(_raw("graph",{"nodes":[{},{}],"links":[],"edges":[[1,0]]}),2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
