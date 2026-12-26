# -*- coding: utf-8 -*-
"""三维手势的本地回放与可选的 PresentMon 输入到显示测量。

从仓库根目录执行 python -m tests.perf.medical_orbit --out temp/orbit --seconds 8。
默认使用手册尺寸，--fullscreen 以整屏展示单一视口。功能测试不要求设备或外部文件。
默认从独立输入线程送到 Qt 顶层窗口，--widget-timer 复现早期在控件上直接发送事件的基线。
"""

from argparse import ArgumentParser
from math import sin
from pathlib import Path
from threading import Event, Lock, Thread
from time import perf_counter_ns as now, sleep
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPointF, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import ThemeManager, medical as m
from InstructionX_UIKit.medical._render.sections import rotation
from InstructionX_UIKit.medical._render.view_cube import ray_basis
from demo.manual.examples import medical
from tests.medical_inputs import complete, sample_root
from tests.medical_mri import _paths

TARGETS = ("volume", "mpr", "mesh", "transfer_function", "surface_measure")
NS = 10**9


def _example(key, parent, *, fullscreen=False):
    """使用手册自己的装配、校验、解码和相机设置，不依赖外部下载。"""
    root = sample_root()
    with patch.object(medical, "_file_example", lambda _, build, load, apply, **kw: (build, load, apply)):
        build, load, apply = getattr(medical, "medical_"+key)(root=root)
    host = build(parent, controls=False) if fullscreen and build is m.MeshView else build(parent)
    view = host.preview() if key == "transfer_function" else host
    if key in ("mesh", "surface_measure"):
        spec = medical._tanner(root)
        paths = (spec["path"], spec["path"].with_name("3485_OnyxCeph3_Export_UK.stl"))
    elif key == "transfer_function":
        spec = medical._mesoscale(root)
        paths = _paths(spec)
    else:
        spec = medical._ct_samples(root)[0]
        paths = (spec["path"],)
    if complete(*paths):
        cancel = m.CancelToken(180000)
        apply(host, load(spec["load"](cancel), m.SourceToken(spec["key"], 1), cancel))
        return host, view, spec["key"]
    # 无原件时仅在测试进程生成几何。孤立薄层与非中心脉冲用于检查旋转。
    ref = m.DocumentRef(m.SourceToken("generated", 1), key)
    if isinstance(view, m.MeshView):
        vertices = [[-1., -1., 0.], [1., -.7, 0.], [.5, .7, .3], [-1., .8, -.3]]
        mesh = m.Mesh(ref, vertices, [[0, 1, 2], [0, 2, 3]], partition="sample")
        apply(host, (mesh,))
    else:
        z, y, x = np.ogrid[:119, :99, :118]
        a = np.where((x-45)**2+2*(y-51)**2+(z-62)**2 < 32**2, x+y+z, -500).astype(np.int16)
        a[34:84, 14:88, 86] = 260
        a[65, 76, 78] = 310
        vol = m.Volume(ref, a, m.Geometry(np.diag([.43, .41, .62, 1.]), "LPS", "mm", "affine"))
        if key == "transfer_function":
            apply(host, (vol, np.histogram(a, 4096, (0, 320))[0], (0., 320.)))
        else:
            apply(host, vol)
            view.set_window(160., 320.)
    return host, view, "generated"


def basis(view):
    if isinstance(view, m.MeshView):
        return rotation(view.camera()["angles"])
    ray = view._part("spaceView") if isinstance(view, m.MprView) else view._layer().parts[0]
    return ray_basis(ray)


def center(view):
    r = view._part("spaceView").rect if isinstance(view, m.MprView) else view._region()
    return r.center()


def send(view, kind, point, *, via_window=False):
    button = Qt.MiddleButton
    recipient = view.window().windowHandle() if via_window else view
    pos = view.mapTo(view.window(), point) if via_window else point
    event = QMouseEvent(kind, pos, view.mapToGlobal(point),
                        Qt.NoButton if kind == QEvent.MouseMove else button,
                        Qt.NoButton if kind == QEvent.MouseButtonRelease else button, Qt.NoModifier)
    QApplication.sendEvent(recipient, event)
    assert event.isAccepted()


