# -*- coding: utf-8 -*-
"""三维原生设备实测。无图形后端时只验证缓冲布局。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt, QRectF
from PySide6.QtWidgets import QWidget
from PySide6.QtTest import QTest
import numpy as np
from InstructionX_UIKit.charts.three.camera import ChartCamera, Projection
from InstructionX_UIKit.charts.three.device import Surface
from InstructionX_UIKit.charts.three.geometry import Batch
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Host(QWidget):
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(640, 400)
        self.camera = ChartCamera(self)
        self.camera.align("-Y")
        self._geometry_version = 1
        self.layer = Surface(self)
        self.layer.setGeometry(self.rect())
        self.a = np.zeros((100_000, 1, 3))
        self.a[:] = [.25, .1, .25]
        self.data = self._batches()

    def _batches(self):
        triangle = Batch("triangle", np.array([[[-1, 0, -.5], [1, 0, -.5], [0, 0, 1]]]),
                         np.array([[0., 0., 1., 1.]]), np.arange(1))
        point = Batch("point", self.a.copy(), np.tile([1., 0., 0., 1.], (len(self.a), 1)),
                      np.arange(len(self.a)), 2.)
        segment = Batch("line", np.array([[[-.7, -.5, 0], [.7, -.5, 0]]]),
                        np.array([[0., 1., 0., 1.]]), np.arange(1), 8)
        return [triangle, point, segment]

    def _draw_batches(self):
        return enumerate(self.data)

    def projection(self):
        return Projection(self.camera.pose, QRectF(self.rect()), [[-1]*3, [1]*3])


class Device(unittest.TestCase):
    @unittest.skipIf(APP.platformName() in ("minimal", "offscreen"), "无真实 QRhi 输出")
    def test_device(self):
        win = Host()
        self.addCleanup(win.close)
        win.show()
        QTest.qWait(150)
        layer = win.layer
        image = layer.grabFramebuffer()
        self.assertIsNone(layer.error)
        self.assertFalse(image.isNull())
        self.assertTrue(layer.stats["frames"])
        print(layer.stats)
        color = image.pixelColor(image.width()//2, image.height()//2)
        self.assertGreater(color.green(), 220, color)
        center = win.projection().project([0, 0, .25])
        blue = image.pixelColor(int(center[0]*image.width()/640), int(center[1]*image.height()/400))
        self.assertGreater(blue.blue(), 200, blue)
        total = layer.stats["geometryBytes"]
        win.camera.switch_projection()
        layer.grabFramebuffer()
        self.assertEqual(layer.stats["geometryBytes"], total)
        win.a[50:1074] += .125
        win.data = win._batches()
        layer.grabFramebuffer()
        self.assertIsNone(layer.error)
        self.assertEqual(layer.stats["geometryBytes"]-total, 12288)
        generation = layer.stats["generation"]
        layer.releaseResources()
        layer.initialize(None)
        layer.grabFramebuffer()
        self.assertIsNone(layer.error)
        self.assertGreater(layer.stats["generation"], generation)
        self.assertGreater(layer.stats["geometryBytes"], total + 12288)


if __name__ == "__main__":
    unittest.main(verbosity=2)
