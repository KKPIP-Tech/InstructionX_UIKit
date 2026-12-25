# -*- coding: utf-8 -*-
"""巨量数据演示的后台请求合并、过期结果和线程销毁回归。"""

import os
from pathlib import Path
import sys
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from shiboken6 import isValid  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from demo.pages import charts  # noqa: E402
from tests.perf.qt_window_check import wait_for_worker  # noqa: E402


def settle(app, demo):
    wait_for_worker(lambda: demo._worker is None and demo._pending_count is None,
                    "曲线生成与待处理请求完成")
    assert demo._worker is None and demo._pending_count is None
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not demo.findChildren(charts._MassiveDataWorker), "已完成的线程尚未释放"


def check_chunked_signal():
    # 非整块长度下也必须与原始未分块的信号逐点相同。
    n, seed = 230_037, 732
    idx = np.arange(n, dtype=np.float64)
    rng = np.random.default_rng(seed)
    expected = (np.sin(idx * 0.000016) * 45.0 + np.sin(idx * 0.00125) * 5.0
                + rng.normal(0.0, 0.6, n))
    for s in np.random.default_rng(seed + 1).integers(0, n, 24):
        expected[s] += rng.uniform(60.0, 120.0)
    assert np.array_equal(expected, charts._massive_signal(n, seed))
    cancel = iter([False, True])
    assert charts._massive_signal(n, cancelled=lambda: next(cancel)) is None
    print("[通过] 分块计算不改变原始波形，可在块间停止")


def check_pending(app, demo):
    control = demo.form.controls
    started, release = Event(), Event()
    generated = []
    original = charts._massive_signal

    def hold(n, *args, **kwargs):
        generated.append(n)
        if n == 800_000:
            started.set()
            assert release.wait(4), "等待旧任务阻塞了 GUI 线程"
        return original(n, *args, **kwargs)

    with patch.object(charts, "_massive_signal", hold):
        try:
            control["points"].setValue(800_000)
            assert started.wait(3)
            first = demo._worker
            for count in [650_000, 950_000, 700_000, 550_000]:
                control["points"].setValue(count)
            assert demo._worker is first and first.isRunning() and first.obsolete
            assert demo._pending_count == 550_000 and generated == [800_000]
        finally:
            release.set()
        settle(app, demo)
    assert generated == [800_000, 550_000]
    assert demo._threaded_used and len(demo._ys) == 550_000
    assert np.shares_memory(demo.chart._option["series"][0]["data"].raw, demo._ys)
    print("[通过] 连续改点数仅执行首尾请求，更新路径不等待旧任务")


def check_stale(app, demo):
    control = demo.form.controls
    for mode in ("小数据", "同步", "实时", "停止"):
        control["threaded"].setChecked(True)
        settle(app, demo)
        control["points"].setValue(650_000 if demo._n != 650_000 else 750_000)
        worker = demo._worker
        # 故意让结果已生成但 GUI 仍未处理 finished。
        assert worker is not None and worker.wait(5000) and worker.result is not None
        if mode == "小数据":
            control["points"].setValue(50_000)
        elif mode == "同步":
            control["threaded"].setChecked(False)
        elif mode == "实时":
            control["live"].setChecked(True)
        else:
            demo.stop()
        ys, title = demo._ys, demo.chart._option["title"]["text"]
        QTest.qWait(80)
        settle(app, demo)
        assert demo._ys is ys and demo.chart._option["title"]["text"] == title, mode
        if mode == "实时":
            assert demo._sess is not None and title.startswith("实时滚动")
            control["live"].setChecked(False)
            settle(app, demo)
        elif mode != "停止":
            assert len(ys) == demo._n and not demo._threaded_used
    print("[通过] 待分发的旧结果不能覆盖小数据、同步曲线、实时会话或停止状态")


def main():
    app = QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    check_chunked_signal()
    demo = charts.MassiveDataDemo()
    demo.resize(960, 680)
    try:
        assert demo._threaded() and demo._worker is None and demo._ys is None
        demo.show()
        assert demo._loading.isVisible() and not demo.chart.isVisible()
        assert "1,500,000" in demo._loading.text() and demo._worker is not None
        waiting_size = demo._plot.size()
        demo.hide()
        demo.form.controls["points"].setValue(900_000)
        settle(app, demo)
        assert demo._needs_load and demo._ys is None
        demo.show()
        settle(app, demo)
        assert demo._threaded_used and len(demo._ys) == 900_000
        assert demo.chart.isVisible() and not demo._loading.isVisible()
        assert demo._plot.size() == waiting_size
        assert demo._plot.geometry().bottom() < demo.panel.geometry().top()
        print("[通过] 首次显示才准备曲线，隐藏停止、再次显示读最新参数且布局稳定")
        check_pending(app, demo)
        check_stale(app, demo)
        with patch.object(charts, "_massive_signal", side_effect=RuntimeError("模拟错误")):
            demo.form.controls["points"].setValue(900_000)
            settle(app, demo)
            assert "模拟错误" in demo.readout.text()
        demo.form.controls["points"].setValue(800_000)
        settle(app, demo)
        assert len(demo._ys) == 800_000
        demo.form.controls["points"].setValue(5_000_000)
        worker = demo._worker
        demo.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert not isValid(demo) and not isValid(worker)
        print("[通过] 生成失败后可重试，直接销毁演示页安全回收线程")
    finally:
        if isValid(demo):
            demo.stop()
            demo.close()


if __name__ == "__main__":
    main()
