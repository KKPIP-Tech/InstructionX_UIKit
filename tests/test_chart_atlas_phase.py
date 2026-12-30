# -*- coding: utf-8 -*-
"""检查不同更新率的时间相位、样本版本与离散索引。"""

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
from demo.chart_lab.atlas.player import Player
from shiboken6 import delete
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Phase(unittest.TestCase):
    def test_rates(self):
        a,b = Player("line3D"),Player("line3D")
        self.addCleanup(a.widget.close)
        self.addCleanup(b.widget.close)
        for p,fps in ((a,30),(b,60)):
            for _ in range(fps):
                self.assertTrue(p.play(1./fps))
            self.assertAlmostEqual(p.number,4.)
            self.assertEqual(p.sequence,fps)
        np.testing.assert_allclose(a.widget.option()["series"][0]["data"],
                                   b.widget.option()["series"][0]["data"],atol=1.e-12)
        for bad in (float("inf"),float("nan"),0.,-.5):
            with self.assertRaises(ValueError):
                a.play(bad)

    def test_mixed_actions(self):
        for e in ENTRIES:
            p=Player(e)
            with self.subTest(key=e.key):
                try:
                    for dt in (1/60,1/30,.17,.49,.9):
                        self.assertTrue(p.play(dt))
                    self.assertTrue(p.advance(local=True,steps=6))
                    self.assertTrue(p.reconnect())
                    self.assertTrue(p.play(.032))
                    self.assertEqual((p.sequence,p.generation),(2,2))
                finally:
                    delete(p.widget)

    def test_discrete_ids(self):
        for key in ("tree","effectScatter","lines"):
            p = Player(key)
            try:
                before,after = [p.source(f)["series"][0]["data"] for f in (0,.5)]
                self.assertNotEqual(before,after)
                if key=="tree":
                    def leaves(root):
                        return [(leaf["id"],leaf["name"]) for branch in root[0]["children"]
                                for leaf in branch["children"]]
                    self.assertEqual(leaves(before),leaves(after))
                else:
                    field = "value" if key=="effectScatter" else "coords"
                    self.assertEqual([(d["id"],d[field]) for d in before],
                                     [(d["id"],d[field]) for d in after])
                    self.assertIsNone(p.widget.series_renderers[0]._timer)
                p.widget.resize(700,440)
                p.widget._layout_all()
                images = set()
                for _ in range(30):
                    self.assertTrue(p.play(1/60))
                    image = p.widget.export_image()
                    images.add(hash(bytes(image.constBits())))
                self.assertEqual(len(images),30,key)
            finally:
                delete(p.widget)
        for key,attr in (("streamtube3D","fieldRevision"),("streamline3D","fieldRevision"),("deformation3D","step")):
            p=Player(key)
            try:
                self.assertTrue(p.play(1/60))
                first=p.widget.option()["series"][0]["data"][attr]
                self.assertIs(type(first),int)
                self.assertTrue(p.play(1/60))
                self.assertGreater(p.widget.option()["series"][0]["data"][attr],first)
            finally:
                delete(p.widget)


if __name__ == "__main__":
    unittest.main(verbosity=2)
