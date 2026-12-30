# -*- coding: utf-8 -*-
"""可见 Canvas 视口在交换帧后继续调度，不把数据更新频率当呈现频率。"""

import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("QT_QPA_PLATFORM", None)
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["UIKIT_CHART_BACKEND"] = "canvas"
os.environ["UIKIT_BLUEPRINT_BACKEND"] = "canvas"

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive_render_window

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def check(name):
    def decorate(function):
        try:
            with checked_callbacks():
                function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


@check("静止蓝图不空转，隐藏暂停并在恢复后显示最新节点")
def _():
    graph = BlueprintGraph()
    node = BlueprintNode("perf", "静态节点", node_id="a")
    node.pos = QPointF(80, 90)
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)
    passive_render_window(canvas)
    canvas.resize(900, 600)
    canvas.show()
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    try:
        viewport._sync_now()
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive(), "静止蓝图不得每帧重复构建场景"
        viewport.update()
        assert viewport._sync_timer.isActive()
        canvas.hide()
        assert not canvas._ui_active and not viewport._sync_timer.isActive()
        node.pos = QPointF(170, 105)
        canvas._update_view()
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive()
        before = viewport._scene_key
        canvas.show()
        assert canvas._ui_active and viewport._sync_timer.isActive()
        viewport._sync_now()
        assert viewport._scene_key != before
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive()
    finally:
        dispose(canvas)


@check("恢复子画布的首帧即使用新位置与新图，不提前唤醒停用页面")
def _():
    from unittest.mock import patch
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    graph = BlueprintGraph()
    node = BlueprintNode("perf", "第一个", node_id="a")
    node.pos = QPointF(50, 30)
    graph.add_node(node)
    window = QWidget()
    passive_render_window(window)
    canvas = BlueprintCanvas(graph, window)
    QVBoxLayout(window).addWidget(canvas)
    window.resize(680, 420)
    view = canvas._viewport
    draw = type(view).paint
    frames = []

    def observe(current, painter):
        if current is view:
            scene = view._component_scene
            points = [c[1] for c in scene.commands if c[0] == "translate"] if scene else []
            frames.append((view._scene_key.revision if view._scene_key else None, points))
        draw(current, painter)

    try:
        with patch.object(type(view), "paint", observe):
            window.show()
            assert QTest.qWaitForWindowExposed(window, 3000)
            QTest.qWait(80)
            for step in range(3):
                canvas.hide()
                QTest.qWait(20)
                if step == 1:
                    graph.clear()
                    node = BlueprintNode("perf", "第二个", node_id="b")
                    graph.add_node(node)
                node.pos = QPointF(95 + step * 20, 101 + step * 11)
                canvas._update_view()
                assert not canvas._ui_active and not view._sync_timer.isActive()
                frames.clear()
                canvas.show()
                QTest.qWait(90)
                point = canvas.scene_to_view(node.pos)
                assert frames and all(version == graph.revision and point in points
                                      for version, points in frames), (step, frames)
            canvas.on_ui_deactivated()
            count = len(view.sync_times)
            node.pos = QPointF(80, 25)
            view.update()
            view.repaint()
            QTest.qWait(50)
            assert not canvas._ui_active and len(view.sync_times) == count
            assert not view._sync_timer.isActive()
    finally:
        dispose(window)


@check("数据更新与交换帧合并为每个呈现周期一次同步")
def _():
    graph = BlueprintGraph()
    node = BlueprintNode("perf", "数据节点", node_id="a")
    node.pos = QPointF(80, 90)
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)
    passive_render_window(canvas)
    canvas.resize(900, 600)
    canvas.show()
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    try:
        viewport._sync_now()
        viewport._sync_timer.stop()
        viewport.update()
        assert not viewport._sync_timer.isActive(), "数据更新不应越过下一次交换帧额外同步"
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "交换帧必须调度包含最新数据的同步"
        viewport._sync_now()
        viewport.update()
        assert not viewport._sync_timer.isActive()
    finally:
        dispose(canvas)


