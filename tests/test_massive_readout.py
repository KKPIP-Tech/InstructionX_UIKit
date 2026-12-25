# -*- coding: utf-8 -*-
"""巨量数据读数在窄窗口、真实采集和不同绘制路径上的回归。"""

import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager, set_font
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


def verify_wrapped_height(demo):
    """放大说明和读数，模拟平台字体度量较大时窄窗需要的额外行数。"""
    hint = demo.layout().itemAt(1).widget()
    assert hint.wordWrap()
    previous = (hint.styleSheet(), demo.readout.styleSheet())
    try:
        set_font(hint, "title.md")
        set_font(demo.readout, "lg")
        demo.resize(380, 740)
        wait_until(lambda: (
            demo.minimumHeight() == demo.layout().totalHeightForWidth(demo.width())
            and hint.height() >= hint.heightForWidth(hint.width())
            and demo._plot.geometry().bottom() < demo.panel.y()
        ), "大字体下的说明、图表和参数区未完整排开")
        assert demo.width() == 380 and demo._plot.height() >= 340
        assert demo.readout.geometry().bottom() < hint.y()
        assert hint.geometry().bottom() < demo._plot.y()
        assert demo.panel.geometry().bottom() < demo.height()
        verify_layout(demo)
        narrow = demo.minimumHeight()
    finally:
        hint.setStyleSheet(previous[0])
        demo.readout.setStyleSheet(previous[1])
    demo.resize(980, 740)
    wait_until(lambda: (demo.minimumHeight() < narrow
                        and demo.minimumHeight() == demo.layout().totalHeightForWidth(980)),
               "窗口变宽后没有回收窄窗预留高度")
    verify_layout(demo)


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
        original = demo._res["points"]
        with patch.object(demo.chart, "benchmark", wraps=demo.chart.benchmark) as measure:
            for width in (890, 660, 740, 600):
                demo.resize(width, 740)
            assert demo._benchmark_pending and not measure.called
            wait_until(lambda: not demo._benchmark_pending, "缩小后未重测")
            sampled = demo.chart._perf_snapshot()["screen_points"]
            assert 0 < sampled == demo._res["points"] < original
            assert f"采样后绘制点数 {sampled:,}" in demo.readout.text()
            demo.resize(600, 800)
            QTest.qWait(220)
            assert measure.call_count == 1
            demo.resize(980, 740)
            demo.hide()
            QTest.qWait(200)
            assert demo._benchmark_pending and not demo._benchmark_timer.isActive()
            assert measure.call_count == 1
            demo.show()
            wait_until(lambda: not demo._benchmark_pending, "切回后未补测")
            assert measure.call_count == 2 and demo._res["points"] == original
            print(f"[通过] {backend} 最终宽度采样 {original} → {sampled} → {original}")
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
            assert not demo._benchmark_pending and not demo._benchmark_timer.isActive()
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
        verify_wrapped_height(demo)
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
