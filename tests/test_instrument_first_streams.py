# -*- coding: utf-8 -*-
"""首批各数据入口的零值、缺失、无效、静默超时与独立排序。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, accessibility_state, set_language
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import Reading
from demo.instruments.catalog import _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


from InstructionX_UIKit.components import FrameMeta
from demo.instruments.catalog import _ENTRIES
from demo.manual.examples import lessons
from demo.instruments.replay import ReplayClock


def main():
    keys = [prefix + f"{i:02}" for prefix in ("A", "M") for i in range(1, 7)]
    for code in keys + ["R01", "R02", "R05", "B01", "B02", "B03"]:
        original = lessons()[_ENTRIES[code][0]].build()
        now = ReplayClock()
        view = type(original)(clock=now)
        view.show()
        data = original._channels.packet
        publish = getattr(view, "set_frame" if code.startswith("B") else
                          "set_echo_frame" if code in ("R01", "R02") else "set_data")
        def frame(number, **fields):
            return type(data)(dict(data) | fields, meta=FrameMeta(
                source=code, session="S", sequence=number, ttl_s=2))
        scalar = next((k for k, v in data.items() if type(v) in (int, float)), None)
        key = scalar or next(iter(data))
        if scalar:
            for value, expected in ((0, "valid"), (None, "missing"), (float("nan"), "invalid")):
                publish(dict(data) | {key: value})
                assert view.quality(key) == expected, (code, key, value)
                assert view._value(key) == (0 if value == 0 else None)
                assert not grab(view).isNull()
        publish(frame(1))
        assert view.quality(key) == "valid"
        now.set_time(2)
        view.refresh_data()
        assert view.quality(key) == "stale", code
        assert view._value(key) is None
        assert not grab(view).isNull()
        publish(frame(3))
        assert view.quality(key) == "valid"
        publish(frame(2, **{key: None}))
        assert view.quality(key) == "valid"
        assert view._channels.packet.meta.sequence == 3
        publish(None)
        assert view.quality(key) == "missing" and view._channels.packet is None
        delete(view)
        delete(original)
    print("[通过] 18 个单通道或整帧入口超时、补发、清空和标量合法零值")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
