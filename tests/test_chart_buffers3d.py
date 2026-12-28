# -*- coding: utf-8 -*-
"""三维跨后端着色器和数据修订范围。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.three.buffers import PROGRAMS, dirty, pack, shader
from InstructionX_UIKit.charts.three.geometry import Batch
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Buffers(unittest.TestCase):
    def test_programs(self):
        for kind, name in PROGRAMS.items():
            for stage in ("vert", "frag"):
                program = shader(name, stage)
                self.assertTrue(program.isValid())
                self.assertGreaterEqual(len(program.availableShaders()), 4)

    def test_delta(self):
        count = 100_000
        vertices = np.zeros((count, 1, 3), dtype=np.float64)
        vertices[:] = [1.e10, -2.e9, 10.]
        shift = vertices[0, 0].copy()
        batch = Batch("point", vertices, np.ones((count, 4)), np.arange(count), 6)
        original, colors = pack(batch, shift)
        vertices[7000:8024] += [.25, 1, 2]
        new, same = pack(batch, shift)
        self.assertEqual(dirty(colors, same), [])
        offsets, = dirty(original, new)
        self.assertEqual(offsets, (7000 * 12, 8024 * 12))
        self.assertEqual(offsets[1] - offsets[0], 12288)
        self.assertEqual(new[7000, 0], .25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