def check(view):
    """在高倾角和复合视图中检查右拖、回到起点，以及没有移动事件的末帧。"""
    old = basis(view)
    p = center(view)
    send(view, QEvent.MouseButtonPress, p)
    send(view, QEvent.MouseMove, p+QPointF(45.25, 0))
    delta = basis(view) @ old.T
    assert delta[0, 2] < -.01 and abs(delta[1, 2]) < 1.e-6, delta
    send(view, QEvent.MouseButtonRelease, p)
    np.testing.assert_allclose(old, basis(view), atol=1.e-8)
    send(view, QEvent.MouseButtonPress, p)
    send(view, QEvent.MouseButtonRelease, p+QPointF(0, 35.25))
    delta = basis(view) @ old.T
    assert delta[1, 2] < -.01 and abs(delta[0, 2]) < 1.e-6, delta
    send(view, QEvent.MouseButtonPress, p)
    send(view, QEvent.MouseButtonRelease, p-QPointF(0, 35.25))
    np.testing.assert_allclose(old, basis(view), atol=1.e-8)


class PointerSource(QObject):
    """按独立单调时钟发出位置。界面线程至多挂一项通知，时间戳保留最新输入的排队时间。"""

    queued = Signal()

    def __init__(self, window, motion):
        super().__init__(window)
        self.motion = motion
        self._lock = Lock()
        self._stop = Event()
        self._pending = False
        self._thread = Thread(target=self._produce)
        self.samples = []
        self.queued.connect(self._deliver, Qt.QueuedConnection)

    def start(self):
        self._thread.start()

    def _produce(self):
        due = now()
        while not self._stop.is_set():
            due += 4_000_000
            sleep(max(0., (due-now())/NS))
            sample = now()
            if sample >= due+4_000_000:
                # 不把错过的节拍伪造成同时到达的一批鼠标移动。
                due = sample
            with self._lock:
                if self._stop.is_set():
                    return
                self.samples.append(sample)
                if self._pending:
                    continue
                self._pending = True
            self.queued.emit()

    @Slot()
    def _deliver(self):
        with self._lock:
            self._pending = False
            sample = self.samples[-1]
        if not self._stop.is_set():
            self.motion(sample)

    def stop(self):
        self._stop.set()

    def finish(self):
        self.stop()
        if self._thread.ident is not None:
            self._thread.join()
        self.motion = None


