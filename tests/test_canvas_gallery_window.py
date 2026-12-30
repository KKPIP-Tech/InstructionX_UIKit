# -*- coding: utf-8 -*-
"""真实 Demo 图表页的首帧、快速切页、换肤和逐行滚动回归。"""

from collections import Counter
import os
from pathlib import Path
import sys
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 图表页 Canvas 客户区检查需要真实桌面")
    sys.exit(0)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import main as demo_entry  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtCore import QPoint, QRect, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QFontMetricsF  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.charts import ChartWidget  # noqa: E402
from InstructionX_UIKit.charts.canvas_map import CanvasComponentsChartViewport  # noqa: E402
from InstructionX_UIKit.charts.canvas_viewport import CanvasLineViewport  # noqa: E402
from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from demo.pages.charts import ChartDemoCard, MassiveDataDemo, MultiChartWallDemo  # noqa: E402
from tests.perf.native_screen import read_composed_client  # noqa: E402
from tests.perf.qt_frame_probe import position_window  # noqa: E402
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene, wait_for_worker  # noqa: E402
from tests.perf.qt_workspace import dispose, passive  # noqa: E402


def click_page(window, key):
    window._sidebar.reveal(key)
    item = window._sidebar._items[key]
    assert item.isVisible()
    window._sidebar._scroll.ensureWidgetVisible(item)
    QTest.mouseClick(item, Qt.LeftButton)
    assert window._current == key


def check_warning_label(pixels, chart, ratio):
    """命令中有完整字符串不代表所有字形都绘制，核对客户区首尾的实际墨迹。"""
    command = next(cmd for cmd in chart._viewport._component_scene.commands
                   if cmd[0] == "text" and cmd[1] == "警戒线 300")
    _, text, box, font, color, *_ = command
    width = QFontMetricsF(font).horizontalAdvance(text)
    patch = pixels[round(box.top() * ratio):round(box.bottom() * ratio),
                   round(box.left() * ratio):round(box.right() * ratio), :3]
    fg = np.array(color.getRgb()[:3])
    mask = np.max(np.abs(patch - fg), axis=2) < 56
    ink = np.flatnonzero(mask.any(axis=0))
    span = ink[-1] - ink[0] + 1 if ink.size else 0
    assert span >= .86 * width * ratio, (text, span, width * ratio)
    # 不能只检查两端，整片实心色块也能达到这个跨度。
    middle = mask[:, ink[0]:ink[-1] + 1]
    assert .055 < middle.mean() < .47, (text, middle.mean())
    for part in np.array_split(middle, 4, axis=1):
        assert part.any() and not part.all(), text
    print(f"[通过] {text} 客户区字形跨度 {span} 像素，预期约 {width * ratio:.1f}")


