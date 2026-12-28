# -*- coding: utf-8 -*-
"""核验视频信号横坐标、码值归属、三色密度与真实窗口迹线。"""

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

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent

from InstructionX_UIKit.components import VideoScopes
from InstructionX_UIKit.media import AnalysisKey, SignalRange, ScopeFrame
from InstructionX_UIKit.media._scope_trace import Trace
from _media_wait import until


def frame(y, rgb=None, *, columns=448, bins=256, limits=SignalRange(8, 0, 255)):
    h, w = y.shape
    key = AnalysisKey(("signal", 0, 1, 12, 0), (w, h), 0, 0, None, limits)
    return ScopeFrame.from_planes(key, y, rgb=rgb, columns=columns, bins=bins)


class TraceProjection(unittest.TestCase):
    def test_reordering_rows_cannot_change_reading(self):
        rng = np.random.default_rng(561)
        raw = rng.integers(0, 256, size=(61, 181, 4), dtype=np.uint8)
        normal = frame(raw[..., 0], raw[..., 1:])
        for shuffled in (raw[::-1], raw[rng.permutation(61)]):
            changed = frame(shuffled[..., 0], shuffled[..., 1:])
            for before, after in ((normal.waveform, changed.waveform), (normal.rgb, changed.rgb)):
                first = Trace.project(before, 256, 0, 255, 72, 163)
                other = Trace.project(after, 256, 0, 255, 72, 163)
                np.testing.assert_array_equal(first.counts, other.counts)
                self.assertEqual(first.texture(1.), other.texture(1.))

    def test_gray_stairs_and_color_bars(self):
        # 逐列的 RGB 条为白黄青绿品红红蓝黑。固定 BT.709 全幅 8 位亮度，不取被测代码生成期望值。
        y = np.tile(np.array([255, 237, 201, 182, 73, 54, 18, 0], np.uint8), (137, 1))
        rgb = np.tile(np.array([[255, 255, 255], [255, 255, 0], [0, 255, 255], [0, 255, 0],
                                [255, 0, 255], [255, 0, 0], [0, 0, 255], [0, 0, 0]], np.uint8),
                      (137, 1, 1))
        data = frame(y, rgb)
        for values, expected in ((data.waveform, y[0][None, ...]), (data.rgb, rgb[0].T)):
            plot = Trace.project(values, 256, 0, 255, 2048, 600)
            np.testing.assert_array_equal(plot.counts.argmax(axis=1), expected)
            self.assertEqual(plot.counts.max(), 137)
            self.assertEqual(np.count_nonzero(plot.counts), expected.size)

    def test_nondivisible_width_does_not_suppress_peaks(self):
        raw = np.zeros((511, 1536), np.uint8)
        raw[1, 907] = 247
        f = frame(raw, columns=1536)
        view = Trace.project(f.waveform, 256, 0, 255, 43, 81)
        self.assertEqual(int(view.counts.sum()), raw.size)
        index = int(907*43/1536)
        row = int(247*81/256)
        xx, yy, counts = view.hit((index+.5)/43, (row+.5)/81, 150, raw.shape[1], 256)
        self.assertLessEqual(xx[0], 907+150)
        self.assertGreater(xx[1], 907+150)
        self.assertLessEqual(yy[0], 247)
        self.assertGreater(yy[1], 247)
        self.assertEqual(counts, (1,))
        self.assertGreater(view.texture(1.).pixelColor(index, 80-row).alpha(), 0)

    def test_probe_nonuniform_source_and_vertical_intervals(self):
        raw = np.arange(37*31, dtype=np.uint16).reshape(37, 31) % 256
        f = frame(raw, columns=13, bins=89)
        t = Trace.project(f.waveform, 256, 0, 255, 7, 52)
        for i in range(7):
            for j in range(52):
                xx, yy, counts = t.hit((i+.5)/7, (j+.5)/52, 0, 31, 256)
                part = raw[:, xx[0]:xx[1]]
                self.assertEqual(counts[0], np.count_nonzero((part >= yy[0]) & (part < yy[1])))

    def test_rgb_shared_gain_preserves_unequal_peaks(self):
        data = np.zeros((3, 256, 3), dtype=np.uint32)
        data[:, 38, :] = [1, 2, 4]
        data[:, 0, :] = [299, 298, 296]
        data[1, 0, 0] = 0
        data[1, 1:231, 0] += 1
        data[1, 50:119, 0] += 1
        data[1, 38, 0] = 1
        data[1, 39, 0] += 1
        t = Trace.project(data, 256, 0, 255, 3, 256)
        im = t.texture(1)
        values = [im.pixelColor(i, 255-38).alpha() for i in range(9)]
        self.assertTrue(0 < values[0] < values[1] < values[2] < 255)
        self.assertEqual(values[3:6], values[:3])
        self.assertEqual(values[6:], values[:3])
        self.assertEqual(im.pixelColor(1, 255-49).alpha(), 0)

    def test_range_is_cut_and_never_clamped(self):
        y = np.array([[63, 64, 502, 940, 941]], np.uint16)
        f = frame(y, bins=1024, limits=SignalRange(10, 64, 940))
        t = Trace.project(f.waveform, 1024, 64, 940, 300, 877)
        self.assertEqual(int(t.counts.sum()), 3)
        self.assertEqual(list(np.nonzero(t.counts[0])[0]), [0, 438, 876])
        self.assertEqual(t.hit(.5, .5, 0, 5, 1024), ((2, 3), (502, 503), (1,)))

    def test_variation_in_sample_count_does_not_change_uniform_signal(self):
        y = np.tile(np.arange(256, dtype=np.uint8)[:, None], (1, 191))
        for n in (1, 2, 3):
            f = frame(np.tile(y, (n, 1)), columns=81)
            t = Trace.project(f.waveform, 256, 0, 255, 67, 75)
            value = t.strength(1.)
            np.testing.assert_allclose(value, np.full_like(value, value.flat[0]), rtol=1e-6)


