# -*- coding: utf-8 -*-
"""真实 QRhi 纹理的借用、两平面复制、恢复和离屏凭证。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


from contextlib import contextmanager, nullcontext
from dataclasses import replace
from PySide6.QtGui import QRhiTexture
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame, NV12, VideoTexture, ComparisonFrame
from _media_wait import until

REAL = APP.platformName() not in ("offscreen", "minimal")


def picture(value=72):
    image = QImage(144, 80, QImage.Format_RGBA8888)
    image.fill(QColor(value, 147, 220))
    return image


class Host:
    def __init__(self):
        self.entries = self.exits = 0
        self.images = [picture()]
        self.formats = [QRhiTexture.Format.RGBA8]
        self.flags = QRhiTexture.Flag.UsedAsTransferSource

    @contextmanager
    def borrow(self, device, commands):
        self.entries += 1
        resources = []
        try:
            for image, fmt in zip(self.images, self.formats):
                t = device.newTexture(fmt, image.size(), 1, self.flags)
                if not t.create():
                    raise RuntimeError("没有创建测试源纹理")
                resources.append(t)
                batch = device.nextResourceUpdateBatch()
                batch.uploadTexture(t, image)
                commands.resourceUpdate(batch)
            yield resources[0] if len(resources) == 1 else tuple(resources)
        finally:
            self.exits += 1
            for t in resources:
                t.deleteLater()


class Texture(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.host = Host()
        self.calls, self.drawn = [], []
        self.v = v = VideoViewer(controls=False)
        self.addCleanup(dispose, v)
        passive(v)
        v.resize(640, 420)
        v.texture_requested.connect(lambda *a: self.calls.append(a))
        v.frame_drawn.connect(self.drawn.append)
        v.show()

    def pixel(self, x=.5, y=.5):
        v = self.v
        if v.render_stats()["backend"] == "rhi":
            img = v._picture.surface.grabFramebuffer().copy()
        else:
            img = v._picture.surface.grab().toImage()
        return img.pixelColor(round(x*img.width()), round(y*img.height()))

    def check_rgb(self, target, x=.5):
        pixel = self.pixel(x)
        for a, b in zip(pixel.getRgb()[:3], target.getRgb()[:3]):
            self.assertLessEqual(abs(a-b), 2, (pixel, target, self.v.render_stats()))

    def test_contract(self):
        h = self.host
        for args in ((0, 80, h.borrow), (144, 80, None), (144, 80, h.borrow, "bgra"),
                     (145, 80, h.borrow, "nv12"), (144, 80, h.borrow, "nv12", False, "unknown")):
            with self.assertRaises(ValueError):
                VideoTexture(*args)
        with self.assertRaises(ValueError):
            VideoTexture(142, 80, h.borrow, fallback=picture())
        frame = NV12(144, 80, bytes(144*80), bytes(144*40))
        with self.assertRaises(ValueError):
            VideoTexture(144, 80, h.borrow, "nv12", limited=False, fallback=frame)
        with self.assertRaises(ValueError):
            VideoTexture(144, 80, h.borrow, "nv12", fallback=picture())

    def test_copy(self):
        h, v = self.host, self.v
        backup = picture(181)
        tex = VideoTexture(144, 80, h.borrow, fallback=backup)
        backup.fill(Qt.transparent)
        self.assertTrue(v.set_frame(tex, source_id="clip", frame_id=9))
        until(lambda: self.drawn, 10)
        self.assertEqual(v.displayed_frame.frame_id, 9)
        self.check_rgb(picture(72 if REAL else 181).pixelColor(0, 0))
        v.set_view(zoom=1.1)
        v.resize(681, 417)
        until(lambda: (hit := v.map_to_source((320, 210))) is not None
              and hit.view_revision == v.view_revision and v.viewport().width() == 681)
        self.check_rgb(picture(72 if REAL else 181).pixelColor(0, 0))
        self.assertEqual((h.entries, h.exits), (1, 1) if REAL else (0, 0))
        self.assertEqual(self.calls, [])
        if REAL:
            s = v.render_stats()
            self.assertEqual((s["texture_copies"], s["uploads"], s["texture_fallbacks"]), (1, 0, 0), s)
        self.assertEqual(v.displayed_frame.source_size, (144, 80))

    def test_missing(self):
        v = self.v
        v.set_frame(picture(), frame_id=40)
        until(lambda: self.drawn)
        f = MediaFrame(VideoTexture(144, 80, lambda *_: None), frame_id=41)
        v.set_frame(f)
        until(lambda: self.calls)
        self.assertEqual(self.calls, [("A", f, "unavailable" if REAL else "raster")])
        self.assertIsNone(v.displayed_frame)
        self.assertIsNone(v.map_to_source((320, 210)))
        self.assertTrue(v._message())
        v.resize(701, 421)
        until(lambda: v.viewport().width() == 701)
        # 缺图后的再次绘制不得发起重复请求。
        v._picture.surface.update()
        QTest.qWait(90)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(any(x is f for x in self.drawn))
        self.assertFalse(v.supply_texture("A", replace(f), picture(1)))
        self.assertFalse(v.supply_texture("B", f, picture(1)))
        self.assertTrue(v.supply_texture("A", f, picture(88)))
        self.assertFalse(v.supply_texture("A", f, picture(1)))
        until(lambda: v.displayed_frame and v.displayed_frame.frame_id == 41)
        self.assertEqual(v.render_stats()["unavailable"], ())
        self.assertFalse(v._message())
        self.check_rgb(picture(88).pixelColor(0, 0))

    @unittest.skipUnless(REAL, "需真实 QRhi")
    def test_nv12(self):
        h, v = self.host, self.v
        y = QImage(144, 80, QImage.Format_Grayscale8)
        uv = QImage(72, 40, QImage.Format_Grayscale16)
        y.bits()[:] = bytes([93])*y.sizeInBytes()
        uv.bits()[:] = bytes([102, 127])*(uv.sizeInBytes()//2)
        h.images = [y, uv]
        h.formats = [QRhiTexture.Format.R8, QRhiTexture.Format.RG8]
        texture = VideoTexture(144, 80, h.borrow, "nv12", matrix="bt601")
        v.set_frame(texture, frame_id=3)
        until(lambda: self.drawn or self.calls)
        expected = NV12.from_images(y, uv, matrix="bt601").to_image()
        self.check_rgb(expected.pixelColor(0, 0))
        self.assertEqual((h.entries, h.exits), (1, 1))
        self.assertEqual(v.render_stats()["texture_copies"], 2)
        self.assertEqual(v.render_stats()["uploads"], 0)
        v.set_frame(VideoTexture(144, 80, h.borrow, "nv12", limited=False), frame_id=4)
        until(lambda: len(self.drawn) >= 2)
        self.check_rgb(NV12.from_images(y, uv, limited=False).to_image().pixelColor(0, 0))
        self.assertEqual((h.entries, h.exits), (2, 2))

    @unittest.skipUnless(REAL, "需真实 QRhi")
    def test_recovery(self):
        h, v = self.host, self.v
        h.flags = QRhiTexture.Flag(0)
        v.set_frame(VideoTexture(144, 80, h.borrow, fallback=picture(81)), frame_id=1)
        until(lambda: self.drawn)
        self.check_rgb(picture(81).pixelColor(0, 0))
        self.assertEqual(v.render_stats()["texture_reason"], "flags")
        self.assertEqual(v.render_stats()["texture_fallbacks"], 1)
        self.assertEqual((h.entries, h.exits), (1, 1))
        h.flags = QRhiTexture.Flag.UsedAsTransferSource
        h.formats[0] = QRhiTexture.Format.BGRA8
        v.set_frame(VideoTexture(144, 80, h.borrow), frame_id=2)
        until(lambda: self.calls)
        self.assertEqual(self.calls[0][-1], "format")
        self.assertEqual(v.render_stats()["backend"], "rhi")
        self.assertEqual((h.entries, h.exits), (2, 2))
        v.set_frame(VideoTexture(144, 80, lambda *_: nullcontext(object())), frame_id=3)
        until(lambda: len(self.calls) > 1)
        self.assertEqual(self.calls[-1][-1], "invalid")
        h.formats[0] = QRhiTexture.Format.RGBA8
        v.set_frame(VideoTexture(144, 80, h.borrow), frame_id=4)
        until(lambda: v.displayed_frame and v.displayed_frame.frame_id == 4)
        self.check_rgb(picture().pixelColor(0, 0))
        self.assertFalse(v.render_stats()["unavailable"])
        self.assertEqual(v.render_stats()["texture_reason"], "")


    def test_pair_missing_reference(self):
        v = self.v
        a = MediaFrame(VideoTexture(144, 80, lambda *_: None), "fixed", 110)
        b = MediaFrame(picture(50), "live", 90)
        self.assertTrue(v.set_pair(a, b))
        v.pin_reference(True)
        until(lambda: self.calls)
        self.assertEqual(self.calls[0][:2], ("A", a))
        right = replace(b, image=picture(123), frame_id=95)
        self.assertTrue(v.set_pair(None, right))
        self.assertTrue(v.supply_texture("A", a, picture(85)))
        until(lambda: v.comparison() and v.comparison().pair[1].frame is right)
        left = v.comparison().pair[0].frame
        self.assertEqual(left.identity, a.identity)
        self.assertTrue(v._compare.pinned)
        self.assertFalse(v.supply_texture("A", a, picture(3)))
        self.check_rgb(picture(85).pixelColor(0, 0), .3)
        self.check_rgb(picture(123).pixelColor(0, 0), .7)
        self.assertEqual(len(self.calls), 1)

    def test_pair_difference(self):
        v = self.v
        h = self.host
        a, b = picture(52), picture(157)
        h.images = [a]
        f = MediaFrame(VideoTexture(144, 80, h.borrow, fallback=a), "one")
        g = MediaFrame(b, "two")
        left = ComparisonFrame(f, "A", "linear", "rgb")
        right = ComparisonFrame(g, "B", "linear", "rgb")
        v.set_pair(left, right)
        v.set_mode("difference")
        until(lambda: v.comparison() and v.comparison().mode == "difference")
        m = v.comparison()
        value = m.color_at(*(c/2 for c in m.viewport))
        self.assertAlmostEqual(value[0], 105/255, places=5)
        self.check_rgb(QColor(105, 0, 0))
        if REAL:
            self.assertEqual(v.render_stats()["texture_copies"], 1)

    @unittest.skipUnless(REAL, "需真实 QRhi")
    def test_device_and_generation(self):
        v, h = self.v, self.host
        other = VideoViewer(controls=False)
        passive(other)
        other.resize(360, 260)
        other.set_frame(picture())
        other.show()
        try:
            until(lambda: other.displayed_frame)
            rhi = other._picture.surface.rhi()
            if rhi is not v._picture.surface.rhi():
                resource = rhi.newTexture(QRhiTexture.Format.RGBA8, picture().size(), 1,
                                          QRhiTexture.Flag.UsedAsTransferSource)
                self.assertTrue(resource.create())
                try:
                    v.set_frame(VideoTexture(144, 80, lambda *_: nullcontext(resource), fallback=picture(153)))
                    until(lambda: self.drawn)
                    self.check_rgb(picture(153).pixelColor(0, 0))
                    self.assertEqual(v.render_stats()["texture_reason"], "device")
                finally:
                    resource.deleteLater()
            v.set_frame(VideoTexture(144, 80, h.borrow), frame_id=8)
            until(lambda: v.displayed_frame and v.displayed_frame.frame_id == 8)
            self.check_rgb(picture().pixelColor(0, 0))
            v._picture.surface._fail("test")
            until(lambda: self.calls)
            self.assertIsNone(v.displayed_frame)
            self.assertEqual(self.calls[-1][2], "raster")
            self.assertTrue(v.retry_backend())
            until(lambda: v.displayed_frame and v.displayed_frame.frame_id == 8)
            self.assertEqual((h.entries, h.exits), (2, 2))
            self.check_rgb(picture().pixelColor(0, 0))
        finally:
            dispose(other)


if __name__ == "__main__":
    unittest.main(verbosity=2)
