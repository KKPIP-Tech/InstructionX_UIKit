# -*- coding: utf-8 -*-
"""逐行核对中英文图鉴、链接、样例状态和导出像素。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import inspect
import re
import tempfile
from contextlib import redirect_stdout
from io import StringIO

from PySide6.QtGui import QImage
from demo.chart_lab.atlas.browse import TOPICS
from demo.chart_lab.atlas.catalog import resolve
from demo.chart_lab.atlas.features.registry import options

GUIDES = tuple(ROOT / "docs" / f for f in ("CHARTS.md", "CHARTS.en.md"))

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ChartGuides(unittest.TestCase):
    def test_atlas(self):
        expected = [n for topic in TOPICS for n in topic.numbers]
        self.assertEqual(sorted(expected), list(range(1, 121)))
        sets = []
        for path in GUIDES:
            s = path.read_text("utf8")
            self.assertEqual(len(re.findall(r"^### .+\n\n\| ", s, re.M)), len(TOPICS))
            rows = [line.split(" | ") for line in s.splitlines() if re.match(r"\| \[\d", line)]
            self.assertEqual(len(rows), len(expected))
            parts = []
            for row, n in zip(rows, expected, strict=True):
                self.assertEqual(len(row), 5)
                e = resolve(n)
                code, first = inspect.getsourcelines(e.source)
                file = Path(inspect.getfile(e.source)).relative_to(ROOT).as_posix()
                self.assertTrue(row[0].startswith(f"| [{n:03d} "))
                self.assertTrue(row[0].endswith(f"](../{file}#L{first})"), row[0])
                self.assertTrue(any(f"def {e.key}(" in line for line in code))
                self.assertEqual(row[1].strip("`"), e.key)
                link = re.match(r"\[(\d+) (?:项|controls)\]\((\.\./demo/chart_lab/atlas/features/\w+\.py)#L(\d+)\)", row[-1])
                self.assertIsNotNone(link, row[-1])
                count, filename, lineno = link.groups()
                self.assertEqual(int(count), len(options(e)), e.key)
                target = (path.parent / filename).read_text("utf8").splitlines()
                self.assertTrue(target[int(lineno) - 1].startswith(f"def {e.key}("), row[-1])
                fields = re.findall(r"`([^`]+)`", row[-1])
                self.assertEqual(fields, e.styles.split("、"), e.key)
                parts.append((row[1], row[2], fields, filename, lineno))
            sets.append(parts)
            for ref in re.findall(r"\]\(([^)]+)\)", s):
                if not ref.startswith("#"):
                    self.assertTrue((path.parent / ref.split("#")[0]).is_file(), ref)
        self.assertEqual(*sets)

    def test_snippets(self):
        fence = "```"
        for path in GUIDES:
            with self.subTest(language=path.name), tempfile.TemporaryDirectory() as work:
                code = re.findall(fence + "python\n(.*?)\n" + fence, path.read_text("utf8"), re.S)
                self.assertEqual(len(code), 9)
                env = {"__name__": "__main__"}
                try:
                    for index, part in enumerate(code):
                        part = part.replace("sys.exit(app.exec())", "app.processEvents()")
                        for file in ("trend.png", "surface.png"):
                            part = part.replace('"'+file+'"', repr(str(Path(work) / file)))
                        with redirect_stdout(StringIO()):
                            exec(compile(part, f"{path.name}#{index}", "exec"), env)
                        APP.processEvents()
                    self.assertEqual(len(env["chart"].capabilities()["series"]), 53)
                    self.assertEqual(len(env["space"].capabilities()["series"]), 14)
                    self.assertTrue(env["accepted"])
                    self.assertEqual(env["feed"].status()["last"], 11)
                    self.assertEqual(env["snapshot"]["series"][0]["data"][-1], [3, 10])
                    self.assertEqual(env["chart"].export_data(series="Band")["series"][0]["data"][-1], [3, 4, 11])
                    self.assertAlmostEqual(env["plane"].probe(.5, 0., series="T")["value"], .25)
                    for file in ("trend.png", "surface.png"):
                        img = QImage(str(Path(work) / file))
                        self.assertFalse(img.isNull())
                        colors = {img.pixel(x, y) for y in range(0, img.height(), 5)
                                  for x in range(0, img.width(), 5)}
                        self.assertGreater(len(colors), 16)
                finally:
                    if "feed" in env:
                        env["feed"].close()
                    for w in APP.topLevelWidgets():
                        if not w.isWindow():
                            continue
                        w.close()
                        w.deleteLater()
                    env.clear()
                    APP.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