@check("干净图表不重复同步而更新后下一帧必须同步")
def _():
    chart = ChartWidget()
    passive_render_window(chart)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value"},
                      "series": [{"type": "line", "data": [0, 1, 0],
                                  "showSymbol": False}]})
    chart.resize(700, 400)
    chart.show()
    viewport = chart._viewport
    frames = []
    viewport.frameSwapped.connect(lambda: frames.append(1))
    try:
        viewport._sync_now()
        viewport._sync_timer.stop()
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive(), "无变化图表不应重复同步"
        assert len(frames) == 1, "跳过同步不得跳过真实交换帧通知"
        chart.update()
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "update 后必须在下一帧同步"
        viewport._sync_now()
        chart.resize(720, 420)
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "尺寸变化必须在下一帧同步"
        viewport._sync_now()
        assert chart.set_stream_data([1, 0, 1])
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "流式数据必须在下一帧同步"
    finally:
        chart.close()
        deadline = time.perf_counter() + 0.1
        while time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.005)


@check("同一轮连续写入与同窗提交不重启图表和蓝图已排队的同步")
def _():
    import numpy as np
    from PySide6.QtTest import QTest

    for widget in (ChartWidget(), BlueprintCanvas(BlueprintGraph())):
        passive_render_window(widget)
        try:
            line = isinstance(widget, ChartWidget)
            widget.resize(680, 360)
            if line:
                widget.set_option({
                    "animation": False, "xAxis": {"type": "value"},
                    "yAxis": {"type": "value", "min": 0, "max": 100},
                    "series": [{"type": "line", "showSymbol": False,
                                "data": np.arange(20000) % 23}],
                })
            widget.show()
            assert QTest.qWaitForWindowExposed(widget, 3000)
            QTest.qWait(75)
            viewport = widget._viewport
            viewport._sync_now()
            viewport._emit_frames()
            viewport.update()
            timer = viewport._sync_timer
            pending = timer.id()
            assert timer.isActive()
            for index in range(32):
                if line:
                    assert widget.set_stream_data(np.arange(20000) % 23 + index)
                else:
                    viewport.update()
                assert timer.isActive() and timer.id() == pending
                viewport._emit_frames()
                assert timer.isActive() and timer.id() == pending
            # 让排队的任务自行执行，确认保留的同步读到末次数据。
            QTest.qWait(100)
            assert not timer.isActive() and not viewport._sync_dirty
            if line:
                indices, data = widget.series_renderers[0]._gpu_entries
                assert np.array_equal(data, indices % 23 + 31)
            widget.hide()
            assert not timer.isActive()
        finally:
            dispose(widget)


@check("进度条提前合成或同步后又有写入时，当帧使用最新折线且不补画旧版本")
def _():
    import numpy as np
    from unittest.mock import patch
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget

    window = QWidget()
    passive_render_window(window)
    layout = QVBoxLayout(window)
    charts = [ChartWidget(window) for _ in range(2)]
    base = np.arange(20000) % 23
    for chart in charts:
        layout.addWidget(chart)
        chart.set_option({
            "animation": False, "xAxis": {"type": "value"},
            "yAxis": {"type": "value", "min": 0, "max": 100},
            "series": [{"type": "line", "showSymbol": False, "data": base}],
        })
    bar = QProgressBar(window)
    layout.addWidget(bar)
    window.resize(840, 600)
    window.show()
    try:
        assert QTest.qWaitForWindowExposed(window, 3000)
        QTest.qWait(100)
        chart, other = charts
        view = chart._viewport
        frames = []
        view.frameSubmitted.connect(lambda: frames.append(1))
        untouched = len(other._viewport.sync_times)

        def check_latest(offset):
            assert frames, "更新请求没有提交"
            model = view._line_views[0]
            indices, data = model._renderer._gpu_entries
            assert np.array_equal(data, indices % 23 + offset)
            assert model._screen_geometry is model._renderer._gpu_geometry
            assert view._canvas_renderer._views[0]._screen_geometry is model._screen_geometry
            assert not view._sync_dirty and not view._sync_timer.isActive()
            assert len(other._viewport.sync_times) == untouched, "同窗静态图不应重新布局"

        for offset in (1, 8, 15, 22):
            count = len(view.sync_times)
            frames.clear()
            for value in range(offset, offset + 4):
                assert chart.set_stream_data(base + value)
            pending = offset % 2 == 0
            if pending:
                view._sync_now()
                assert chart.set_stream_data(base + offset + 4)
            # 限定在该窗口的 UpdateRequest，禁止先跑完定时器再检查。
            bar.setValue(offset * 3)
            QCoreApplication.sendPostedEvents(window, QEvent.UpdateRequest)
            check_latest(offset + 3 + int(pending))
            assert len(view.sync_times) == count + 1 + int(pending)
        count = len(view.sync_times)
        chart.on_ui_deactivated()
        assert chart.set_stream_data(base + 41)
        bar.setValue(90)
        QTest.qWait(60)
        assert len(view.sync_times) == count
        frames.clear()
        chart.on_ui_activated()
        QTest.qWait(100)
        check_latest(41)
        # 不能在 paintEvent 的调用栈内直接销毁或替换视口。
        with patch.object(view, "_prepare_chart_scene", side_effect=NotImplementedError(
                "测试能力不足")), patch.object(view, "_fallback_to_rhi") as fallback:
            assert chart.set_stream_data(base + 45)
            QCoreApplication.sendPostedEvents(window, QEvent.UpdateRequest)
            assert view._sync_dirty and view._sync_timer.isActive()
            assert not view._waiting_for_frame and not fallback.called
            QTest.qWait(60)
            fallback.assert_called_once()
        frames.clear()
        view.update()
        QTest.qWait(100)
        check_latest(45)
    finally:
        dispose(window)