def measure(app, window, view, key, source, root, seconds, *, widget_timer=False):
    """追踪每次鼠标位置对应的内容版本。每轮输入后保留独立尾帧并核对它确实显示。"""
    from PySide6 import __version__
    from tests.perf.medical_capture import check_view, identity, observe
    from tests.perf.medical_display import metrics, save, timeline

    # 三维索引在视口可见后才开始构建。固定等待时间会把首次索引上传误判为拖动重传。
    if (index := getattr(view, "_blocks", None)) is not None:
        from tests.perf.qt_window_check import wait_for_worker, wait_for_scene
        wait_for_worker(lambda: index._active is None and index._pending is None, "体数据分块完成")
        if view.backend == "rhi":
            wait_for_scene(lambda: view._surface.painted == view.render_info()["version"],
                           "最终体数据和索引版本实际提交")
    baseline = view.render_info()
    size = (view.size()*view.devicePixelRatioF()).toTuple()
    device = check_view(view, size)
    before = center(view)
    inputs, states = {}, {}
    deliveries = []
    released = False
    duration = seconds*NS

    def record(n, info):
        if n != view._surface.painted or n != info["version"] or info["failure"]:
            app.errors.append("绘制版本不一致")
            return
        if info["uploaded_bytes"] != baseline["uploaded_bytes"]:
            app.errors.append("仅旋转时重新上传了纹理或网格")
        value = basis(view).round(9).ravel().tolist()
        states[n] = value
        app.submit(key, n, basis=value)

    def motion(mark):
        nonlocal released
        queued_until = now()
        elapsed = (mark-origin)/NS
        point = before+QPointF(104*sin(elapsed*1.45), 47*sin(elapsed*2.9))
        released = mark >= stop+NS//3
        if released:
            timer.stop()
        send(view, QEvent.MouseButtonRelease if released else QEvent.MouseMove, point, via_window=not widget_timer)
        version = view.render_info()["version"]
        processed = now()
        deliveries.append([mark, queued_until, processed, version])
        if version in inputs:
            app.errors.append("手势未更新相机版本")
        inputs[version] = (mark, processed, point.toTuple())

    def launch(begin, start, end):
        nonlocal origin, stop
        origin, stop = begin, end
        view.set_submit_observer(record)
        send(view, QEvent.MouseButtonPress, before, via_window=not widget_timer)
        assert view._drag is not None
        timer.start()

    def conclude():
        timer.stop()
        view.set_submit_observer(None)
        assert released and not view._drag and device == check_view(view, size)

    origin = stop = 0
    if widget_timer:
        timer = QTimer(window)
        timer.setTimerType(Qt.PreciseTimer)
        timer.setInterval(4)
        timer.timeout.connect(lambda: motion(now()))
    else:
        timer = PointerSource(window, motion)
    try:
        rows, seen, base, maximum, _, issues = observe(
            app, window, root, duration, prepare=lambda: None, launch=launch, conclude=conclude)
    finally:
        if widget_timer:
            timer.stop()
        else:
            timer.finish()
        timer.deleteLater()
    start = base["start_ns"]
    first, visible = timeline(rows, seen, key, start, stop)
    shown = [(t+start, n) for t, n in visible if t < duration]
    save(root/"input.json", inputs)
    save(root/"dispatch.json", dict(deliveries=deliveries, samples=[] if widget_timer else timer.samples))
    assert not issues and len(shown) >= 2, issues
    assert all(n in inputs and t >= inputs[n][0] for t, n in shown)
    assert all(states[a] != states[b] for (_, a), (_, b) in zip(shown, shown[1:]))
    final = next((t+start for t, n in visible if n == max(inputs)), None)
    if final is None:
        raise RuntimeError("松手后的最终相机姿态没有独立实显记录，请核实目标区域和系统丢帧")
    np.testing.assert_allclose(states[max(inputs)], basis(view).ravel(), atol=1.e-8)

    def stats(ns):
        return dict(zip(("p50", "p95", "p99", "max"), np.percentile(np.array(ns)/1e6, [50, 95, 99, 100]).tolist()))

    result = dict(**identity(), key=key, source=source, device=device, dpr=baseline["dpr"],
                  pyside=__version__, hz=window.screen().refreshRate(),
                  block_index=baseline["block_index"], duration_s=seconds, max_event_ms=maximum/1.e6,
                  release_ms=(final-inputs[max(inputs)][0])/1.e6, frame=metrics(first, visible, duration),
                  input_to_display_ms=stats([t-inputs[n][0] for t, n in shown]),
                  dispatch="widget_timer" if widget_timer else "window",
                  queue_ms=stats([b-a for a, b, _, _ in deliveries if start <= a < stop]),
                  handler_ms=stats([c-b for a, b, c, _ in deliveries if start <= a < stop]))
    save(root/"summary.json", result)
    print(key, source, size, "实显帧率", round(result["frame"]["fps"], 2), "输入到显示毫秒",
          result["input_to_display_ms"], "松手毫秒", result["release_ms"], flush=True)


def main():
    from tests.perf.medical_capture import Recorder, expose, screen4k
    from tests.perf.qt_window_check import checked_callbacks
    from tests.perf.qt_workspace import dispose

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--targets", nargs="+", choices=TARGETS, default=TARGETS)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=8)
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--widget-timer", action="store_true")
    options = parser.parse_args()
    if not 1 <= options.seconds <= 600:
        parser.error("每项请使用 1 到 600 秒")
    app = Recorder([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    options.out.mkdir(parents=True, exist_ok=False)
    for key in options.targets:
        with checked_callbacks():
            screen = screen4k(app)
            window = QWidget()
            window.resize(screen.geometry().size())
            try:
                host, view, source = _example(key, window, fullscreen=options.fullscreen)
                if options.fullscreen:
                    host.setGeometry(window.rect())
                    if isinstance(host, m.VolumeView):
                        host.set_controls(False)
                else:
                    host.resize(1126, 540)
                    host.move(window.rect().center()-host.rect().center())
                expose(window, screen)
                QTest.qWait(500)
                check(view)
                QTest.qWait(300)
                measure(app, window, view, key, source, options.out/key, options.seconds,
                        widget_timer=options.widget_timer)
            finally:
                dispose(window)


if __name__ == "__main__":
    main()
