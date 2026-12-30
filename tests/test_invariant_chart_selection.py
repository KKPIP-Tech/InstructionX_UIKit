# -*- coding: utf-8 -*-
"""图鉴选择必须命中完整的请求集合，明确区分全选、默认抽查和非法输入。"""

import os
from unittest.mock import patch
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _chart_selection as selection
from demo.chart_lab.atlas.catalog import ENTRIES


class ChartSelection(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("IX_CHART_KEYS", None)
        os.environ.pop("IX_MOTION_KEYS", None)

    def test_defaults_and_full_catalog(self):
        catalog = tuple(entry.key for entry in ENTRIES)
        self.assertGreaterEqual(len(catalog), 120)
        self.assertEqual(selection.selected_keys(), catalog)
        self.assertEqual(selection.selected_keys("line pie"), ("line", "pie"))
        os.environ["IX_CHART_KEYS"] = " all "
        self.assertEqual(selection.selected_keys("line pie"), catalog)
        self.assertEqual(sum(selection.expected_views(key) for key in catalog), len(catalog) + 3)

    def test_subset_order_and_independent_motion_filter(self):
        os.environ["IX_CHART_KEYS"] = "pie\tline"
        os.environ["IX_MOTION_KEYS"] = "surface3D"
        os.environ["IX_RECOVERY_KEYS"] = "all"
        self.assertEqual(selection.selected_keys(), ("pie", "line"))
        self.assertEqual(selection.selected_keys(variable="IX_MOTION_KEYS"), ("surface3D",))
        self.assertEqual(selection.selected_keys(variable="IX_RECOVERY_KEYS"), tuple(e.key for e in ENTRIES))

    def test_reject_empty_unknown_and_duplicates(self):
        for request in ("", "  ", "typo", "line missing", "all pie", "pie pie"):
            with self.subTest(request=request):
                os.environ["IX_CHART_KEYS"] = request
                with self.assertRaisesRegex(ValueError, "IX_CHART_KEYS"):
                    selection.selected_keys("line")

    def test_reject_empty_or_duplicated_catalog(self):
        for catalog in ((), ENTRIES[:1] * 2):
            with self.subTest(size=len(catalog)), patch.object(selection, "ENTRIES", catalog):
                with self.assertRaisesRegex(ValueError, "目录"):
                    selection.selected_keys()


if __name__ == "__main__":
    unittest.main(verbosity=2)