@check("父图开始显示及换肤后恢复的第一帧都有场景，补图不唤醒停用的页面")
def _():
    from unittest.mock import patch
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    window = QWidget()
    passive_render_window(window)
    chart = ChartWidget(window)
    QVBoxLayout(window).addWidget(chart)
    chart.set_option({
        "animation": False, "xAxis": {"type": "value"},
        "yAxis": {"type": "value"},
        "series": [{"type": "line", "showSymbol": False, "data": [0, 3, 2]}],
    })
    window.resize(650, 320)
    view = chart._viewport
    draw = type(view).paint
    frames = []
    manager = ThemeManager.instance()
    old_mode = manager.mode

    def observe(viewport, painter):
        if viewport is view:
            frames.append((viewport._static_scene is not None, bool(viewport._line_views),
                           viewport._prepared_size == chart.size(),
                           viewport._prepared_version == chart._opt_version))
        draw(viewport, painter)

    try:
        with patch.object(type(view), "paint", observe):
            window.show()
            assert QTest.qWaitForWindowExposed(window, 3000)
            QTest.qWait(60)
            assert frames and all(all(row) for row in frames), frames
            chart.on_ui_deactivated()
            previous = view._static_scene
            frames.clear()
            manager.toggle()
            view.repaint()
            QTest.qWait(60)
            assert frames and all(all(row) for row in frames), frames
            assert view._static_scene is not previous
            assert not chart._ui_active and not view._sync_timer.isActive()
            count = len(view.sync_times)
            assert chart.set_stream_data([1, 4, 0])
            view.repaint()
            QTest.qWait(40)
            assert len(view.sync_times) == count
            chart.on_ui_activated()
            QTest.qWait(80)
            assert len(view.sync_times) > count
            assert all(all(row) for row in frames)
    finally:
        dispose(window)
        manager.set_mode(old_mode)


