# -*- coding: utf-8 -*-
"""图表用途分类对原编目的完整性与搜索优先级。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.browse import OWNER, TOPICS, ENTRIES, search
from demo.manual.search import find_symbols, normalized
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Browse(unittest.TestCase):
    def test_index(self):
        self.assertEqual(len(TOPICS),12)
        self.assertEqual(len(OWNER),120)
        all_items = [item for section in TOPICS for item in section.entries]
        self.assertCountEqual(all_items,ENTRIES)
        self.assertCountEqual(search(),ENTRIES)
        for i,e in enumerate(ENTRIES,1):
            self.assertEqual(search(e.key)[0],e)
            self.assertEqual(search(str(i).zfill(3)),(e,))
            self.assertIn(e,search(e.title,OWNER[e.key].key))
        self.assertEqual(len(search("3D")),24)
        self.assertEqual(len(search("二维")),96)

    def test_search(self):
        for query, name in (("置信区间","rangeArea"),("003","line3D"),("成交量","priceVolume"),
                            ("k 线","candlestick"),("3D  symbolSize 2","scatter3D"),
                            ("k-line","candlestick"),("HEAT_MAP","heatmap")):
            self.assertEqual(search(query)[0].key,name)
        self.assertFalse(search("K线","stats"))
        self.assertFalse(search("xyz987"))
        self.assertEqual([e.key for e in search("蜡烛")],["candlestick","priceVolume"])
        self.assertEqual(find_symbols(normalized("置信区间"))["charts"].location,"atlas/rangeArea")
        self.assertEqual(find_symbols(normalized("charts.line"))["charts"].location,"example/line")


if __name__ == "__main__":
    unittest.main(verbosity=2)
