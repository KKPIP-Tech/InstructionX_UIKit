# -*- coding: utf-8 -*-
"""巨量数据读数在窄窗口、真实采集和不同绘制路径上的回归。"""

import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager
from demo.pages.charts import MassiveDataDemo
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def wait_until(condition, reason):
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        QTest.qWait(20)
    assert condition(), reason


def verify_layout(demo):
    label = demo.readout
    fm = label.fontMetrics()
    widths = [fm.horizontalAdvance(line) for line in label.text().splitlines()]
    assert max(widths) <= label.contentsRect().width(), (widths, label.size(), label.text())
    wait_until(lambda: label.height() >= label.sizeHint().height(), "布局未给所有行留出空间")
    assert not label.wordWrap() and "平台后端" in label.text()
    assert label.geometry().bottom() < demo._plot.geometry().top()
    assert demo._plot.geometry().bottom() < demo.panel.geometry().top()
    return widths


def exercise(backend):
    os.environ["UIKIT_CHART_BACKEND"] = backend
    stages = {"canvas": ("场景准备", "绘制指令"), "rhi": ("快照生成",),
              "raster": ("软件绘制",)}
    demo = MassiveDataDemo()
    demo._n = 50_000
    passive(demo)
    try:
        demo.resize(980, 740)
        demo.show()
        wait_until(lambda: "平台后端" in demo.readout.text(), "未完成静态测量")
        assert demo._gen_ms > 0 and not demo._threaded_used
        assert "QPainter 参考" in demo.readout.text()
        assert "采样后绘制点数" in demo.readout.text()
        verify_layout(demo)
        demo.form.controls["live"].setChecked(True)
        session = demo._sess
        wait_until(lambda: " Hz" in demo.readout.text() and
                   all(key in demo.readout.text() for key in stages[backend]), "没有实时读数")
        assert "QPainter 参考" not in demo.readout.text()
        assert "fps" not in demo.readout.text().lower()
        for mode, width in (("light", 1200), ("dark", 600), ("light", 380)):
            ThemeManager.instance().set_mode(mode)
            demo.resize(width, 740)
            QTest.qWait(220)
            assert demo.readout.width() == width
            sizes = verify_layout(demo)
            geometry = demo.chart.geometry()
            QTest.qWait(220)
            assert demo.chart.geometry() == geometry
            assert session is demo._sess and session.alive
            print(f"[通过] {backend} {mode} 可用宽度 {width}，各行文字宽度 {sizes}")
        # 保留一批未消费的数据，证明界面报告系列点数，而非环形缓冲长度。
        demo._sensor.stop()
        session._timer.stop()
        session._on_tick()
        applied = demo.chart._perf_snapshot()["raw_points"]
        assert 0 < applied < session.ring.capacity
        session.write([1, 2, 3, 4])
        assert len(session.ring) == applied + 4
        demo._live_readout()
        text = demo.readout.text()
        assert f"已入图 {applied:,}" in text and "采集" in text
        assert f"入图耗时 {session.last_apply_seconds * 1000:.2f} ms" in text
        assert f"实测入图 {1 / session.mean_apply_interval():.1f} Hz" in text
        for other, names in stages.items():
            if other != backend:
                assert not any(name in text for name in names)
        demo.hide()
        QTest.qWait(150)
        assert not demo._fps_timer.isActive() and demo.readout.text() == text
        demo.show()
        wait_until(lambda: session.mean_apply_interval() > 0 and
                   demo.readout.text() != text, "恢复后读数没有更新")
        demo.form.controls["live"].setChecked(False)
        wait_until(lambda: "QPainter 参考" in demo.readout.text(), "未返回静态读数")
        QTest.qWait(60)
        verify_layout(demo)
        assert "实测入图" not in demo.readout.text()
        print(f"[通过] {backend} 静态、缓冲待写、入图频率、绘制阶段和切页恢复")
    finally:
        demo.stop()
        dispose(demo)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        if app.platformName() in ("offscreen", "minimal", "minimalegl"):
            exercise("raster")
        else:
            for mode in ("canvas", "raster", "rhi"):
                exercise(mode)