@check("蓝图首帧和同窗提前提交都包含最新位置，松手落点绘制后再交付选区")
def _():
    from unittest.mock import patch
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget

    graph = BlueprintGraph()
    for i, key in enumerate("ab"):
        node = BlueprintNode("perf", key, node_id=key)
        node.pos = QPointF(50 + i * 245, 75)
        graph.add_node(node)
    window = QWidget()
    passive_render_window(window)
    canvas = BlueprintCanvas(graph)
    layout = QVBoxLayout(window)
    layout.addWidget(canvas)
    bar = QProgressBar(window)
    layout.addWidget(bar)
    window.resize(730, 425)
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    draw = type(viewport).paint
    ready, frames, selected = [], [], []

    def observe(view, painter):
        if view is viewport:
            ready.append(view._static_scene is not None and view._component_scene is not None)
        draw(view, painter)

    def submit():
        scene = viewport._canvas_renderer._component_scene
        points = [c[1] for c in scene.commands if c[0] == "translate"] if scene else []
        frames.append(points)

    def verify(progress):
        frames.clear()
        bar.setValue(progress)
        QCoreApplication.sendPostedEvents(window, QEvent.UpdateRequest)
        latest = canvas.scene_to_view(graph.node("a").pos)
        assert frames and all(latest in points for points in frames), (latest, frames)
        assert not viewport._sync_dirty and not viewport._sync_timer.isActive()

    try:
        with patch.object(type(viewport), "paint", observe):
            window.show()
            assert QTest.qWaitForWindowExposed(window, 3000)
            QTest.qWait(100)
            assert ready and all(ready), ready
            viewport.frameSubmitted.connect(submit)
            canvas.selection_settled.connect(selected.append)
            widget = canvas.node_widget("a")
            initial = canvas.scene_to_view(widget.node.pos)
            press = initial + QPointF(45, 13)
            graph.clear_history()
            canvas._node_press(widget, press, Qt.NoModifier)
            canvas._drag_to(press + QPointF(13.5, 4.25))
            verify(18)
            canvas._drag_to(press + QPointF(23.25, 6.75))
            viewport._sync_now()
            canvas._drag_to(press + QPointF(45.5, 10.75))
            verify(39)
            canvas._end_drag(press + QPointF(56.5, 12.25))
            assert not selected
            verify(50)
            assert not selected
            QTest.qWait(120)
            assert selected == [["a"]] and not canvas._selection_timer.isActive()
            assert not viewport._sync_timer.isActive() and all(ready)
            assert graph.undo() and not graph.undo()
            verify(73)
            assert canvas.scene_to_view(widget.node.pos) == initial
    finally:
        dispose(window)


