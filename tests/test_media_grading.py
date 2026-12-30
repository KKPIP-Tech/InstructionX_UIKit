# -*- coding: utf-8 -*-
"""调色的工作域、无效表资源和原生像素核对。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from dataclasses import replace
import numpy as np
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import (ColorContext, ColorLut, ColorWheel, EditConflict, GradeLayer, GradePreview,
                                     GradeStack, LutPreset, TonePoint)

CTX = ColorContext("709", "709", "709", "linear", "linear", "full", calibrated=True)


def inverse():
    b, g, r = np.meshgrid(*([np.linspace(0, 1, 5)]*3), indexing="ij")
    return ColorLut(LutPreset("invert", "反向", "709", "709", 5), 1-np.stack((r, g, b), -1))


class Grade(unittest.TestCase):
    def test_linear_bypass(self):
        g = GradeStack((GradeLayer("g", exposure_ev=1),), 16)
        x = [.18]*3
        np.testing.assert_allclose(g.sample(x), [.36]*3)
        np.testing.assert_allclose(g.sample(x, bypass=True), x)
        self.assertEqual(g.layers[0].exposure_ev, 1)
        self.assertAlmostEqual(ColorWheel(.9, .8).amount, 1)
        self.assertEqual(GradeStack((GradeLayer("g", lut_id="lost"),)).unresolved(CTX), ("g",))

    def test_curves_and_lut(self):
        g = GradeLayer("g", points=(TonePoint("a", 0, 0), TonePoint("b", .5, .56),
                                    TonePoint("c", .7, .64), TonePoint("d", 1, 1)))
        with self.assertRaises(EditConflict) as problem:
            g.point("c", .5, .6)
        self.assertEqual(problem.exception.target, "c")
        self.assertAlmostEqual(g.curve(.5), .56)
        cube = inverse()
        with self.assertRaises(EditConflict):
            ColorLut(cube.preset, cube.values[:-1])
        np.testing.assert_allclose(cube.sample([.2, .4, .65]), [.8, .6, .35])
        with self.assertRaises(ValueError):
            cube.values.setflags(write=True)
        ramp = ColorLut(LutPreset("ramp", "反转", "709", "709", 2, 1), [[1]*3, [0]*3])
        np.testing.assert_allclose(ramp.sample([.2, .4, .65]), [.8, .6, .35])

    def test_framebuffer(self):
        viewer = VideoViewer(controls=False)
        self.addCleanup(viewer.close)
        viewer.resize(600, 340)
        image = QImage(64, 36, QImage.Format_RGBA8888)
        image.fill(QColor(46, 57, 51))
        viewer.set_frame(image)
        viewer.set_grade_preview(GradePreview(GradeStack((GradeLayer("g"),)), CTX))
        viewer.show()
        real = APP.platformName() not in ("offscreen", "minimal")
        surface = viewer._picture.surface

        def verify(g, bypass=False, context=CTX):
            preview = GradePreview(g, context, bypass=bypass)
            viewer.set_grade_preview(preview)
            for _ in range(250):
                QTest.qWait(12)
                if viewer._ready():
                    break
            self.assertTrue(viewer._ready(), viewer.render_stats())
            if real:
                self.assertEqual(viewer.render_stats()["backend"], "rhi", viewer.render_stats())
            img = surface.grabFramebuffer() if real else surface.grab().toImage()
            actual = img.pixelColor(img.width()//2, img.height()//2).getRgb()
            expected = preview.raster(image).pixelColor(8, 8).getRgb()
            self.assertLessEqual(max(abs(a-b) for a, b in zip(actual, expected)), 2, (actual, expected))
            return actual

        g = GradeLayer("g", exposure_ev=1.)
        self.assertEqual(verify(GradeStack((g,)))[:3], (92, 114, 102))
        self.assertEqual(verify(GradeStack((g,)), True)[:3], (46, 57, 51))
        warm = g.wheel(1, ColorWheel(.4, -.35, .05))
        verify(GradeStack((warm,)))
        if real:
            self.assertEqual(viewer.render_stats()["uploads"], 1)
            self.assertEqual(viewer.render_stats()["atlas_uploads"], 1)
        layer = GradeLayer("next", lut=inverse(), lut_mix=.67)
        verify(GradeStack((warm, layer)))
        verify(GradeStack((g, layer)), context=replace(CTX, transfer="srgb", display_transfer="srgb"))
        self.assertEqual(image.pixelColor(0, 0).getRgb()[:3], (46, 57, 51))



if __name__ == "__main__":
    unittest.main(verbosity=2)
