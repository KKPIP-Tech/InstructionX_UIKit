# -*- coding: utf-8 -*-
"""旧手册示例保持回车优先，图表别名仍可直接定位。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.manual.search import topics, lessons, normalized, find_symbols, examples
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ChartSearch(unittest.TestCase):
    def test_legacy_priority(self):
        for key, label, chart in (("anim_property","脉冲","stem"),("basic_widgets","工具栏","toolbox")):
            results = find_symbols(normalized(label))
            self.assertEqual(results["charts"].location,"atlas/"+chart)
            self.assertLess(results[key].score,results["charts"].score)
            direct = find_symbols(normalized("图鉴"+label))["charts"]
            self.assertEqual((direct.score,direct.location),(0,"atlas/"+chart))

    def test_old_examples(self):
        for key in topics():
            if key not in lessons() or key=="charts":
                continue
            for e in examples(key):
                for query in (e.title,e.name):
                    hits = find_symbols(normalized(query))
                    if "charts" in hits and key in hits and hits["charts"].location.startswith("atlas/"):
                        self.assertLess(hits[key].score,hits["charts"].score,(key,query))


if __name__ == "__main__":
    unittest.main(verbosity=2)