def inspect_rows(window, page, charts, stage):
    """只从顶层客户区取样，避免 chart.grab() 自己补绘而掩盖视口空白。"""
    wait_for_scene(lambda: all(c.anim.t == 1 and not c.anim.is_running() for c in charts),
                   f"{stage}的图表动画到达终帧")
    previous = None
    checked = 0
    for index, chart in enumerate(charts):
        top = chart.mapTo(page.widget(), QPoint()).y()
        if top != previous:
            previous = top
            page.verticalScrollBar().setValue(top - (page.viewport().height() - chart.height()) // 2)
            QTest.qWait(85)
            image = read_composed_client(window)
            ratio = image.width() / window.width()
        title = getattr(chart.parentWidget(), "title_text", type(chart.parentWidget()).__name__)
        identity = (stage, index, title)
        assert chart._ui_active and chart.isVisible(), identity
        assert chart.anim.t == 1 and not chart.anim.is_running(), (identity, chart.anim.t)
        assert isinstance(chart._viewport, CanvasComponentsChartViewport), identity
        assert chart._viewport.hasSharedPainter(), identity
        assert chart._viewport.paint_times and chart._viewport.sync_times, identity
        ancestor = chart.parentWidget()
        while ancestor is not page.viewport():
            box = QRect(chart.mapTo(ancestor, QPoint()), chart.size())
            assert ancestor.rect().contains(box), (identity, "图表被父容器裁剪", box)
            ancestor = ancestor.parentWidget()
        origin = chart.mapTo(page.viewport(), QPoint())
        assert page.viewport().rect().contains(QRect(origin, chart.size())), identity
        point = chart.mapTo(window, QPoint())
        patch_image = image.copy(round(point.x() * ratio), round(point.y() * ratio),
                                 round(chart.width() * ratio), round(chart.height() * ratio))
        pixels = np.frombuffer(patch_image.constBits(), dtype=np.uint8)
        pixels = pixels.reshape(patch_image.height(), patch_image.width(), 4)
        if any(comp.option_key == "timeline" for comp in chart.components) and "调整" in stage:
            check_warning_label(pixels, chart, ratio)
        # 忽略四边和左上角的标题。检查数据所在主体区域，避免只有图例时误通过。
        h, w = pixels.shape[:2]
        body = pixels[h // 8:-h // 6, w // 10:-w // 12, :3]
        count = np.count_nonzero(np.ptp(body, axis=2) > 35)
        assert count > body.shape[0] * body.shape[1] * 0.0005, (identity, "主体无数据色", count)
        checked += 1
    assert checked == len(charts)
    assert not any(v.isVisible() for v in window.findChildren(CanvasLineViewport))
    print(f"[通过] {stage}，{checked} 张图表均有数据图形")


def exercise_timeline(page, charts):
    """在实际客户区的年度图中点击原来与缩放滑块重叠的播放区域。"""
    chart = next(c for c in charts if any(
        item.option_key == "timeline" for item in c.components))
    page.verticalScrollBar().setValue(chart.mapTo(page.widget(), QPoint()).y() - 40)
    QTest.qWait(100)
    components = {item.option_key: item for item in chart.components}
    timeline, zoom = components["timeline"], components["dataZoom"]
    assert not timeline._band.intersects(zoom._h_start.adjusted(-6, -6, 6, 6))
    assert not timeline._band.intersects(zoom._track)
    for playing in (True, False):
        point = timeline._play_rect.center().toPoint() + QPoint(-2, 4)
        QTest.mouseClick(chart._viewport, Qt.LeftButton, Qt.NoModifier, point)
        assert timeline.playing == playing and zoom._drag is None
    QTest.mouseClick(chart._viewport, Qt.LeftButton, Qt.NoModifier,
                     timeline._node_pts[1].toPoint())
    QTest.qWait(850)
    assert next(item for item in chart.components if item.option_key == "timeline").current == 1
    assert chart.option()["series"][0]["data"] == chart.option()["options"][1]["series"][0]["data"]
    print("[通过] 时间轴播放、暂停和切换年份不触发滑块")


def exercise_controls(window, page, charts):
    """逐项改变参数，再在新配置下检查全部真实客户区。"""
    cards = page.findChildren(ChartDemoCard)
    assert len(cards) == 27
    changes = 0
    for card in cards:
        form = card.form if card.controls else card.panel.form
        assert form.controls
        for key, ctrl in form.controls.items():
            before = card.chart._opt_version
            if hasattr(ctrl, "currentIndex"):
                ctrl.setCurrentIndex(0 if ctrl.currentIndex() == ctrl.count() - 1
                                     else ctrl.count() - 1)
            elif hasattr(ctrl, "isChecked"):
                ctrl.setChecked(not ctrl.isChecked())
            else:
                ctrl.setValue(ctrl.minimum() if ctrl.value() == ctrl.maximum() else ctrl.maximum())
            assert card.chart._opt_version > before, (card.title_text, key)
            changes += 1
    QTest.qWait(850)
    inspect_rows(window, page, charts, f"27 张演示卡共调整 {changes} 项参数后")
    calendars = 0
    for card in cards:
        chart = card.chart
        coord = chart.primary_coord()
        if getattr(coord, "kind", None) != "calendar":
            continue
        calendars += 1
        assert coord.cell_size_opt == 18 and coord._bands >= 2
        labels = [cmd[1] for cmd in chart._viewport._static_scene.commands if cmd[0] == "text"]
        assert all(f"{i}月" in labels for i in range(1, 13))
        renderer = chart.series_renderers[0]
        assert len(renderer._cells) == len(renderer.data()) > 100
        for cell in renderer._cells:
            assert coord.rect.contains(cell["rect"])
            assert coord.date_at(cell["rect"].center()).isoformat() == cell["label"]
    assert calendars == 2


def exercise_live(window, page, massive, charts):
    """切页和最小化后检查采样、计时、绘制均回到同一会话。"""
    chart = massive.chart
    top = chart.mapTo(page.widget(), QPoint()).y()
    page.verticalScrollBar().setValue(top - (page.viewport().height() - chart.height()) // 2)
    QTest.qWait(120)
    massive.form.controls["live"].setChecked(True)
    try:
        session, sensor = massive._sess, massive._sensor
        assert session is not None and sensor is not None
        wait_for_worker(lambda: session.ring.total_written >= 64, "实时采集 64 点", 5000)
        assert session.ring.total_written >= 64 and sensor.isRunning()
        click_page(window, "tokens")
        paused, elapsed = session.ring.total_written, massive._live_elapsed()
        QTest.qWait(250)
        assert not sensor.isRunning() and not massive._fps_timer.isActive()
        assert not session._timer.isActive()
        assert session.ring.total_written == paused and massive._live_elapsed() == elapsed
        click_page(window, "charts")
        wait_for_worker(lambda: session.ring.total_written >= paused + 64,
                        "切回后再采集 64 点", 5000)
        assert session is massive._sess and sensor is massive._sensor and sensor.isRunning()
        assert massive._fps_timer.isActive() and session._timer.isActive()
        assert session.ring.total_written >= paused + 64 and massive._live_elapsed() > elapsed
        QTest.qWait(250)
        inspect_rows(window, page, [chart], "实时采集暂停并恢复后")
        window.showMinimized()
        paused, elapsed = session.ring.total_written, massive._live_elapsed()
        QTest.qWait(350)
        assert window.isMinimized() and all(not item._ui_active for item in charts)
        assert not sensor.isRunning() and not massive._fps_timer.isActive()
        assert not session._timer.isActive() and session.ring.total_written == paused
        assert massive._live_elapsed() == elapsed
        window.showNormal()
        QTest.qWait(450)
        assert massive._sess is session and session.ring.total_written > paused
        assert sensor.isRunning() and massive._fps_timer.isActive() and session._timer.isActive()
        inspect_rows(window, page, charts, "最小化并还原")
    finally:
        massive.stop()


def exercise_wall(window, reader, wall):
    """滚动页和多视口之间切换时，首帧就要可见。采集同一张客户区图，排除标题变化。"""
    def bodies():
        frame = read_composed_client(window)
        ratio = frame.width() / window.width()
        values = []
        for chart in wall.charts:
            origin = chart.mapTo(window, QPoint())
            tile = frame.copy(round(origin.x() * ratio), round(origin.y() * ratio),
                              round(chart.width() * ratio), round(chart.height() * ratio))
            h, w = tile.height(), tile.width()
            pixels = np.frombuffer(tile.constBits(), np.uint8).reshape(h, w, 4)
            values.append(pixels[h // 3:-h // 7, w // 9:-w // 9, :3].astype(np.int16))
        assert len(values) == 16
        return values

    for rate in (0, 1):
        wall.rate.setCurrentIndex(rate)
        wall.endpoint.setChecked(bool(rate))
        QTest.qWait(180)
        before = bodies()
        start = wall._phase
        wall.play_button.click()
        wait_for_worker(lambda: wall._phase > start + .6, "同屏图表更新")
        wall.play_button.click()
        QTest.qWait(180)
        for i, (left, right) in enumerate(zip(before, bodies(), strict=True)):
            moved = np.count_nonzero((np.abs(left - right) > 8).any(axis=2))
            assert moved > 12, (i, moved, "播放后曲线未更新")
        assert not wall.clock.isActive()
    wall.clear_button.click()
    QTest.qWait(120)
    assert not wall.charts and not wall.findChildren(ChartWidget)
    wall.load_button.click()
    QTest.qWait(350)
    inspect_rows(window, reader.wall_page, wall.charts, "同屏清空后重载")
    reader.directory.massive.click()
    QTest.qWait(280)
    reader.directory.wall.click()
    QTest.qWait(350)
    inspect_rows(window, reader.wall_page, wall.charts, "从巨量数据返回同屏")


def exercise(window):
    """由 main.py 创建应用、设置主题、显示窗口并进入正常事件循环。"""
    counts = Counter()
    invalid = []
    original = CanvasComponentsChartViewport.paint

    def observe(viewport, painter):
        chart = viewport._chart
        counts[id(chart)] += 1
        if (viewport._static_scene is None or not viewport._line_views
                or viewport._prepared_size != chart.size()
                or viewport._prepared_version != chart._opt_version):
            invalid.append({
                "图表": getattr(chart.parentWidget(), "title_text", ""),
                "绘制序号": counts[id(chart)], "父图可见": chart.isVisible(),
                "视口可见": viewport.isVisible(), "激活": chart._ui_active,
                "有静态层": viewport._static_scene is not None,
                "系列数": len(viewport._line_views),
                "已准备尺寸": viewport._prepared_size, "当前尺寸": chart.size(),
                "已准备版本": viewport._prepared_version, "当前版本": chart._opt_version,
            })
        original(viewport, painter)

    try:
        assert window.isVisible() and QTest.qWaitForWindowExposed(window, 2500)
        assert window.size().toTuple() == (1440, 900), window.size()
        with patch.object(CanvasComponentsChartViewport, "paint", observe):
            click_page(window, "charts")
            page = window._page_cache["charts"]
            reader = page.gallery.reader
            first = reader.panel.player.widget
            assert page.findChildren(ChartWidget) == [first]
            wait_for_scene(lambda: first.capabilities()["canvasActive"] and counts[id(first)],
                           "首张图使用直接视口")
            assert reader.massive is None and reader.wall is None
            page.gallery.directory.massive.click()
            massive = page.findChild(MassiveDataDemo)
            assert massive._loading.isVisible() and not massive.chart.isVisible()
            assert massive._worker is not None
            click_page(window, "tokens")
            assert not massive.chart._ui_active and not first._ui_active
            QTest.qWait(60)
            click_page(window, "charts")
            wait_for_worker(lambda: massive._ys is not None and massive._worker is None
                            and massive.chart.isVisible(),
                            "切回后巨量曲线入图")
            wait_for_scene(lambda: massive._res is not None and massive.chart._viewport._activity._submitted,
                           "首次曲线读数与画面提交")
            inspect_rows(window, reader.massive_page, [massive.chart], "首次后台生成曲线")
            assert massive._threaded_used and len(massive._ys) == 1_500_000
            assert massive._plot.geometry().bottom() < massive.panel.geometry().top()
            assert massive.rect().contains(massive._plot.geometry())
            sampled = massive.chart._perf_snapshot()["screen_points"]
            assert massive._res["points"] == sampled and 0 < sampled < massive._n
            assert f"采样后绘制点数 {sampled:,}" in massive.readout.text()
            window.navigate("charts#example/all")
            page = reader.compare
            charts = page.findChildren(ChartWidget)
            assert len(charts) == 27
            # 不等待动画完成便切出，恢复时逐行检查同屏对照中的视口。
            assert any(chart.anim.is_running() for chart in charts)
            click_page(window, "tokens")
            assert all(not c.anim.is_running() for c in charts)
            QTest.qWait(60)
            click_page(window, "charts")
            assert reader.compare.isVisible()
            # 等待场景同步后把尚未绘制的图带入客户区，仅由 Qt 的实际呈现触发首帧。
            for chart in charts:
                if not counts[id(chart)]:
                    view = chart._viewport
                    wait_for_scene(lambda: view._prepared_version == chart._opt_version
                                   and view._prepared_size == chart.size(), "首帧场景准备")
                    if view.visibleRegion().isEmpty():
                        page.ensureWidgetVisible(chart)
                    wait_for_scene(lambda: counts[id(chart)] > 0, "图表进入视口后的首帧")
            assert all(counts[id(c)] > 0 for c in charts)
            inspect_rows(window, page, charts, "快速离开后返回")
            exercise_timeline(page, charts)
            QTest.qWait(250)
            click_page(window, "tokens")
            ThemeManager.instance().toggle()
            QTest.qWait(100)
            click_page(window, "charts")
            QTest.qWait(350)
            window.resize(1100, 860)
            QTest.qWait(350)
            inspect_rows(window, page, charts, "隐藏时换肤并切换单列")
            reader.directory.massive.click()
            QTest.qWait(400)
            inspect_rows(window, reader.massive_page, [massive.chart], "窄屏重新采样")
            resized = massive.chart._perf_snapshot()["screen_points"]
            assert 0 < resized != sampled and resized == massive._res["points"]
            assert f"采样后绘制点数 {resized:,}" in massive.readout.text()
            assert massive._plot.geometry().bottom() < massive.panel.geometry().top()
            window.navigate("charts#example/all")
            window.resize(1440, 900)
            QTest.qWait(250)
            exercise_controls(window, page, charts)
            reader.directory.wall.click()
            wall = reader.wall_page.findChild(MultiChartWallDemo)
            assert len(wall.charts) == 16
            QTest.qWait(350)
            inspect_rows(window, reader.wall_page, wall.charts, "未手动刷新时的同屏首帧")
            wall.load_button.click()
            QTest.qWait(750)
            assert len(wall.charts) == 16
            inspect_rows(window, reader.wall_page, wall.charts, "同屏图表")
            window.resize(1080, 680)
            QTest.qWait(400)
            assert reader.wall_page.horizontalScrollBar().maximum() == 0
            assert reader.wall_page.verticalScrollBar().maximum() == 0
            inspect_rows(window, reader.wall_page, wall.charts, "窄窗十六图")
            exercise_wall(window, reader, wall)
            wall.clear_button.click()
            QTest.qWait(120)
            assert not wall.charts and not wall.findChildren(ChartWidget)
            window.resize(1440, 900)
            reader.directory.massive.click()
            QTest.qWait(400)
            exercise_live(window, reader.massive_page, massive, [massive.chart])
            window.navigate("charts#example/all")
            QTest.qWait(350)
            inspect_rows(window, page, charts, "还原后返回参数对照")
            assert not invalid, ("图表绘制时无数据或尺寸过期", invalid[:8])
            print(f"[通过] 检查 {sum(counts.values())} 次绘制，首帧、布局和换肤均有对应场景")
    finally:
        window.close()


def run_entry():
    """在能容纳默认客户区的屏幕上验证实际入口，保留原始窗口尺寸。"""
    create = demo_entry.MainWindow
    window = None
    finished = False

    def drive():
        nonlocal finished
        try:
            exercise(window)
            finished = True
        finally:
            QApplication.instance().exit(0 if finished else 1)

    def create_window():
        nonlocal window
        window = create()
        passive(window)
        # 光标若在窄竖屏，窗口会先被限制到该屏宽度，无法检查双列到单列的切换。
        target = max(QApplication.screens(), key=lambda screen: min(
            screen.availableGeometry().width() / window.width(),
            screen.availableGeometry().height() / window.height()))
        position_window(window, target, window.width(), window.height())
        QTimer.singleShot(0, window, drive)
        return window

    with checked_callbacks(), patch.object(demo_entry, "MainWindow", create_window):
        try:
            result = demo_entry.main()
            assert finished and result == 0, ("入口提前退出", result)
        finally:
            if window is not None:
                dispose(window)


if __name__ == "__main__":
    run_entry()