def fit_resize_steps(window, steps):
    """为最大一档留出完整窗口边框，避免系统另发一次受限尺寸。"""
    available = window.screen().availableGeometry()
    frame = window.frameGeometry().size() - window.size()
    minimum = window.minimumSize()
    # 给工作区四边和固定视口的额外 2px 缩放留出余量。
    limit = available.size() - frame
    max_width, max_height = (max(dimension) for dimension in zip(*steps))

    def fit(value, low, high, maximum):
        assert low < high, (available, frame, minimum)
        if high >= maximum:
            return value
        return low + round((value - low) * (high - low) / (maximum - low))

    sizes = [(fit(w, minimum.width(), limit.width() - 34, max_width),
              fit(h, minimum.height(), limit.height() - 34, max_height)) for w, h in steps]
    width, height = (max(dimension) for dimension in zip(*sizes))
    window.move(available.x() + (limit.width() - width) // 2,
                available.y() + (limit.height() - height) // 2)
    assert len(set(sizes)) == len(steps), (available, minimum, sizes)
    print(f"  [尺寸] 工作区 {available}，边框增量 {frame}，客户区 {sizes}")
    return sizes


@check("同窗合成只更新各自纹理，连续写入每图一次，改尺寸和重挂窗口后仍显示新数据")
def _():
    from unittest.mock import patch

    import numpy as np
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget

    from tests.perf.native_screen import read_settled_client

    windows = [QWidget(), QWidget()]
    steps = ((735, 616), (795, 672))
    for window in windows:
        passive_render_window(window)
        window.resize(*steps[0])
        QVBoxLayout(window)
    first, second = windows
    charts = [ChartWidget(first) for _i in range(2)]
    for chart in charts:
        chart.set_option({
            "animation": False, "xAxis": {"type": "value"},
            "yAxis": {"type": "value", "min": 0, "max": 100},
            "series": [{"type": "line", "showSymbol": False, "lineStyle": {"width": 5},
                        "data": np.full(20000, 20.)}],
        })
        first.layout().addWidget(chart)
    bar = QProgressBar(first)
    first.layout().addWidget(bar)
    a, b = charts
    left, right = a._viewport, b._viewport
    draw = type(left).paint
    painted = []
    checking_resize = False
    resize_frames = []

    def observe(view, painter):
        if view in (left, right):
            painted.append(("左图" if view is left else "右图", view._activity._dispatching))
        draw(view, painter)
        if view is left and checking_resize:
            # 在实际首帧记录本次绘制的几何和数据，不能让后续合成掩盖旧帧。
            series = view._line_views[0]._renderer
            indices, data = series._gpu_entries
            geometry = view._canvas_renderer._views[0]._screen_geometry
            resize_frames.append((view.size(), len(indices), bool(np.all(data == 26.)),
                                  geometry is not None and geometry is series._gpu_geometry))

    def verify(chart, value):
        # 只读实际窗口客户区，不能用会补绘的 grabFramebuffer 掩盖空白或旧帧。
        view = chart._viewport
        wait_for_scene(lambda: view._activity._submitted and not view._waiting_for_frame
                       and view._activity._target == (chart.size(), chart.devicePixelRatioF())
                       and not view._sync_dirty, f"折线值 {value} 的当前尺寸纹理提交")
        QTest.qWait(60)
        window = chart.window()
        image = read_settled_client(window)
        pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1, 4)
        color = np.array(chart.series_renderers[0].color().getRgb()[:3])
        coord = chart.primary_coord()
        ratio = window.devicePixelRatioF()
        offset = chart.mapTo(window, QPoint())
        x = round((offset.x() + coord.plot.center().x()) * ratio)
        y = round((offset.y() + coord.map_point(10000, value).y()) * ratio)
        region = pixels[y - 2:y + 3, x - 24:x + 24, :3].astype(int)
        hits = (np.abs(region - color).max(axis=2) < 24).any(axis=0)
        assert hits.sum() > 40, (value, x, y, hits.sum(), image.size(), window.size(),
                                 chart.geometry(), ratio, resize_frames)

    def submit(window):
        QCoreApplication.sendPostedEvents(window, QEvent.UpdateRequest)

    try:
        with patch.object(type(left), "paint", observe):
            first.show()
            assert QTest.qWaitForWindowExposed(first, 3000)
            initial, enlarged = fit_resize_steps(first, steps)
            first.resize(*initial)
            verify(a, 20)
            verify(b, 20)
            assert first.size().toTuple() == initial, first.geometry()

            def check_first_frames():
                for key in ("左图", "右图"):
                    draws = [direct for label, direct in painted if label == key]
                    assert draws and not draws[0], (key, painted)

            check_first_frames()
            painted.clear()
            for value in (38., 61., 78.):
                assert a.set_stream_data(np.full(20000, value))
                assert b.set_stream_data(np.full(20000, value - 10))
            bar.setValue(32)
            submit(first)
            assert painted.count(("左图", True)) == painted.count(("右图", True)) == 1, painted
            verify(a, 78)
            verify(b, 68)
            assert len(painted) == 2, painted

            # 仍有请求时调整窗口，老纹理已经失效，第一帧应交由 Qt。
            painted.clear()
            assert a.set_stream_data(np.full(20000, 26.))
            checking_resize = True
            first.resize(*enlarged)
            submit(first)
            verify(a, 26)
            checking_resize = False
            assert first.size().toTuple() == enlarged, first.geometry()
            assert resize_frames and all(
                size == a.size() and count and latest and same_geometry
                for size, count, latest, same_geometry in resize_frames
            ), resize_frames
            check_first_frames()

            painted.clear()
            assert a.set_stream_data(np.full(20000, 55.))
            second.layout().addWidget(a)
            submit(first)
            assert not any(label == "左图" for label, _ in painted), painted
            second.resize(*initial)
            second.show()
            a.show()
            assert QTest.qWaitForWindowExposed(second, 3000)
            verify(a, 55)
            assert second.size().toTuple() == initial, second.geometry()
            assert left.window() is second and ("左图", False) in painted
            painted.clear()
            assert a.set_stream_data(np.full(20000, 85.))
            submit(first)
            assert not painted
            submit(second)
            verify(a, 85)
            assert painted == [("左图", True)], painted
            # 仍有请求时销毁，不能再访问已释放的窗口或画笔。
            assert a.set_stream_data(np.full(20000, 65.))
    finally:
        for window in windows:
            dispose(window)


