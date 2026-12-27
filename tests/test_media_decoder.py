# -*- coding: utf-8 -*-
"""本地解码测试驱动的输入约束与有限长度读取。无样片、解码器及桌面依赖。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from io import BytesIO
from tests.perf.media_decoder import ImagePool, PlanePool, read_frame, validate


class Partial(BytesIO):
    def readinto(self, view):
        return super().readinto(view[:5])


class Decoder(unittest.TestCase):
    def setUp(self):
        self.stream = dict(width=3840, height=2160, sample_aspect_ratio="1:1",
                           pix_fmt="yuv420p", color_range="tv", color_space="bt709",
                           codec_name="h264", field_order="progressive", time_base="1/15360",
                           avg_frame_rate="60/1")
        self.frames = [dict(pts=256*i) for i in range(21)]

    def check(self, meta=None, frames=None):
        return validate(dict(streams=[meta or self.stream], frames=frames or self.frames), 60, 20)

    def test_video(self):
        self.assertEqual(self.check()[1], 21)
        for k, other in (("width", 1920), ("height", 1080), ("pix_fmt", "yuv420p10le"),
                         ("color_space", "bt601"), ("color_range", "pc"), ("avg_frame_rate", "60000/1001")):
            with self.assertRaises(ValueError):
                self.check(dict(self.stream, **{k: other}))

    def test_timestamps(self):
        for invalid in (self.frames[:19], self.frames[1:], self.frames[:6]+self.frames[5:]):
            with self.assertRaises(ValueError):
                self.check(frames=invalid)

    def test_pool_holds_old_frames(self):
        pool = ImagePool(3, 2, 2)
        frames = [bytes([k])*24 for k in range(10)]
        stream = Partial(b"".join(frames))
        snapshots = [pool.read(stream) for _ in frames]
        self.assertEqual(len(pool.slots), 2)
        self.assertEqual([bytes(frame.constBits()) for frame in snapshots], frames)
        with self.assertRaises(EOFError):
            pool.read(stream)
        self.assertEqual(bytes(snapshots[-2].constBits()), frames[-2])

    def test_chroma_pool(self):
        with self.assertRaises(ValueError):
            PlanePool(6, 2, 2)
        pool = PlanePool(8, 4, 2)
        frames = [bytes([k])*32+bytes([k+50, k+90])*8 for k in range(12)]
        stream = Partial(b"".join(frames))
        held = [pool.read(stream) for _ in frames]
        self.assertEqual(len(pool.slots), 2)
        for f, original in zip(held, frames):
            self.assertEqual(bytes(f.y.constBits())+bytes(f.uv.constBits()), original)
        with self.assertRaises(EOFError):
            pool.read(Partial(frames[0][:-1]))
        self.assertEqual(bytes(held[-2].y.constBits()), frames[-2][:32])

    def test_planes(self):
        data = Partial(bytes(range(51)))
        y, uv = bytearray(34), bytearray(17)
        read_frame(data, y)
        read_frame(data, uv)
        self.assertEqual(y+uv, data.getvalue())
        with self.assertRaises(EOFError):
            read_frame(Partial(y[:-1]), y)


if __name__ == "__main__":
    unittest.main(verbosity=2)
