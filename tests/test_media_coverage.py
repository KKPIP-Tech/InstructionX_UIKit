# -*- coding: utf-8 -*-
"""分区覆盖更新必须等价于源像素整图校对，含邻接曲线、反选和顺序变化。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from dataclasses import replace
from math import sin, cos, tau
import numpy as np

from InstructionX_UIKit.media import MediaMask, MaskNode, mask_coverage
from InstructionX_UIKit.media._mask_pixels import Coverage


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.cache = Coverage()
        self.size = (453, 267)
        self.pixels = np.zeros(self.size[::-1], np.uint8)

    def verify(self, *masks):
        patch = self.cache.update(masks, self.size)
        if patch:
            x, y, w, h = patch.area.getRect()
            data = np.frombuffer(patch.pixels, np.uint8).reshape(h, w)
            self.pixels[y:y+h, x:x+w] = data
        ref = np.rint(mask_coverage(masks, self.size)*255)
        np.testing.assert_allclose(self.pixels, ref, rtol=0, atol=1)
        self.assertIsNone(self.cache.update(masks, self.size))
        return patch

    def test_moving_handles(self):
        ns = [MaskNode((180+130*cos(tau*i/128), 125+94*sin(tau*i/128))) for i in range(128)]
        for feather in (12, 0):
            path = MediaMask(ns, feather_px=feather)
            b = MediaMask.shape("rectangle", (195, 76), (370, 251), opacity=.65)
            self.verify(path, b)
            for i in (0, 1, 127, 38, 73, 95):
                node = path.nodes[i]
                x, y = node.point
                node = replace(node, point=(x+30, y-24), incoming=(21, 16), outgoing=(-18, -23))
                path = path.with_node(i, node)
                patch = self.verify(path, b)
                self.assertLess(len(patch.pixels), self.pixels.size//5)

    def test_order_and_compound(self):
        a = MediaMask.shape("ellipse", (-3, -12), (250, 210), opacity=.9, feather_px=7)
        b = MediaMask.shape("rectangle", (132, 52), (459, 214), opacity=.7, feather_px=10)
        c = MediaMask.shape("ellipse", (303, 90), (387, 196), opacity=.75, expand_px=-4)
        for mode in ("subtract", "intersect", "add"):
            for inv in (False, True):
                m = replace(b, inverted=inv, combine=mode)
                self.verify(a, m, c)
                self.verify(a, replace(m, opacity=.28), c)
                self.verify(a, m, replace(c, expand_px=2))
                self.verify(m, a)
                self.verify(c, m, a)
                self.verify(c, m, replace(a, feather_px=8, inverted=True))
        self.verify(replace(a, closed=False))
        self.verify()

    def test_resize_and_wholly_outside(self):
        a = MediaMask.shape("rectangle", (480, 14), (532, 242), inverted=True)
        self.verify(a)
        self.size = (523, 296)
        self.pixels = np.zeros(self.size[::-1], np.uint8)
        self.verify(a)
        b = replace(a, inverted=False)
        self.verify(a, b)
        self.verify(b)



if __name__ == "__main__":
    unittest.main(verbosity=2)
