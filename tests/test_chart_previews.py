# -*- coding: utf-8 -*-
"""图鉴缩略图编号、主题、有效内容与容量。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.previews import preview, _sheet
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Preview(unittest.TestCase):
    def test_previews(self):
        for theme in ("light","dark"):
            seen = set()
            for entry in ENTRIES:
                image=preview(entry,theme)
                with self.subTest(theme=theme,entry=entry.key):
                    self.assertEqual(image.size().toTuple(),(480,240))
                    pixels=np.frombuffer(image.constBits(),dtype=np.uint8).reshape(240,480,4)[:,:,:3]
                    self.assertEqual(pixels[:2,:2].mean()<127, theme=="dark")
                    self.assertGreater(pixels.std(),3)
                    self.assertNotIn(image.cacheKey(),seen)
                    seen.add(image.cacheKey())
            self.assertEqual(len(seen),120)
        self.assertLessEqual(preview.cache_info().currsize,32)
        self.assertLessEqual(_sheet.cache_info().currsize,2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
