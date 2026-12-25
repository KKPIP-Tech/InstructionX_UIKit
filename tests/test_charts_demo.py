# -*- coding: utf-8 -*-
"""图表演示页回归：现行 RHI 语义、UIKit 控件与巨量数据交互（离屏）。"""

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

from InstructionX_UIKit.components import Button  # noqa: E402
from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from demo.pages.charts import MassiveDataDemo, create_page  # noqa: E402
from demo.pages.playground import PlaygroundPanel  # noqa: E402
from tests.perf.qt_window_check import wait_for_scene, wait_for_worker  # noqa: E402


def main():
    app = QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    page = create_page()
    page.resize(1440, 900)
    app.processEvents()
    demo = page.findChild(MassiveDataDemo)
    assert demo is not None
    assert "gpuDirect" not in demo.form.controls, "失效 GL 开关不得重新出现"

    buttons = [w for w in page.findChildren(QPushButton) if type(w) is QPushButton]
    assert not buttons, f"仍有 {len(buttons)} 个独立原生 QPushButton"
    panels = page.findChildren(PlaygroundPanel)
    assert len(panels) >= 2
    assert all(isinstance(panel.reset_button, Button) for panel in panels)
    assert not any("OpenGL" in label.text() for label in page.findChildren(QLabel))

    calls = []
    measure = demo.chart.benchmark

    def record(*args, **kwargs):
        calls.append(1)
        return measure(*args, **kwargs)

    demo.chart.benchmark = record
    page.show()
    assert demo._loading.isVisible() and not demo.chart.isVisible()
    assert demo._worker is not None and demo._ys is None
    wait_for_worker(lambda: demo._worker is None and demo._pending_count is None,
                    "巨量数据页首次后台任务完成并处理结果")
    assert demo._ys is not None and demo.chart.isVisible(), demo.readout.text()
    assert demo._threaded_used and len(demo._ys) == 1_500_000
    assert np.shares_memory(demo.chart._option["series"][0]["data"].raw, demo._ys)
    assert not demo._loading.isVisible()
    assert demo._plot.geometry().bottom() < demo.panel.geometry().top()
    QTest.qWait(200)
    assert not calls and demo._benchmark_pending
    page.ensureWidgetVisible(demo.chart)
    page.hide()
    QTest.qWait(220)
    assert not calls and not demo._benchmark_timer.isActive()
    page.show()
    page.ensureWidgetVisible(demo.chart)
    wait_for_scene(lambda: calls and not demo._benchmark_pending, "图表滚动到可见区后测量")
    QTest.qWait(200)
    assert calls == [1] and not demo._benchmark_pending
    assert "平台后端" in demo.readout.text()
    assert "GL 后端" not in demo.readout.text()

    demo.form.controls["live"].setChecked(True)
    wait_for_worker(lambda: demo._sess is not None and demo._sess.ring.total_written > 0,
                    "实时传感器首批写入", timeout_ms=3000)
    assert demo._sess is not None and demo._sess.ring.total_written > 0
    assert calls == [1] and not demo._benchmark_timer.isActive()
    sess, sensor = demo._sess, demo._sensor
    for _ in range(3):
        page.hide()
        assert not sensor.isRunning() and not demo._fps_timer.isActive()
        assert not sess._timer.isActive()
        before = sess.ring.total_written
        previous_window = sess.ring.read()
        elapsed = demo._live_elapsed()
        QTest.qWait(120)
        assert sess.ring.total_written == before and demo._live_elapsed() == elapsed
        page.show()
        assert sess is demo._sess and sensor is demo._sensor
        assert sensor.isRunning() and demo._fps_timer.isActive()
        # 不派发 GUI 事件，采集线程仍可直接写入有界窗口。
        deadline = time.monotonic() + 1
        while sess.ring.total_written == before and time.monotonic() < deadline:
            time.sleep(0.01)
        assert sess.ring.total_written > before
        assert np.array_equal(previous_window, sess.ring.read()[:len(previous_window)])
        QTest.qWait(80)
        assert sess._timer.isActive()
    demo.panel.reset_button.click()
    app.processEvents()
    assert demo._sess is None and not demo.form.controls["live"].isChecked()
    assert not sess.alive and not demo._fps_timer.isActive()

    demo.stop()
    assert not demo._benchmark_timer.isActive()
    page.close()
    app.processEvents()
    demo.form.controls["live"].setChecked(True)
    assert not demo._sensor.isRunning() and not demo._fps_timer.isActive()
    page.show()
    assert demo._sensor.isRunning()
    session = demo._sess
    page.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not session.alive
    print("[通过] 图表页无失效 GL 残留，UIKit 按钮与巨量数据交互正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
