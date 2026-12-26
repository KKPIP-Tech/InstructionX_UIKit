# -*- coding: utf-8 -*-
"""冻结状态下的窗口保留、游标和新来源。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()


import numpy as np
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical.ecg import LEADS


token = m.SourceToken("input", 1)
channels = tuple(m.Channel(k, "u", 1.) for k in LEADS)


def signal(i, source=token):
    return m.SignalBlock(source, channels, np.full((10, len(channels)), i, dtype=np.int16),
                         1000, 10*i, 10_000_000*i)


for cls in (m.WaveformView, m.EcgView):
    for backend in ("auto", "raster"):
        view = cls(backend=backend)
        view.set_window(.05)
        expose(view, 960, 608)
        push = view.bind_source(token, capacity=5)
        for i in range(5):
            assert push(signal(i))
        settle(100)
        original, interval = view.document, view.visible_range
        assert original.end_ns == 50_000_000

        # 在同一个 GUI 事件中收到了新块。冻结不能把未绘制的新块带进来。
        assert push(signal(5))
        view.freeze()
        assert view.document is original and view.visible_range == interval
        assert view.viewing_mode == "frozen"
        settle()
        view.follow_latest()
        settle(80)
        snapshot, span = view.document, view.visible_range
        assert snapshot.end_ns == 60_000_000
        assert view.sample_at(LEADS[0], 50_000_000).raw == 5

        # 已处理新块、尚未回到窗口更新，旧窗口甚至已经被后台淘汰。
        for i in range(6, 30):
            assert push(signal(i))
        view._tick()
        assert view.document.end_ns == 300_000_000
        view.freeze()
        assert view.document is snapshot and view.visible_range == span
        assert view.sample_at(LEADS[0], 50_000_000).raw == 5
        view.disconnect_source()
        settle()
        assert view.input_state == "offline" and view.document is snapshot
        assert view.stream_status()["counters"]["blocks"] == 5
        view.follow_latest()
        assert view.document.end_ns == 300_000_000
        assert view.sample_at(LEADS[0], 50_000_000) is None
        settle()

        # 新代次第一帧之前不得恢复上一来源，先灌入再冻结仍然可用。
        token2 = m.SourceToken("other", 2)
        send = view.bind_source(token2)
        assert not push(signal(30))
        assert send(signal(0, token2))
        view.freeze()
        assert view.document.token == token2 and view.document.end_ns == 10_000_000
        settle()
        view.clear()
        assert view.document is None and view._last_drawn is None
        dispose(view)
print("通过 波形和心电冻结锁定最后绘制窗口、缓存覆盖、断流、返回最新和新代次隔离")


from unittest.mock import patch
from demo.manual.examples.medical import medical_ecg


# 由 Demo 切片模拟发送两个块。文件结束要收齐末块，但不可覆盖用户主动冻结的区间。
record = m.SignalBlock(token, channels, np.zeros((5000, 12), dtype=np.int16), 500)
with patch("demo.manual.examples.medical._local_record", return_value=record):
    player = medical_ecg()
    expose(player, 948, 568)
    for hold in (False, True):
        player.switch(1)
        player.clock.stop()
        player.started -= 1_000_000_000
        player.advance()
        settle(90)
        seen = player.view.document
        assert 0 < seen.end_ns < record.end_ns
        if hold:
            player.view.freeze()
        player.started -= 12_000_000_000
        player.advance()
        assert player.view.input_state == "offline"
        assert not player.clock.isActive()
        if hold:
            assert player.view.document is seen
            player.view.follow_latest()
        assert player.view.document.end_ns == record.end_ns
        assert player.view.sample_at("II", 9_998_000_000).sequence == 4999
        player.switch(0)
        settle()
    dispose(player)
print("通过 心电同步回放收齐末块，末尾保持已冻结的区间")
