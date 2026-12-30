# -*- coding: utf-8 -*-
"""轨迹长度、缺口与透视重心及反转遮挡。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import QPointF, QRectF
from InstructionX_UIKit.charts.three.camera import ChartCamera, Pose, Projection
from InstructionX_UIKit.charts.three.geometry import Batch, build_object
from InstructionX_UIKit.charts.three.picking import pick, pick_batch
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Picking(unittest.TestCase):
    def test_lengths(self):
        route = [[0, 0, 0], [3, 4, 0]]
        item = dict(type="line3D", data=route)
        self.assertEqual(build_object(0, item, ["blue"]).meta["length"], 5)
        route.append([3, 4, 2])
        self.assertEqual(build_object(0, item, ["blue"]).meta["length"], 7)
        route.extend([None, [8, 8, 1], [8, 8, 2]])
        obj = build_object(0, item, ["blue"])
        self.assertEqual(obj.meta["length"], 8)
        self.assertEqual(obj.batches[0].ids.tolist(), [0, 1, 4])

    def test_nearest(self):
        obj = build_object(0, dict(type="scatter3D",
                           data={"vertices": [[0, 1, 0], [0, -1, 0]], "ids": ["b", "a"]}), ["blue"])
        cam = ChartCamera()
        for face, expected in (("-Y", "a"), ("+Y", "b")):
            cam.align(face, flip=False)
            pr = Projection(cam.pose, QRectF(0, 0, 800, 480), [[-1]*3, [1]*3])
            self.assertEqual(pick([obj], pr, QPointF(400, 240), {})["id"], expected)

    def test_perspective(self):
        vertices = np.asarray([[[-1, -1, -1], [1, 0, 0], [-.5, 1, 1]]], float)
        batch = Batch("triangle", vertices, np.ones((1, 4)), np.arange(1),
                      values=np.array([[0, 25, 50]]))
        for mode in ("orthographic", "perspective"):
            pr = Projection(Pose(projection=mode), QRectF(0, 0, 720, 450), [[-1]*3, [1]*3])
            pixel = pr.project(vertices.mean(axis=1)[0])
            info = pick_batch(batch, pr, QPointF(*pixel[:2]))
            np.testing.assert_allclose(info["weights"], [1/3]*3, atol=1.e-10)
            self.assertAlmostEqual(info["value"], 25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
