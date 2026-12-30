# -*- coding: utf-8 -*-
"""回放媒体控制域的交叉回执，验证可见位置、时间、播放状态与精确时间窗。"""

from fractions import Fraction
from itertools import permutations
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import MediaTransport
from InstructionX_UIKit.media.timing import FrameClock, MediaWindow, TimeSegment
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class TransportContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.transport = MediaTransport()
        self.addCleanup(dispose, self.transport)

    def test_interleaved_acknowledgments(self):
        """用发出顺序和已收到的字段独立求最新值，逐步核对所有回执次序。"""
        t = self.transport
        emitted = []
        t.command_requested.connect(emitted.append)
        for seek_first in (False, True):
            actions = [("play", None), ("seek", 5), ("pause", None), ("seek", 51)]
            if seek_first:
                actions = [actions[i] for i in (1, 0, 3, 2)]
            for fields in ("分开", "合并", "交叠"):
                replies = {
                    "seek": dict(frame=51, pts=Fraction(13, 6)),
                    "pause": dict(playing=False),
                }
                if fields != "分开":
                    replies["pause"]["frame"] = 38
                if fields == "合并":
                    replies["seek"]["playing"] = True
                for order in permutations(range(4)):
                    with self.subTest(fields=fields, seek_first=seek_first, order=order):
                        emitted.clear()
                        self.assertTrue(t.set_state(length=100, frame_rate=24, position=1, playing=True))
                        commands = [t.request(*action) for action in actions]
                        self.assertEqual(emitted, commands)
                        received = set()
                        for i in order:
                            values = replies[actions[i][0]] if i >= 2 else dict(frame=5, playing=True)
                            accepted = t.acknowledge(commands[i], **values)
                            if i < 2:
                                self.assertFalse(accepted)
                            else:
                                # 至少有一个尚未被更新请求确认的字段才算接收成功。
                                newer_fields = {key for j in received if j > i
                                                for key in replies[actions[j][0]]}
                                # 回执的帧号和呈现时间是同一位置的两种读数。
                                self.assertEqual(accepted, bool(values.keys() - newer_fields - {"pts"}))
                                received.add(i)
                            frame, pts, playing = 1, Fraction(1, 24), True
                            for index in sorted(received):
                                ack = replies[actions[index][0]]
                                if "frame" in ack:
                                    frame = ack["frame"]
                                    pts = ack.get("pts", Fraction(frame, 24))
                                playing = ack.get("playing", playing)
                            self.assertEqual((t.position(), t.presented_pts(), t.is_playing()),
                                             (frame, pts, playing))
                            self.assertFalse(t.acknowledge(commands[i], frame=99, playing=False))
                            self.assertEqual((t.position(), t.presented_pts(), t.is_playing()),
                                             (frame, pts, playing))
                        self.assertEqual(len(emitted), 4)

    def test_invalid_reply_does_not_consume_request(self):
        t = self.transport
        other = MediaTransport()
        self.addCleanup(dispose, other)
        for view in (t, other):
            self.assertTrue(view.set_state(length=40, frame_rate=25, position=3, epoch=7, playback_id="pair"))
        cmd = t.request("seek", 20)
        foreign = other.request("seek", 20)
        self.assertFalse(t.acknowledge(foreign, frame=20))
        for invalid in (dict(frame=40), dict(frame=True), dict(frame=-1), dict(pts=float("nan"))):
            self.assertFalse(t.acknowledge(cmd, **invalid))
            self.assertEqual((t.position(), t.presented_pts()), (3, Fraction(3, 25)))
        self.assertTrue(t.acknowledge(cmd, frame=20))
        self.assertTrue(other.acknowledge(foreign, frame=15))
        self.assertEqual((t.position(), other.position()), (20, 15))
        pending = t.request("seek", 21)
        self.assertTrue(t.set_state(length=40, frame_rate=25, epoch=8, playback_id="new"))
        self.assertFalse(t.acknowledge(pending, frame=21))
        self.assertEqual(t.position(), 0)


class TimeContracts(unittest.TestCase):
    def test_exact_zoom_pan_and_reverse(self):
        """大时间原点、分数帧与视口外锚点反复操作，不允许发生亚帧漂移。"""
        rate = Fraction(30000, 1001)
        for first in (-100, 0, 10**16):
            window = MediaWindow(first / rate, (first + 41) / rate)
            for width in (1, 719, 3840):
                for pixel in (-5, 0, Fraction(width, 3), width, width + 7):
                    with self.subTest(first=first, width=width, pixel=pixel):
                        anchor = window.at(pixel, width)
                        self.assertEqual(window.x(anchor, width), pixel)
                        current = window
                        for factor in (Fraction(7, 3), Fraction(11, 4), Fraction(12, 77)):
                            current = current.zoom(factor, pixel, width)
                            self.assertEqual(current.at(pixel, width), anchor)
                        self.assertEqual(current, window)
            self.assertEqual(window.moved(1 / rate).moved(-1 / rate), window)
            backward = TimeSegment(window, 84, Fraction(-3, 2))
            frozen = TimeSegment(window, 84, 0)
            for n in range(41):
                t = (first + n) / rate
                self.assertEqual(backward.project_at(backward.source_at(t)), t)
                self.assertEqual(frozen.source_at(t), 84)
            self.assertIsNone(backward.source_at(window.end))
            self.assertIsNone(frozen.source_at(window.end))
            self.assertEqual(frozen.project_at(84), window)
            self.assertIsNone(frozen.project_at(85))

    def test_irregular_time_lookup(self):
        """不等间隔的时间戳用线性扫描作对照，覆盖前一瞬间、正好命中及后一瞬间。"""
        stamps = tuple(Fraction(i * i + 1, 1001) for i in range(37))
        clock = FrameClock(24, stamps)
        for i, stamp in enumerate(stamps):
            self.assertEqual(clock.at(i), stamp)
            for delta in (-1, 0, 1):
                when = stamp + Fraction(delta, 1_000_000)
                expected = sum(t <= when for t in stamps) - 1
                self.assertEqual(clock.frame_at(when), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
