# -*- coding: utf-8 -*-
"""检查 60 Hz 播放档的相邻样本能绘出不同内容，软件参考图不计为实显帧率。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.player import Player
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Changed(unittest.TestCase):
    def test_fractional_motion(self):
        for key in ["waterfall","volumeProfile","pictorialBar","pareto","population","grid","markPoint","markLine"]:
            with self.subTest(key=key):
                p = Player(key)
                w = p.widget
                try:
                    w.resize(720,432)
                    w._layout_all()
                    previous = None
                    for _ in range(31):
                        self.assertTrue(p.play(1/60))
                        im = w.export_image()
                        self.assertFalse(im.isNull())
                        if previous is not None:
                            self.assertNotEqual(previous,im,key)
                        previous = im
                    self.assertTrue(p.advance(local=True,steps=6))
                    self.assertTrue(p.reconnect())
                finally:
                    w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
