# -*- coding: utf-8 -*-
"""用正确记录与局部损坏的对照验证图表补测是否完整。"""

import json
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QImage

from tests import _chart_evidence as evidence


class ChartEvidence(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.line = next(e for e in evidence.ENTRIES if e.key == "line")
        self.bode = next(e for e in evidence.ENTRIES if e.key == "bode")

    def test_entire_catalog(self):
        charts = len(evidence.ENTRIES)
        for kind in ("atlas", "controls"):
            self.assertEqual(len(evidence.expected(kind)), 2 * charts)
        for kind in ("gallery", "hover"):
            self.assertEqual(len(evidence.expected(kind)), 2 * (charts + 3))
        self.assertEqual(len(evidence.expected("recovery")), charts + 3)
        self.assertIn(("line", "dark", 1), evidence.expected("gradients"))
        self.assertEqual(len(evidence.expected("motion")), 2 * len(evidence.MOTION))

    def write(self, kind, records):
        target = self.folder / (kind + ".jsonl")
        target.write_text("".join(json.dumps(item) + "\n" for item in records), encoding="utf8")

    def test_hidden_or_repeated_panel(self):
        self.enterContext(patch.object(evidence, "ENTRIES", (self.line, self.bode)))
        required = [("line", 0, 93), ("bode", 0, 61), ("bode", 1, 0)]
        rows = [dict(key=key, panel=i, mode=mode, ink=ink, size=[360, 200])
                for mode in ("light", "dark") for key, i, ink in required]
        self.write("gallery", rows)
        self.assertEqual(evidence.audit_chart("chart_gallery_native", self.folder), 6)
        for bad in ([], rows[:-1], rows[:-1] + [rows[0]], rows + [rows[1]],
                    rows[:-1] + [dict(rows[-1], ink=99)], rows[:-1] + [dict(rows[-1], panel=2)]):
            with self.subTest(rows=len(bad)), self.assertRaises(ValueError):
                self.write("gallery", bad)
                evidence.audit_chart("chart_gallery_native", self.folder)

    def test_missing_swapped_and_broken_images(self):
        self.enterContext(patch.object(evidence, "ENTRIES", (self.line,)))
        rows = [dict(key="line", mode=m, panel=0, samples=[{}], pixels=[dict(ink=18, error=1)],
                     ok=True, file=f"hover-{self.line.number:03d}-line-{m}.png") for m in ("light", "dark")]
        self.write("hover", rows)

        def check():
            return evidence.audit_chart("chart_atlas_hover", self.folder)

        with self.assertRaisesRegex(ValueError, "截图"):
            check()
        image = QImage(32, 32, QImage.Format_RGBA8888)
        image.fill(0)
        with self.assertRaisesRegex(ValueError, "可见图形"):
            evidence.image_record(image)
        image.fill(0xff000000)
        with self.assertRaisesRegex(ValueError, "可见图形"):
            evidence.image_record(image)
        for i, row in enumerate(rows):
            image.setPixel(i + 2, 3, 0xffffffff)
            row.update(evidence.image_record(image))
            self.assertTrue(image.save(str(self.folder / row["file"])))
        self.write("hover", rows)
        self.assertEqual(check(), 2)
        first, second = [self.folder / row["file"] for row in rows]
        original = first.read_bytes()
        first.write_bytes(second.read_bytes())
        with self.assertRaisesRegex(ValueError, "截图与实际"):
            check()
        self.write("hover", [dict(rows[0], rgba_sha256=rows[1]["rgba_sha256"]), rows[1]])
        with self.assertRaisesRegex(ValueError, "复用"):
            check()
        first.write_bytes(original)
        for change in (dict(file=rows[1]["file"]), dict(ok=False), dict(samples=[]), dict(size=[4, 4]),
                       dict(pixels=[]), dict(pixels=[dict(ink=0)]), dict(pixels=[dict(ink=24, error=12)])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.write("hover", [dict(rows[0], **change), rows[1]])
                check()
        self.write("hover", rows)
        (self.folder / rows[1]["file"]).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "截图"):
            check()


if __name__ == "__main__":
    unittest.main(verbosity=2)
