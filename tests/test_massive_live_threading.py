# -*- coding: utf-8 -*-
"""真实窗口回归：巨量数据实时流与离线后台生成的状态隔离。"""

import os
import sys
import time
from pathlib import Path

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal"):
    print("[跳过] 巨量数据实时流原生回归仅在真实桌面运行")
    sys.exit(0)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from tests.perf.qt_window_check import checked_callbacks, wait_for_worker  # noqa: E402
from tests.perf.qt_workspace import passive  # noqa: E402
from tests.perf.native_screen import read_window_client  # noqa: E402
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from demo.pages.charts import MassiveDataDemo  # noqa: E402

app = QApplication(sys.argv)
ThemeManager.instance().apply(app)
demo = MassiveDataDemo()
passive(demo)
demo.resize(1200, 700)
demo.show()
errors = []
apply_calls = []
deadline = time.monotonic() + 30
finished = False


def start():
    demo.form.controls["threaded"].setChecked(True)
    demo.form.controls["points"].setValue(5_000_000)
    demo.showMinimized()
    assert demo._needs_load and demo._worker.obsolete
    wait_for_worker(lambda: demo._worker is None, "最小化后取消后台请求")
    assert demo.isMinimized() and demo._worker is None
    for count in (50_000, 800_000, 550_000):
        demo.form.controls["points"].setValue(count)
        assert demo._needs_load and not demo._benchmark_timer.isActive()
        assert demo._worker is None and demo._pending_count is None
    demo.showNormal()
    wait_for_worker(lambda: demo._worker is None and not demo._needs_load
                    and not demo._benchmark_pending and demo._res is not None,
                    "还原后完成最后一次参数对应的加载与测量")
    assert len(demo._ys) == 550_000 and demo._threaded_used
    print("[通过] 最小化时取消未完成请求，还原后只生成最后选择的点数", flush=True)
    demo.form.controls["points"].setValue(750_000)
    assert demo._worker is not None
    demo.form.controls["live"].setChecked(True)
    QTimer.singleShot(250, poll)


def poll():
    if time.monotonic() >= deadline:
        raise AssertionError("实时会话在 30 秒内未写入 300 个点")
    sess = demo._sess
    if sess is not None and sess.ring.total_written >= 300:
        exercise(sess)
        return
    QTimer.singleShot(100, poll)


def exercise(sess):
    sensor = demo._sensor
    demo.showMinimized()
    paused, elapsed = sess.ring.total_written, demo._live_elapsed()
    QTest.qWait(350)
    assert demo.isMinimized() and not sensor.isRunning()
    assert not demo._fps_timer.isActive() and not sess._timer.isActive()
    assert sess.ring.total_written == paused and demo._live_elapsed() == elapsed
    demo.showNormal()
    wait_for_worker(lambda: sess.ring.total_written > paused, "还原后恢复写入", 3000)
    assert sess is demo._sess and sensor is demo._sensor and sensor.isRunning()
    assert sess.ring.total_written > paused and demo._live_elapsed() > elapsed
    print("[通过] 窗口最小化期间采样数和有效采样时长保持不变", flush=True)
    demo.hide()
    paused = sess.ring.total_written
    QTest.qWait(220)
    assert not sensor.isRunning() and not demo._fps_timer.isActive()
    assert not sess._timer.isActive() and sess.ring.total_written == paused
    demo.show()
    wait_for_worker(lambda: sess.ring.total_written > paused, "切回后恢复写入", 3000)
    assert sess is demo._sess and sensor is demo._sensor and sensor.isRunning()
    assert demo._fps_timer.isActive() and sess._timer.isActive()
    assert sess.ring.total_written > paused
    print("[通过] 切出后暂停采样和计时，返回后原会话继续写入", flush=True)
    original_apply = demo._apply
    demo._apply = lambda *args, **kwargs: (
        apply_calls.append(args) or original_apply(*args, **kwargs))
    demo.form.controls["threaded"].setChecked(True)
    QTest.qWait(150)
    demo.form.controls["threaded"].setChecked(False)
    QTest.qWait(150)
    assert demo._worker is None and demo._pending_count is None
    QTest.qWait(500)
    option = demo.chart._option
    title = option.get("title", {}).get("text", "")
    axis_type = option.get("xAxis", {}).get("type")
    print(f"[诊断] 标题={title!r} xAxis={axis_type!r} "
          f"静态重建次数={len(apply_calls)}", flush=True)
    if demo._sess is not sess:
        errors.append("实时会话被替换")
    if not title.startswith("实时滚动") or axis_type != "category":
        errors.append("实时图的标题或坐标轴被静态重建覆盖")
    if apply_calls:
        errors.append("实时期间仍执行了静态 _apply")
    if sess.ring.total_written <= 300:
        errors.append("实时生产停止")
    if errors:
        finish()
        return
    demo.form.controls["live"].setChecked(False)
    QTest.qWait(200)
    title = demo.chart._option.get("title", {}).get("text", "")
    if demo._sess is not None or not title.startswith("巨量数据"):
        errors.append("关闭实时流后未恢复静态图")
        finish()
        return
    demo.form.controls["threaded"].setChecked(True)
    demo._offline_polls = 0
    QTimer.singleShot(100, poll_offline)


def poll_offline():
    demo._offline_polls += 1
    worker = demo._worker
    if worker is None and getattr(demo, "_threaded_used", False):
        assert len(demo._ys) == 750_000
        print("[验收] 离线后台线程生成正常完成", flush=True)
        demo.form.controls["threaded"].setChecked(False)
        QTest.qWait(150)
        demo.form.controls["live"].setChecked(True)
        QTimer.singleShot(600, verify_live_again)
        return
    if demo._offline_polls >= 60:
        errors.append("离线后台线程未在期限内完成")
        finish()
        return
    QTimer.singleShot(100, poll_offline)


def verify_live_again():
    sess = demo._sess
    title = demo.chart._option.get("title", {}).get("text", "")
    if sess is None or sess.ring.total_written <= 0 or not title.startswith("实时滚动"):
        errors.append("离线后台生成后无法重新开启实时流")
    finish()


def finish():
    global finished
    QTest.qWait(250)
    frame = read_window_client(demo)
    scale = frame.width() / demo.width()
    point = demo.chart.mapTo(demo, QPoint())
    chart = frame.copy(round(point.x() * scale), round(point.y() * scale),
                       round(demo.chart.width() * scale), round(demo.chart.height() * scale))
    h, w = chart.height(), chart.width()
    body = np.frombuffer(chart.constBits(), np.uint8).reshape(h, w, 4)
    if np.count_nonzero(np.ptp(body[h // 6:-h // 7, w // 8:-w // 10, :3], axis=2) > 35) < 100:
        errors.append("实时图主体区域缺少曲线")
    path = ROOT / "tests" / "shots" / "massive_live_threading.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    assert frame.save(str(path))
    for error in errors:
        print(f"[失败] {error}")
    finished = True
    app.exit(1 if errors else 0)


with checked_callbacks():
    QTimer.singleShot(500, start)
    try:
        code = app.exec()
    finally:
        demo.stop()
        demo.close()
sys.exit(code or int(not finished or bool(errors)))
