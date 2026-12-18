# -*- coding: utf-8 -*-
"""真实 QRhi 动态顶点上传、回读及失效回退。不以回读速度代替呈现帧率。"""

import os
from pathlib import Path
import sys
from time import perf_counter

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] QRhi 折线缓冲区回归需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtGui import QColor
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def main() -> int:
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    from tests.test_line_primitive import check_pixels

    view = LinePrimitiveView(stroke_width=5)
    view.resize(500, 260)
    view.set_data([0, 1, 0])
    view.show()
    QTest.qWait(180)
    surface = view._surface
    assert surface is not None, view.render_stats()
    check_pixels(surface.grabFramebuffer())
    stats = view.render_stats()
    assert stats["backend"] not in ("raster", "pending", "Null")
    assert stats["buffer_id"] and stats["draws"] and stats["vertices"] == 12
    assert stats["upload_bytes"] == 12 * 24
    surface.grabFramebuffer()
    assert view.render_stats()["uploads"] == stats["uploads"]
    for count in (1500000, 5000000):
        values = np.sin(np.arange(count) * 0.003)
        before = view.render_stats()
        submitted = QSignalSpy(view.frame_submitted)
        started = perf_counter()
        view.set_data(values)
        assert submitted.wait(5000)
        elapsed = (perf_counter() - started) * 1000
        stats = view.render_stats()
        assert stats["uploads"] == before["uploads"] + 1
        assert stats["vertices"] == 6 * (stats["sampled_count"] - 1)
        assert stats["upload_bytes"] - before["upload_bytes"] == stats["vertices"] * 24
        assert 0 < stats["vertices"] < view.width() * view.devicePixelRatioF() * 13
        print(f"[通过] {stats['backend']} {count} 点，顶点 {stats['vertices']}，"
              f"数据设置至提交 {elapsed:.2f} 毫秒")
    view.set_data([])
    QTest.qWait(80)
    blank = surface.grabFramebuffer()
    assert blank.pixelColor(1, 1).rgb() == QColor(T("color.bg.base")).rgb()
    assert view.render_stats()["vertices"] == 0
    view.set_data([0, 1, 0])
    surface.failed.emit("模拟设备失效")
    QTest.qWait(100)
    assert view._surface is None and view.render_stats()["backend"] == "raster"
    check_pixels(view.grab().toImage())
    view.close()
    delete(view)
    print("[通过] 硬件折线最终像素、清空与失效回退")
    return 0


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
