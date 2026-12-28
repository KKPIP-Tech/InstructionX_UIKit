# -*- coding: utf-8 -*-
"""独立检验三维转盘、光心、六向和标准裁剪矩阵。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from math import sin, cos, radians
from itertools import product
from PySide6.QtCore import QPointF, QRectF, QSize
assert "InstructionX_UIKit.charts.three" not in sys.modules
from InstructionX_UIKit.charts.three.camera import ChartCamera, Projection, Gesture, FACES, Pose, opposite
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class CameraTest(unittest.TestCase):
    def test_reference(self):
        for projection in ("orthographic", "perspective"):
            for yaw, tilt in ((.63, .43), (1.4, 1.6), (-2.1, -1.7), (0, 0)):
                pos = Pose(yaw, tilt, 1.35, (.1, -.27, .35), projection)
                pr = Projection(pos, QRectF(0, 0, 480, 260), [[-1]*3, [1]*3],
                                scale=[1, 1, .77], reference=(201, 130, 74))
                ca, sa, ce, se = cos(yaw), sin(yaw), cos(tilt), sin(tilt)
                A, B = 74 * pos.zoom, 74 * pos.zoom * .77
                x, y, z = pos.pivot
                depth = A*ce*(sa*x-ca*y) + B*se*z
                p = 0 if projection == "orthographic" else 1/max(5.2*A, (1.92*A-depth)/.75)
                for a, b, c in product((-1., .4), repeat=3):
                    u, v, h = a-x, b-y, c-z
                    d = A*ce*(sa*u-ca*v) + B*se*h
                    expect = [201+A*(ca*u+sa*v)/(1-p*d),
                              130+(A*se*(sa*u-ca*v)-B*ce*h)/(1-p*d)]
                    pixel = pr.project([a, b, c])
                    np.testing.assert_allclose(pixel[:2], expect, atol=1e-10)
                    np.testing.assert_allclose(pr.unproject(*pixel), [a, b, c], atol=1e-10)

    def test_poses(self):
        cam = ChartCamera()
        for face in FACES:
            cam.align(face, flip=False)
            self.assertEqual(cam.pose.face(), face)
            cam.align(face)
            self.assertEqual(cam.pose.face(), opposite(face))
        cam.set_camera({"tilt": radians(88), "yaw": 0})
        gesture = Gesture(cam.pose, QPointF())
        gesture.drag(cam, QPointF(4, 11))
        gesture.drag(cam, QPointF(12, 30))
        self.assertAlmostEqual(cam.pose.yaw, radians(-4.8))
        self.assertAlmostEqual(cam.pose.tilt, radians(100))
        start = cam.pose
        Gesture(start, QPointF()).drag(cam, QPointF(10, 0))
        self.assertAlmostEqual(cam.pose.yaw, start.yaw + radians(4))
        gesture.cancel(cam)
        self.assertEqual(cam.pose, gesture.pose)
        cam.switch_projection()
        cam.reset()
        self.assertEqual(cam.pose, Pose(projection="perspective"))

    def test_matrix_and_pan(self):
        origin = np.asarray((1.e8, -3.e6, .3))
        for mode in ("perspective", "orthographic"):
            cam = ChartCamera()
            cam.set_camera({"projection": mode, "pivot": [.5, .35, .2]})
            size = QSize(750, 510)
            bounds = [origin-2, origin+2]
            plot = QRectF(40, 21, 523, 438)
            q = Projection(cam.pose, plot, bounds)
            m = q.matrix(size, origin)
            clip = m @ np.array([1., .25, .5, 1.])
            expected = q.project(origin + [1., .25, .5])
            np.testing.assert_allclose((clip[:2]/clip[3]*[1, -1]+1)*[375,255],
                                       expected[:2], atol=1.e-6)
            gesture = Gesture(cam.pose, QPointF(), "pan", q)
            gesture.drag(cam, QPointF(30, 40))
            after = Projection(cam.pose, plot, bounds)
            np.testing.assert_allclose(after.project(q.pivot)[:2], q.center+[30, 40], atol=2e-6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
