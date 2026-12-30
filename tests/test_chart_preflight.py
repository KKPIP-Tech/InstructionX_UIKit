# -*- coding: utf-8 -*-
"""模型单独存储和绑定视图的校验边界。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Validation(unittest.TestCase):
    def test_preflight(self):
        bad = {"series": [{"type": "rangeArea", "data": [[0, 1, 0]]}]}
        remote = ch.ChartOptionModel(bad)
        self.assertEqual(remote.revision, 1)
        with self.assertRaisesRegex(ValueError, "rangeArea"):
            ch.ChartWidget.validate_option(bad)
        good = ch.ChartOptionModel({"series": [{"type": "line", "data": [1, 2]}]})
        view = ch.ChartWidget()
        self.addCleanup(view.close)
        view.set_option_model(good)
        with self.assertRaises(ValueError):
            view.set_option_model(remote)
        self.assertIs(view.option_model, good)
        with self.assertRaises(ValueError):
            good.update_option(bad)
        self.assertEqual(good.revision, 1)
        view.set_option_model(None)
        good.set_option(bad)
        self.assertEqual(good.revision, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
