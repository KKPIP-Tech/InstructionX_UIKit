# -*- coding: utf-8 -*-
"""等值线的预算上界、分块交界和双精度阈值。"""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from InstructionX_UIKit.charts import core, isolines
from InstructionX_UIKit.charts.field_data import Field


def crossing_count(field, levels):
    a, m = field.values.astype(float), field.valid
    valid = m[1:, 1:] & m[1:, :-1] & m[:-1, 1:] & m[:-1, :-1]
    total = 0
    for level in levels:
        z = a >= level
        corners = (z[1:, :-1], z[1:, 1:], z[:-1, 1:], z[:-1, :-1])
        for first, second in zip(corners, corners[1:] + corners[:1]):
            total += np.count_nonzero(valid & (first != second))
    return int(total)


class Bounds(unittest.TestCase):
    def test_between_values(self):
        threshold = np.nextafter(.5, 1.)
        a = np.array([[.5, 1.], [.5, 1.]], np.float32)
        for left in (True, False):
            f = Field.read(a if left else a[:, ::-1])
            line, = isolines.Contours().extract(f, [threshold])[threshold]
            offset = (threshold-.5)*2
            np.testing.assert_array_equal(line[:, 0], offset if left else 1.-offset)
            np.testing.assert_array_equal(sorted(line[:, 1]), [0., 1.])
        self.assertEqual(isolines.Contours().extract(Field.read(a), [.5])[.5], [])

    def test_bound(self):
        rng = np.random.default_rng(8146)
        levels = np.array([-1., -.5, 0., .5, np.nextafter(.5, 1.), 1., 2.])
        for h, w in ((32, 32), (33, 63), (95, 96), (129, 131), (185, 134)):
            m = rng.random((h, w)) < .08
            for dt in (np.float32, np.float64, np.int16):
                a = rng.integers(-2, 3, (h, w)).astype(dt)
                if dt != np.int16:
                    a *= .5
                checker = (np.indices(a.shape).sum(axis=0)%2).astype(dt)
                edge = np.zeros_like(a)
                edge[::32, ::32] = 2
                for values in (a, checker, edge):
                    self.verify(values, levels, m)
        edge = edge.astype(float)
        edge[0, 0] = np.nan
        self.assertIsNone(isolines._tile_bound(edge, levels))
        self.verify(edge, levels, m)

    def verify(self, a, levels, mask):
        f = Field.read(dict(values=a, mask=mask))
        size = crossing_count(f, levels)
        bound = isolines._tile_bound(a, levels)
        if bound is not None:
            self.assertGreaterEqual(bound, size)
        with patch.object(core, "_MAX_GEOMETRY_POINTS", size):
            isolines.check_size(f, levels)
        if size:
            with patch.object(core, "_MAX_GEOMETRY_POINTS", size-1):
                with self.assertRaisesRegex(ValueError, "几何预算"):
                    isolines.check_size(f, levels)

    def test_skip_count(self):
        x = np.linspace(-1., 1., 512)
        f = Field.read((x[None, :]**2 + x[:, None]**2).astype(np.float32))
        levels = np.linspace(0., 2., 7)
        with patch.object(np, "count_nonzero", side_effect=AssertionError):
            isolines.check_size(f, levels)


if __name__ == "__main__":
    unittest.main(verbosity=2)
