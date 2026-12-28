# -*- coding: utf-8 -*-
"""预览及复制的示例应有相同的辅助说明。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player
from demo.chart_lab.atlas.sources import source
from shiboken6 import delete
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Access(unittest.TestCase):
    def test_entries(self):
        for e in ENTRIES:
            with self.subTest(entry=e.key):
                p = Player(e)
                try:
                    code = source(e)
                    names = {v.accessibleName() for v in p.views}
                    self.assertEqual(len(names),len(p.views))
                    for view in p.views:
                        self.assertIn(e.title,view.accessibleName())
                        self.assertIn(view.accessibleName(),code)
                        if not e.spatial:
                            self.assertIn(view.accessibleDescription(),code)
                            self.assertTrue(view.option()["keyboardNavigation"])
                    self.assertTrue(p.advance())
                finally:
                    delete(p.widget)


if __name__ == "__main__":
    unittest.main(verbosity=2)
