# -*- coding: utf-8 -*-
"""示波器跨后端计数、尾部填充、ROI 快照和设备资源复用。"""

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
from PySide6.QtGui import QRhiDepthStencilClearValue, QShader
from PySide6.QtWidgets import QRhiWidget
from InstructionX_UIKit.media import AnalysisKey, SignalRange
from InstructionX_UIKit.media import _scope_compute as gpu
from InstructionX_UIKit.media.scopes import _Samples
from _media_wait import until


def samples(bits, uv=True, rgb=True, step=1, shape=(131, 97)):
    data = np.random.default_rng(bits).integers(0, 2**bits, shape+(6,), dtype=np.uint16)
    key = AnalysisKey(("a", 1, 2, 3, 4), (512, 300), 3, 2, (5, 1, 493, 290), SignalRange(bits), step)
    data = data[::-1, ::-1]
    return _Samples.select(key, data[..., 0], cb=data[..., 1] if uv else None, cr=data[..., 2] if uv else None,
                           rgb=data[..., 3:] if rgb else None, columns=73, bins=93)


class Probe(QRhiWidget):
    def __init__(self):
        super().__init__()
        self.engine = gpu.ScopeCompute()
        self.destroyed.connect(self.engine.release)
        self.frameSubmitted.connect(self.submitted)
        self.job = self.result = self.failure = None
        self.busy = False

    def releaseResources(self):
        self.engine.release()

    def render(self, cb):
        if self.job and not self.busy:
            try:
                self.busy = self.engine.submit(self.rhi(), cb, self.job)
                if not self.busy:
                    self.failure = AssertionError("当前设备不支持所需的计算或回读能力")
            except Exception as exc:
                self.failure = exc
        cb.beginPass(self.renderTarget(), self.palette().window().color(), QRhiDepthStencilClearValue(1, 0))
        cb.endPass()

    def submitted(self):
        if self.busy:
            self.busy = False
            job, self.job = self.job, None
            try:
                self.result = self.engine.take(job)
                if self.result is None:
                    self.failure = AssertionError("回读缺失")
            except Exception as exc:
                self.failure = exc


class ScopeCompute(unittest.TestCase):
    def compare(self, expected, actual):
        self.assertEqual(expected.key, actual.key)
        self.assertEqual(expected.proxy_size, actual.proxy_size)
        for name in ("histogram", "waveform", "vectorscope", "rgb"):
            a, b = getattr(expected, name), getattr(actual, name)
            if a is None:
                self.assertIsNone(b)
            else:
                np.testing.assert_array_equal(a, b, err_msg=name)

    def test_pack(self):
        shader = Path(gpu.__file__).with_name("shaders")/"scopes.comp.qsb"
        self.assertTrue(QShader.fromSerialized(shader.read_bytes()).isValid())
        for bits in (1, 8, 10, 16):
            for step, uv, rgb in ((1, True, True), (3, False, True), (4, True, False), (1000, False, False)):
                original = samples(bits, uv, rgb, step)
                ref = original.counts()
                job = gpu._Job.prepare(original)
                for data in original.values:
                    data[:] = 0
                self.compare(ref, job.samples.counts())
                self.assertTrue(all(not data.flags.writeable for data in job.samples.values))
                self.assertEqual(len(job.params), 48)
                raw = b"".join(getattr(ref, n).tobytes() for n in ("histogram", "waveform", "vectorscope", "rgb")
                               if getattr(ref, n) is not None)
                self.compare(ref, job.frame(raw))
                with self.assertRaises(ValueError):
                    job.frame(raw[:-4])
                with self.assertRaises(ValueError):
                    job.frame(bytes(job.size))

    def test_bounds(self):
        key = samples(16).key
        big = np.broadcast_to(np.uint16(5), (1, 12000))
        job = _Samples.select(key, big, rgb=np.broadcast_to(big[..., None], big.shape+(3,)), columns=4096, bins=2048)
        self.assertIsNone(gpu._Job.prepare(job))
        huge = np.broadcast_to(np.uint16(2), (8000, 8000))
        self.assertIsNone(gpu._Job.prepare(_Samples.select(key, huge)))

    @unittest.skipIf(APP.platformName() in ("offscreen", "minimal"), "需原生 QRhi 计算设备")
    def test_device(self):
        win = Probe()
        win.resize(256, 160)
        win.show()
        try:
            for bits, uv, rgb, step in ((16, 1, 1, 1), (10, 0, 1, 3), (1, 1, 0, 4), (8, 1, 1, 1),
                                        (8, 0, 0, 1000), (8, 1, 1, 1)):
                src = samples(bits, uv, rgb, step)
                win.result = None
                win.job = gpu._Job.prepare(src)
                win.update()
                until(lambda: win.failure is not None or win.result is not None)
                if win.failure is not None:
                    raise win.failure
                self.compare(src.counts(), win.result)
            self.assertEqual(win.engine.allocations, 1)
        finally:
            win.close()
            win.deleteLater()
            APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    unittest.main(verbosity=2)