def check_shared_resize(*, early=False, fixed=False):
    import numpy as np
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    class EarlyLayout(QVBoxLayout):
        """模拟顶层已经变更尺寸，原生窗口先于子布局交付合成请求。"""

        def setGeometry(self, rect):  # noqa: N802
            window = self.parentWidget()
            if window.isVisible() and self.geometry().size() != rect.size():
                QCoreApplication.sendPostedEvents(window, QEvent.UpdateRequest)
            super().setGeometry(rect)

    host = QWidget()
    passive_render_window(host)
    host.resize(842, 615)
    layout = EarlyLayout(host) if early else QVBoxLayout(host)
    chart = ChartWidget(host)
    data = np.arange(20000) % 23
    chart.set_option({
        "animation": False, "xAxis": {"type": "value"},
        "yAxis": {"type": "value", "min": 0, "max": 100},
        "series": [{"type": "line", "showSymbol": False, "data": data}],
    })
    graph = BlueprintGraph()
    node = BlueprintNode("perf", "尺寸", node_id="a")
    node.pos = QPointF(60, 50)
    graph.add_node(node)
    canvas = BlueprintCanvas(graph, parent=host)
    if fixed:
        chart.setFixedSize(600, 200)
        canvas.setFixedSize(600, 200)
    layout.addWidget(chart)
    layout.addWidget(canvas)
    host.show()
    try:
        assert QTest.qWaitForWindowExposed(host, 3000)
        a, b = chart._viewport, canvas._viewport
        steps = ((842, 615), (853, 677), (936, 705), (725, 532), (939, 699), (752, 644))
        initial, *sizes, final = fit_resize_steps(host, steps)
        host.resize(*initial)

        def settled():
            return all(view._activity._submitted
                       and view._activity._target == (view.size(), view.devicePixelRatioF())
                       and not view._activity._pending and not view._waiting_for_frame
                       and not view._sync_timer.isActive() and not view._sync_dirty
                       for view in (a, b))

        wait_for_scene(settled, "同窗图表和蓝图首帧提交")
        QTest.qWait(65)
        assert host.size().toTuple() == initial and settled(), host.geometry()
        submissions = []
        drawn = {a: [], b: []}
        for i, view in enumerate((a, b)):
            view.frameSubmitted.connect(lambda index=i: submissions.append(index))
            def record(v, original=view._activity.painted):
                drawn[v].append((v.size().toTuple(), v._activity._dispatching))
                original(v)

            view._activity.painted = record
        for offset, size in enumerate(sizes, 1):
            submissions.clear()
            for view in (a, b):
                drawn[view].clear()
                view.paint_times.clear()
                assert not view._waiting_for_frame
            assert chart.set_stream_data(data + offset)
            b.update()
            host.resize(*size)
            if fixed:
                # 连续缩放不能反复延后固定视口的更新。
                host.resize(size[0] + 2, size[1] + 2)
                assert not a._activity._pending and not b._activity._pending
            wait_for_scene(lambda: set(submissions) == {0, 1} and settled(),
                           f"同窗缩放至 {size} 的两张新纹理提交")
            # 继续处理事件，捕获迟到的冗余绘制。
            QTest.qWait(65)
            requested = (size[0] + 2, size[1] + 2) if fixed else size
            assert host.size().toTuple() == requested, (requested, host.geometry(), host.frameGeometry())
            assert set(submissions) == {0, 1}
            assert a._prepared_size == a.size() == chart.size()
            assert b._scene_key.view[:2] == b.size().toTuple() == canvas.size().toTuple()
            indices, values = a._line_views[0]._renderer._gpu_entries
            assert np.array_equal(values, indices % 23 + offset)
            for view in (a, b):
                trace = (size, type(view), early, fixed, drawn[view], view.paint_times)
                assert len(view.paint_times) == len(drawn[view]) == 1, trace
                assert drawn[view][0][0] == view.size().toTuple(), trace
                assert not view._sync_timer.isActive() and not view._sync_dirty
                assert not view._waiting_for_frame
        if fixed:
            return
        # 已准备的版本还没画出时，即使尺寸变化也必须继续交付后来的写入。
        assert chart.set_stream_data(data + 10)
        a._sync_now()
        assert a._waiting_for_frame
        host.resize(*final)
        assert chart.set_stream_data(data + 30)
        wait_for_scene(settled, "尺寸变化期间的最新写入提交")
        assert host.size().toTuple() == final, (final, host.geometry())
        indices, values = a._line_views[0]._renderer._gpu_entries
        assert np.array_equal(values, indices % 23 + 30)
        assert not a._waiting_for_frame and not a._sync_dirty
    finally:
        for view in (chart._viewport, canvas._viewport):
            vars(view._activity).pop("painted", None)
        dispose(host)


@check("图表与蓝图同窗缩放各绘制一次新尺寸，旧帧未提交时保留同步")
def _():
    check_shared_resize()


@check("窗口先交付合成请求也不绘制旧尺寸，连续缩放仍刷新固定视口")
def _():
    check_shared_resize(early=True)
    check_shared_resize(early=True, fixed=True)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
