# -*- coding: utf-8 -*-
"""用后台入口和实际可见内容核对选源。区分保留上一帧、旧回执重新生效和同一视频倒放。"""

from PySide6.QtCore import QEvent
from PySide6.QtGui import QImage

from InstructionX_UIKit.media import MediaFrame
from tests.formal.protocol import Scenario
from tests.test_invariant_source_orders import APP, chart_case, spatial_case, wave_case, VideoViewer
from tests._worker import in_worker
from tests.perf.qt_window_check import wait_for_scene
from tests.perf.qt_workspace import dispose, passive


def samples():
    for k, label in enumerate(("图表", "视频", "空间", "波形")):
        yield Scenario(label+"已画旧帧并重连原来源",
                       [[k], [1], [2, 1, 1], [3], [1], [2, 2, 2], [1], [3],
                        [2, 3, 3], [3], [2, 1, 1], [2, 1, 1], [2, 2, 2], [3]])
        yield Scenario(label+"重复投递和重复处理通知",
                       [[k], [1], [2, 1, 1], [3], [2, 1, 1], [3], [3]])
        yield Scenario(label+"新内容刚入队又收到旧数据",
                       [[k], [1], [1], [2, 2, 2], [2, 1, 1], [3]])
    yield Scenario("视频同世代重开入口保留停帧且原入口失效",
                   [[1], [1], [2, 1, 69], [3], [2, 1, 70], [4], [3],
                    [2, 1, 71], [2, 2, 56], [3], [2, 1, 72], [3]])
    yield Scenario("视频倒放时两次提交合并到最后一帧",
                   [[1], [1], [2, 1, 57], [3], [2, 1, 56], [2, 1, 55], [3]])


def video():
    viewer = VideoViewer(controls=False, backend="raster")
    frames = {}

    def open_feed(key, epoch, serial):
        channel = viewer.open_inbox(key, epoch)

        def send(value):
            image = QImage(24, 16, QImage.Format_RGB32)
            image.fill(0xff000000 | (serial << 8) | value)
            frame = MediaFrame(image, key, value, epoch=epoch)
            frames[serial, value] = (key, epoch)
            return channel.push(frame)
        return send

    def content():
        frame = viewer.displayed_frame
        if frame is not None:
            hit = viewer.map_to_source(viewer.viewport().rect().center())
            assert hit is not None and hit.frame_id == frame.frame_id
            pixel = frame.image.pixelColor(*hit.pixel)
            assert pixel.blue() == frame.frame_id
            assert frames[pixel.green(), pixel.blue()] == (hit.source_id, hit.epoch)
            return pixel.green(), pixel.blue()

    return viewer, open_feed, content


def observe(events):
    (kind,) = events[0]
    if kind == 1:
        view, open_feed, content = video()
    else:
        view, select, content = {0: chart_case, 2: spatial_case, 3: wave_case}[kind]()
    channels = {}
    last, queued = ((0, 0) if kind == 0 else None), None
    trace = []
    try:
        passive(view)
        view.resize(464, 276)
        view.show()
        wait_for_scene(view.isVisible, "等待数据控件可见")
        used = set()
        for row in [None, *events[1:]]:
            answer = 0
            match row:
                case None:
                    pass
                case [1] | [4]:
                    serial = len(channels)+1
                    if row == [1]:
                        key = "A" if serial % 2 else "B"
                        epoch = serial
                        if kind != 0:
                            last = None
                    else:
                        assert kind == 1 and channels
                    channels[serial] = open_feed(key, epoch, serial) if kind == 1 else select(key, serial)
                    queued = None
                case [2, channel, value]:
                    if kind != 1:
                        assert channel == value
                    args = [value] if kind == 1 else []
                    accepted = in_worker(channels[channel], *args)
                    assert accepted is (channel == len(channels) and (kind == 1 or channel not in used))
                    answer = 1 if accepted else 2
                    if accepted:
                        used.add(channel)
                        queued = channel, value
                case [3]:
                    if queued is not None:
                        wait_for_scene(lambda: content() == queued, "新提交未显示")
                        last, queued = queued, None
                    APP.sendPostedEvents(None, QEvent.MetaCall)
                    APP.processEvents()
                case _:
                    raise ValueError(f"不支持的选源步骤 {row}")
            actual = content()
            assert actual == last, (kind, row, actual, last)
            trace.append([answer, 0, 0] if actual is None else [answer, int(actual[0])+1, int(actual[1])])
    finally:
        dispose(view)
    for serial, send in channels.items():
        args = [serial] if kind == 1 else []
        assert in_worker(send, *args) is False
    return trace


def violation(observed):
    epochs = [v for _, v, _ in observed if v]
    if epochs != sorted(epochs):
        raise AssertionError("已经显示的内容回退到了旧入口")
    return ""