class Monitor(unittest.TestCase):
    def test_grayscale_neutral_rgb_and_probe(self):
        v = VideoScopes()
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(837, 423)
        gray = np.full((600, 920), 128, dtype=np.uint8)
        f = frame(gray, np.repeat(gray[..., None], 3, axis=-1))
        v.set_scope_frame(f)
        v.set_mode("luma")
        v.show()
        plot = v.viewport()
        events = []
        v.probe_changed.connect(events.append)
        until(lambda: bool(plot.plots))
        for mode in ("scopeLuma", "scopeRGB"):
            until(lambda: bool(plot.plots) and plot.plots[0][0] == mode)
            _, area, trace, _, _ = plot.plots[0]
            if APP.platformName() == "windows":
                self.assertEqual(plot.render_stats()["backend"], "canvas")
                image = plot._canvas.grabFramebuffer()
            else:
                image = plot.grab().toImage()
            dpr = plot.devicePixelRatioF()
            for i in range(trace.counts.shape[0]):
                t = (.37+i)/trace.counts.shape[0]
                j = np.nonzero(trace.counts[i, :, 0])[0][0]
                y = (j+.5)/trace.counts.shape[1]
                pos = QPointF(area.left()+t*area.width(), area.bottom()-y*area.height())
                APP.sendEvent(plot, QMouseEvent(QEvent.MouseMove, pos, plot.mapToGlobal(pos),
                                               Qt.NoButton, Qt.NoButton, Qt.NoModifier))
                self.assertTrue(events[-1])
                self.assertGreater(events[-1]["count"], 0)
                self.assertIn("Y" if mode == "scopeLuma" else "RGB"[i], events[-1]["domain"])
                colors = [image.pixelColor(round(pos.x()*dpr), round(pos.y()*dpr)+k).getRgb()[:3]
                          for k in range(-3, 4)]
                rgb = max(colors, key=sum)
                self.assertGreater(max(rgb), 86)
                if mode == "scopeLuma":
                    self.assertLess(max(rgb)-min(rgb), 20)
                else:
                    self.assertEqual(np.argmax(rgb), i)
            v.set_mode("rgb")


if __name__ == "__main__":
    unittest.main(verbosity=2)
