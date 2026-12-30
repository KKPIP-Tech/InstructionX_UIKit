# -*- coding: utf-8 -*-
"""用 A、B、A 三次真实换源回放所有合法应答顺序，包括旧通知仍在 Qt 队列的情况。"""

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

import numpy as np
from PySide6.QtCore import QEvent
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.components import SpatialView, VideoViewer
from InstructionX_UIKit.media import MediaFrame
from InstructionX_UIKit.medical import Channel, SignalBlock, SourceToken, WaveformView
from InstructionX_UIKit.spatial import FrameMeta, Pose, SpatialFrame, SpatialScene
from tests._worker import in_worker
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def orders():
    """三次选择有序，每个回执只能在对应的选择之后到达。"""
    for order in permutations(("s1", "s2", "s3", "r1", "r2", "r3")):
        if not order.index("s1") < order.index("s2") < order.index("s3"):
            continue
        if all(order.index("s"+n) < order.index("r"+n) for n in "123"):
            yield order


def chart_case():
    view = ChartWidget()
    view.set_option({"animation": False, "series": [{"type": "line", "name": "x", "data": [[0, 0]]}]})
    epochs = {view.data_status()["generation"]: 0}

    def select(key, request):
        # 重连保留上一幅完整画面，三个来源都从第 0 帧开始。
        epochs[view.reset_data_source()] = request
        channel = view.data_channel("x")
        return lambda: channel.post([[0, request]], sequence=0, timestamp_ns=0)

    def snapshot():
        series, = view.export_data("raw")["series"]
        return epochs[series["sourceGeneration"]], series["data"][0][1]

    return view, select, snapshot


def video_case():
    view = VideoViewer(controls=False, backend="raster")
    image = QImage(24, 16, QImage.Format_RGB32)
    drawn = []
    view.frame_drawn.connect(lambda frame: drawn.append(frame.epoch))

    def select(key, request):
        image.fill(0xff000000 | request)
        frame = MediaFrame(image, key, 0, epoch=request)
        feed = view.open_inbox(key, request)
        return lambda: feed.push(frame)

    def snapshot():
        frame = view.displayed_frame
        if frame is None:
            return None
        hit = view.map_to_source(view.viewport().rect().center())
        if hit is None:
            raise AssertionError("已绘制的停帧无法取点")
        if (hit.source_id, hit.epoch, hit.frame_id) != (frame.source_id, frame.epoch, 0):
            raise AssertionError("画面和取点代次不同")
        if not drawn or drawn[-1] != frame.epoch or drawn != sorted(drawn):
            raise AssertionError(f"画面通知顺序异常 {drawn}")
        return frame.epoch, frame.image.pixelColor(*hit.pixel).blue()

    return view, select, snapshot


def spatial_case():
    view = SpatialView()

    def select(key, request):
        # 故意复用会话名和采样时间，旧入口必须失效。
        view.activate_session(key, "scan", epoch=request)
        meta = FrameMeta(source=key, session="scan")
        view.set_scene(SpatialScene(meta, epoch=request))
        inbox = view.open_inbox()
        frame = SpatialFrame(meta, 12, 0, epoch=request, pose=Pose((request, 0, 0)))
        return lambda: inbox.publish(frame)

    def snapshot():
        if view.frame is not None:
            return view.frame.epoch, view.pose.translation[0]

    return view, select, snapshot


def wave_case():
    view = WaveformView(backend="raster", clock=lambda: 0)

    def select(key, request):
        token = SourceToken(key, request)
        send = view.bind_source(token)
        block = SignalBlock(token, (Channel("x", "uV", 1.),), np.full(20, request, dtype=np.int16), 1000)
        return lambda: send(block)

    def snapshot():
        if view.document is not None:
            return view.document.blocks[0].token.epoch, view.sample_at("x", 0).raw

    return view, select, snapshot


class SourceOrders(unittest.TestCase):
    def replay(self, factory, order, *, queued=False):
        with checked_callbacks():
            view, select, snapshot = factory()
            deliveries = {}
            try:
                passive(view)
                view.resize(464, 276)
                view.show()
                wait_for_scene(view.isVisible, "控件可见")
                expected = (0, 0) if factory is chart_case else None
                for index, event in enumerate(order):
                    number = int(event[1])
                    prefix = " → ".join(order[:index+1])
                    if event.startswith("s"):
                        deliveries[number] = select("ABA"[number-1], number)
                        current = number
                        if factory is not chart_case:
                            expected = None
                    else:
                        accepted = in_worker(deliveries[number])
                        self.assertIs(accepted, number == current, prefix)
                        if accepted and (not queued or number == 3):
                            expected = (number, number)
                            wait_for_scene(lambda: snapshot() is not None and snapshot()[0] == number, prefix)
                    # 已入队但尚未消费的前两帧必须在切源时撤销。
                    if not queued or number == 3:
                        APP.sendPostedEvents(None, QEvent.MetaCall)
                        self.assertEqual(snapshot(), expected, prefix)
                self.assertEqual(expected, (3, 3))
                self.assertEqual(snapshot(), expected)
            finally:
                dispose(view)
            for send in deliveries.values():
                self.assertFalse(in_worker(send), "销毁后仍接收了数据")

    def test_orders(self):
        cases = tuple(orders())
        self.assertEqual(len(set(cases)), 15)
        self.assertIn(("s1", "s2", "s3", "r3", "r1", "r2"), cases)
        for factory in (chart_case, video_case, spatial_case, wave_case):
            for order in cases:
                with self.subTest(widget=factory.__name__, order=order):
                    self.replay(factory, order)

    def test_queued_before_reconnect(self):
        for factory in (chart_case, video_case, spatial_case, wave_case):
            with self.subTest(widget=factory.__name__):
                self.replay(factory, ("s1", "r1", "s2", "r2", "s3", "r3"), queued=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
