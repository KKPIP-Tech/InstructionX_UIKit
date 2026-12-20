# -*- coding: utf-8 -*-
"""B2 蓝图 Demo 页自测（BP_SPEC §7 / §8）。

直接运行（无 pytest 依赖）::

    QT_QPA_PLATFORM=offscreen python tests/test_blueprint_demo.py

覆盖：
- 页面构建无异常（工具条 / 画布 / 属性面板齐备）；
- ≥12 种节点类型已注册（分类含 流程/输入/处理/模型/输出/工具）；
- 预置图：6 节点、≥5 边（exec 链 + image/tensor 数据边混排）；
- 「运行」模拟（delay_range 置零加速）推进后全部节点 done 且 elapsed_ms > 0，
  状态标签显示总耗时；
- 「单步」逐节点推进；「重置」回 idle；
- 属性面板编辑与 body_builder 控件均写回 node.properties；
- 保存 / 加载临时 JSON 和 to_dict/from_dict 往返；
- 亮 / 暗截图 tests/shots/blueprint_demo_*.png，退出码 0。
"""

import json
import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SHOTS = ROOT / "tests" / "shots"

_FAILURES = []


def check(name):
    """装饰器：登记一项检查，异常即记为失败。"""

    def deco(fn):
        try:
            fn()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()

    return deco


def assert_true(cond, msg=""):
    if not cond:
        raise AssertionError(f"断言失败 {msg}")


def assert_eq(actual, expected, msg=""):
    if actual != expected:
        raise AssertionError(f"{msg} 期望 {expected!r}，实际 {actual!r}")


from PySide6.QtWidgets import QApplication, QLabel, QSpinBox  # noqa: E402
from PySide6.QtCore import QPointF  # noqa: E402

app = QApplication.instance() or QApplication([])

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402

ThemeManager.instance().apply(app)

from InstructionX_UIKit.blueprint import NodeRegistry  # noqa: E402
from InstructionX_UIKit.blueprint.scene_snapshot import build_scene_snapshot  # noqa: E402
from demo.pages import blueprint as bp  # noqa: E402
from tests.perf.qt_window_check import wait_for_scene  # noqa: E402


def pump(ms=0):
    """推进事件循环约 ms 毫秒。"""
    deadline = time.monotonic() + ms / 1000.0
    while True:
        app.processEvents()
        if time.monotonic() >= deadline:
            break
        time.sleep(0.002)


def make_page():
    page = bp.create_page()
    page.resize(1280, 800)
    page.show()
    pump(60)
    return page


# ---------------------------------------------------------------------------
# 1. 页面构建与节点类型注册
# ---------------------------------------------------------------------------

@check("页面构建：工具条 / 画布 / 属性面板齐备")
def _():
    page = make_page()
    for attr in ("run_button", "step_button", "reset_button", "fit_button",
                 "save_button", "load_button", "status_label",
                 "canvas", "graph"):
        assert_true(getattr(page, attr, None) is not None, f"缺少 {attr}")
    assert_true(len(page.status_label.text()) > 0, "状态标签有初始文本")
    page.close()


@check("撤销、重做按钮跟随历史，本机快捷键先取消未提交的手势")
def _():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence
    from PySide6.QtTest import QTest

    page = make_page()
    canvas = page.canvas
    undo = QKeySequence(QKeySequence.StandardKey.Undo)
    redo = QKeySequence(QKeySequence.StandardKey.Redo)
    try:
        assert not page.undo_button.isEnabled() and not page.redo_button.isEnabled()
        node = page.graph.nodes()[1]
        widget = canvas.node_widget(node.id)
        origin = QPointF(node.pos)
        start = canvas.scene_to_view(origin)
        canvas._node_press(widget, start, Qt.NoModifier)
        canvas._drag_to(start + QPointF(25, 18))
        canvas._end_drag()
        moved = QPointF(node.pos)
        assert moved != origin and page.undo_button.isEnabled()
        page.undo_button.click()
        assert node.pos == origin and page.redo_button.isEnabled()
        page.redo_button.click()
        assert node.pos == moved
        canvas._node_press(widget, start, Qt.NoModifier)
        canvas._drag_to(start + QPointF(5, 6))
        QTest.keySequence(canvas, undo)
        assert canvas._drag is None and node.pos == moved
        QTest.keySequence(canvas, undo)
        assert node.pos == origin
        QTest.keySequence(canvas, redo)
        assert node.pos == moved
        page.section_switch.set_current(1, animate=False)
        assert page.undo_button.isHidden() and page.redo_button.isHidden()
        page.section_switch.set_current(0, animate=False)
        page.restore_preset()
        assert not page.undo_button.isEnabled() and not page.redo_button.isEnabled()
    finally:
        page.close()


@check("编辑工具：查找、分组、解组、六向对齐、网格吸附和撤销")
def _():
    page = make_page()
    canvas = page.canvas
    try:
        assert not page.group_button.isEnabled() and not page.snap_button.isEnabled()
        page.node_search.setText("CNN")
        page.find_button.click()
        assert canvas.selected_nodes() == [page.preset_ids[3]] and page.panel_form
        page.node_search.setText("不存在的标题")
        page.node_search.returnPressed.emit()
        assert "未找到" in page.status_label.text()
        assert canvas.selected_nodes() == [page.preset_ids[3]]
        page.node_search.setText("处理")
        matches = canvas.search_nodes("处理")
        assert len(matches) > 1
        for item in matches + [matches[0]]:
            page.node_search.returnPressed.emit()
            assert canvas.selected_nodes() == [item.id]
        canvas.select_nodes([page.preset_ids[0], page.preset_ids[4]])
        assert page.group_button.isEnabled() and page.align_button.isEnabled()
        page.group_button.click()
        group = page.graph.groups()[0]
        assert page.ungroup_button.isEnabled() and not page.group_button.isEnabled()
        page.ungroup_button.click()
        assert not page.graph.groups()
        page.undo_button.click()
        assert page.graph.groups() == [group] and page.ungroup_button.isEnabled()
        page.redo_button.click()
        before = page.graph.to_dict()
        for mode in range(6):
            page.align_mode.setCurrentIndex(mode)
            page.align_button.click()
            assert page.graph.to_dict() != before
            page.undo_button.click()
            assert page.graph.to_dict() == before
        for zoom in (0.25, 0.55, 1.0, 1.25, 2.5):
            canvas.set_zoom(zoom)
            page.snap_button.click()
            grid = canvas.visible_grid_size()
            assert 18 <= grid * zoom <= 72
            for nid in canvas.selected_nodes():
                pos = page.graph.node(nid).pos
                for v in (pos.x(), pos.y()):
                    assert abs(v / grid - round(v / grid)) < 1e-7
            page.undo_button.click()
        canvas.clear_selection()
        assert not any(button.isEnabled() for button in (
            page.snap_button, page.group_button, page.ungroup_button, page.align_button))
    finally:
        page.close()


@check("主窗口初次进入完整展示示例，说明页、属性面板及切页保留编辑视图")
def _():
    from demo.main_window import MainWindow

    for width, height in ((1440, 900), (1080, 680)):
        window = MainWindow()
        window.resize(width, height)
        window.show()
        window.navigate("blueprint")
        pump(260)
        page = window._page_cache["blueprint"]
        canvas = page.canvas
        try:
            assert canvas.isVisible() and not page.owner_canvas.isVisible()
            assert not page.graph.can_undo()
            assert canvas.height() > 0.65 * height
            assert page.panel.isVisible() == (width == 1440)
            for nid in page.preset_ids:
                assert canvas.rect().contains(canvas.node_widget(nid).geometry())
            assert canvas.node_widget(page.preset_ids[3])._body.isVisible()
            before = canvas.geometry()
            assert not page.grab().isNull() and before == canvas.geometry()
            page.panel_button.click()
            pump(80)
            assert page.panel.isVisible() == (width == 1080)
            page.panel_button.click()
            canvas.set_zoom(1.15)
            canvas.center_on(page.preset_ids[3])
            view = canvas.to_dict()["view"]
            page.section_switch.set_current(1, animate=False)
            pump(230)
            assert page.owner_canvas.isVisible() and not canvas.isVisible()
            assert not canvas._ui_active
            assert page.guide.horizontalScrollBar().maximum() == 0
            assert all(page.owner_canvas.rect().contains(page.owner_canvas.node_widget(n.id).geometry())
                       for n in page.owner_canvas.graph.nodes())
            page.section_switch.set_current(0, animate=False)
            window.navigate("tokens")
            window.navigate("blueprint")
            pump(230)
            assert canvas.isVisible() and canvas._ui_active
            assert canvas.to_dict()["view"] == view
            assert not page.owner_canvas._ui_active
        finally:
            window.close()
            window.deleteLater()
            pump(60)


@check("节点注册：≥12 类型，分类覆盖 流程/输入/处理/模型/输出/工具")
def _():
    reg = NodeRegistry.instance()
    specs = reg.specs()
    assert_true(len(specs) >= 12, f"已注册 {len(specs)} 种类型")
    for cat in ("流程", "输入", "处理", "模型", "输出", "工具"):
        assert_true(cat in reg.categories(), f"缺少分类 {cat}")
    for t in ("start", "load_image", "noise", "resize", "normalize",
              "gaussian_blur", "edge_detect", "cnn", "transformer",
              "fusion", "save_result", "log_output", "perf_probe"):
        assert_true(reg.spec(t) is not None, f"缺少类型 {t}")
    # ≥3 种带 body_builder
    with_body = [s.type_name for s in specs if s.body_builder is not None]
    assert_true(len(with_body) >= 3, f"body_builder 类型不足: {with_body}")


# ---------------------------------------------------------------------------
# 2. 预置图
# ---------------------------------------------------------------------------

@check("预置图：6 节点 ≥5 边（exec 链 + 数据引脚混排）")
def _():
    page = make_page()
    g = page.graph
    assert_eq(len(g.nodes()), 6, "预置节点数")
    assert_true(len(g.edges()) >= 5, "预置边数")
    exec_edges = data_edges = 0
    for e in g.edges():
        node = g.node(e.to_node)
        pin = next((p for p in node.inputs if p.id == e.to_pin), None)
        if pin is not None and pin.data_type == "exec":
            exec_edges += 1
        else:
            data_edges += 1
    assert_eq(exec_edges, 5, "exec 链 5 条边")
    assert_true(data_edges >= 4, "数据边（image/tensor 混排）")
    # exec 拓扑顺序 = 预置链
    assert_eq(bp.exec_order(g), page.preset_ids, "exec 拓扑序")
    page.close()


@check("节点视觉贡献：Demo 数据进入 QWidget 与 RHI 快照")
def _():
    page = make_page()
    cnn = page.graph.node(page.preset_ids[3])
    widget = page.canvas.node_widget(cnn.id)
    assert_true(widget is not None, "CNN 节点控件存在")
    assert_true(page.visual_registry.contribution(bp.DEMO_VISUAL_ID) is not None,
                "Demo 视觉贡献已注册")
    assert_true(widget._visual_widget is not None,
                "CNN 节点已创建视觉 QWidget")
    labels = widget._visual_widget.findChildren(QLabel)
    assert_true(any("Demo" in label.text() for label in labels),
                "Demo 视觉内容进入节点 QWidget")
    snapshot = build_scene_snapshot(page.canvas, 1.0)
    assert_true(not snapshot.image.isNull(), "RHI 快照非空")
    assert_eq(snapshot.image.size(), page.canvas.size(), "RHI 快照尺寸")
    page.close()


# ---------------------------------------------------------------------------
# 3. 运行模拟
# ---------------------------------------------------------------------------

@check("运行模拟：全部 done、elapsed_ms>0、状态标签显示总耗时")
def _():
    page = make_page()
    page.delay_range = (0, 0)  # 加速模拟
    page.run_all()
    pump(400)
    nodes = page.graph.nodes()
    assert_true(all(n.status == "done" for n in nodes),
                f"全部 done: {[n.status for n in nodes]}")
    assert_true(all(n.elapsed_ms is not None and n.elapsed_ms > 0
                    for n in nodes), "elapsed_ms>0")
    text = page.status_label.text()
    assert_true("总耗时" in text and "6" in text, f"状态标签: {text!r}")
    page.close()


@check("模拟：切页暂停、单步接管、拖动不重建表单、结构变化重置与空图保护")
def _():
    from PySide6.QtCore import Qt
    page = make_page()
    try:
        page.delay_range = (400, 400)
        canvas = page.canvas
        canvas.select_nodes([page.preset_ids[3]])
        form = page.panel_form
        page.run_all()
        page.section_switch.set_current(1, animate=False)
        assert page._paused_at is not None and not page._timer.isActive()
        pump(450)
        assert page._idx == 0 and page.graph.nodes()[0].status == "running"
        page.section_switch.set_current(0, animate=False)
        assert page._timer.isActive()
        page.hide()
        assert not page._timer.isActive()
        page.show()
        assert page._timer.isActive()
        target = canvas.node_widget(page.preset_ids[3])
        start = canvas.scene_to_view(target.node.pos)
        canvas._node_press(target, start, Qt.NoModifier)
        canvas._drag_to(start + QPointF(15, 6))
        canvas._end_drag()
        assert page._timer.isActive() and page.panel_form is form
        page.step_once()
        assert page._idx == 1 and not page._timer.isActive()
        page._complete_node()
        pump(440)
        assert page._idx == 1 and page.panel_form is form
        page.run_all()
        page.graph.remove_node(page.preset_ids[0])
        assert not page._timer.isActive() and not page._order
        page.graph.clear()
        page.step_once()
        page.run_all()
        assert "添加节点" in page.status_label.text() and not page._timer.isActive()
        page.restore_preset()
        page.run_all()
        edge = page.graph.edges()[0]
        assert page.graph.reconnect_edge(edge.id, to_node=page.preset_ids[2])
        assert not page._timer.isActive() and not page._order
        assert all(n.status == "idle" for n in page.graph.nodes())
    finally:
        page.close()


@check("单步推进与重置")
def _():
    page = make_page()
    page.delay_range = (0, 0)
    page.reset_run()
    g = page.graph
    for i in range(6):
        page.step_once()
        done = [n for n in g.nodes() if n.status == "done"]
        assert_eq(len(done), i + 1, f"第 {i + 1} 步后 done 数")
        assert_true(all(n.elapsed_ms is not None for n in done), "步进耗时")
    assert_true("总耗时" in page.status_label.text(), "单步完成状态")
    page.reset_run()
    pump(50)
    assert_true(all(n.status == "idle" for n in g.nodes()), "重置回 idle")
    assert_true(all(n.elapsed_ms is None for n in g.nodes()), "重置清耗时")
    page.close()


# ---------------------------------------------------------------------------
# 4. 属性编辑写回
# ---------------------------------------------------------------------------

@check("按下时选中目标，拖动不创建属性表单，结束、取消和收起重开时读取当前节点")
def _():
    from PySide6.QtCore import Qt

    page = make_page()
    canvas = page.canvas
    load, cnn = (page.graph.node(page.preset_ids[i]) for i in (1, 3))

    def press(node):
        point = canvas.scene_to_view(node.pos) + QPointF(38, 10)
        canvas._node_press(canvas.node_widget(node.id), point, Qt.NoModifier)
        assert canvas.selected_nodes() == [node.id] and page.snap_button.isEnabled()
        return point

    try:
        point = press(cnn)
        for step in range(1, 7):
            canvas._drag_to(point + QPointF(5 * step, 2 * step))
            pump(10)
            assert page.panel_form is None
        canvas._end_drag()
        pump(100)
        assert page._panel_node is cnn and page.panel_form
        current = page.panel_form
        canvas._drag_to(press(load) + QPointF(18, 3))
        assert page.panel_form is current and page._panel_node is cnn
        canvas._cancel_drag()
        assert page._panel_node is load and page.panel_form is not current
        page.panel_button.click()
        canvas._drag_to(press(cnn) + QPointF(28, 4))
        canvas._end_drag()
        pump(100)
        assert page.panel.isHidden() and page.panel_form is None
        page.panel_button.click()
        assert page.panel.isVisible() and page._panel_node is cnn and page.panel_form
        press(load)
        canvas._end_drag()
        assert page._panel_node is load
        canvas.clear_selection()
        assert page.panel_form is None
    finally:
        page.close()
        page.deleteLater()


@check("重命名请求立即把首个按键交给新标题框，取消时不写历史")
def _():
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    page = make_page()
    try:
        page.activateWindow()
        pump(25)
        page.graph.clear_history()
        for index in (3, 1, 2):
            if page.panel.isVisible():
                page.panel_button.click()
            node = page.graph.node(page.preset_ids[index])
            old = node.title
            page.canvas.setFocus()
            page.canvas.node_rename_requested.emit(node.id)
            edit = page.title_edit
            # 不推进事件循环，用真实焦点而非直接向期望的控件输入。
            assert edit.isVisible() and edit.hasFocus() and edit.selectedText() == old
            QTest.keyClicks(app.focusWidget(), "abc")
            assert edit.text() == "abc"
            QTest.keyClick(app.focusWidget(), Qt.Key_Escape)
            assert edit.text() == old and node.title == old and not page.graph.can_undo()
    finally:
        page.close()
        page.deleteLater()


@check("节点右键菜单从画布转发到 Demo，支持编辑、取消、撤销和定位属性")
def _():
    from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
    from PySide6.QtTest import QTest
    from InstructionX_UIKit.blueprint import NodeContextMenu

    page = make_page()
    page.activateWindow()
    assert QTest.qWaitForWindowActive(page, 2000)
    graph, canvas = page.graph, page.canvas
    node = graph.node(page.preset_ids[3])
    original = node.title
    graph.clear_history()
    if page.panel.isVisible():
        page.panel_button.click()

    def trigger(key, label):
        actions = []

        def select():
            menu = app.activePopupWidget()
            if not isinstance(menu, NodeContextMenu):
                return
            # 离屏窗口的激活事件可能晚于定时器。若在菜单真正出现前点击，
            # 它会在关闭后才抢走焦点。沿用下方的总超时保护。
            handle = menu.windowHandle()
            if (not handle or not handle.isExposed() or
                    (app.platformName() == "offscreen" and app.focusWindow() is not handle)):
                timer.start(10)
                return
            action = next((a for a in menu.actions() if a.text() == label), None)
            if action is None:
                menu.close()
                return
            actions.append(menu.node_id)
            QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(action).center())

        def dismiss():
            for menu in canvas.findChildren(NodeContextMenu):
                menu.close()

        timer = QTimer(page)
        timer.setSingleShot(True)
        timer.timeout.connect(select)
        guard = QTimer(page)
        guard.setSingleShot(True)
        guard.timeout.connect(dismiss)
        timer.start(40)
        guard.start(2000)
        QTest.mouseClick(canvas.node_widget(key), Qt.RightButton, pos=QPoint(20, 8))
        timer.stop()
        guard.stop()
        wait_for_scene(lambda: app.activePopupWidget() is None, "蓝图节点菜单关闭")
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert actions == [key] and not canvas.findChildren(NodeContextMenu)
        # 离屏插件有时关闭弹窗后不再激活宿主。只恢复活动窗口，由 Demo 选择焦点。
        if app.platformName() == "offscreen" and app.focusWindow() is not page.windowHandle():
            page.activateWindow()
        assert QTest.qWaitForWindowActive(page, 2000)
        if label == "重命名":
            wait_for_scene(lambda: page.title_edit is not None and page.title_edit.hasFocus(),
                           "菜单重命名请求将焦点交给标题框")
            assert page.title_edit.selectedText() == graph.node(key).title

    try:
        trigger(node.id, "重命名")
        assert page.panel.isVisible() and page.title_edit.hasFocus()
        assert page.title_edit.selectedText() == original
        form = page.panel_form
        page.title_edit.setText("  新标题  ")
        QTest.keyClick(page.title_edit, Qt.Key_Return)
        assert node.title == "新标题" and graph.undo() and not graph.can_undo()
        assert page.title_edit.text() == original
        assert graph.redo() and page.title_edit.text() == "新标题"
        trigger(node.id, "重命名")
        assert page.panel_form is form
        page.title_edit.setText("取消修改")
        QTest.keyClick(page.title_edit, Qt.Key_Escape)
        assert page.title_edit.text() == node.title == "新标题"
        trigger(node.id, "重命名")
        page.title_edit.setText("   ")
        page.node_search.setFocus()
        assert page.title_edit.text() == node.title == "新标题"
        trigger(page.preset_ids[1], "属性…")
        assert canvas.selected_nodes() == [page.preset_ids[1]] and page.panel_form
        assert not graph.rename_node("缺失", "标题")
        assert not graph.rename_node(node.id, node.title)
        assert graph.undo() and node.title == original and not graph.can_undo()
    finally:
        page.close()
        page.deleteLater()


@check("边的选择变化不重建节点表单，多选共用提示且旧表单按父子关系释放")
def _():
    from PySide6.QtCore import QEvent
    from shiboken6 import isValid

    page = make_page()
    try:
        canvas = page.canvas
        hint = page._panel_hint
        assert_true(hint.isVisible())
        canvas.select_nodes([page.preset_ids[3]])
        edit, form = page.title_edit, page.panel_form
        assert_true(form is not None and hint.isHidden())
        edit.setText("未提交")
        canvas._select_edge(page.graph.edges()[0].id, True)
        assert_true(page.title_edit is edit and page.panel_form is form)
        assert_eq(edit.text(), "未提交")
        canvas.select_nodes(page.preset_ids)
        assert_true(edit.parentWidget() is page._panel_host and edit.isHidden())
        assert_true(form.parentWidget() is page._panel_host and form.isHidden())
        assert_true(hint.isVisible() and "6 个节点" in hint.text())
        for _index in range(20):
            canvas.clear_selection()
            assert_true(page._panel_hint is hint and "单击节点" in hint.text())
            canvas.select_nodes(page.preset_ids[:3])
            assert_true("3 个节点" in hint.text())
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert_true(isValid(hint) and not isValid(edit) and not isValid(form))
        assert_eq(page._panel_host.layout().count(), 2)
    finally:
        page.close()


@check("属性面板：选中节点 → ParamForm 编辑写回 node.properties")
def _():
    page = make_page()
    cnn = next(n for n in page.graph.nodes() if n.type_name == "cnn")
    page.canvas.select_nodes([cnn.id])
    pump(30)
    assert_true(page.panel_form is not None, "属性表单已构建")
    spin = page.panel_form.controls.get("layers")
    assert_true(spin is not None, "layers 控件存在")
    spin.setValue(34)
    pump(20)
    assert_eq(cnn.properties["layers"], 34, "SpinBox 写回 properties")
    combo = page.panel_form.controls.get("channels")
    assert_true(combo is not None, "channels 控件存在")
    combo.setValue(128)
    pump(20)
    assert_eq(cnn.properties["channels"], 128, "channels 写回")
    visual = page.canvas.node_widget(cnn.id)._visual_widget
    assert "34" in visual.metrics.text() and "128" in visual.metrics.text()
    page.panel_form.controls["visual_note"].setText("<b>示例文本</b>")
    from PySide6.QtCore import Qt
    assert visual.note.textFormat() == Qt.PlainText
    assert visual.note.text() == "<b>示例文本</b>"
    # 取消选中 → 面板回到提示
    page.canvas.clear_selection()
    pump(20)
    assert_true(page.panel_form is None, "取消选中后面板复位")
    page.close()


@check("body_builder：节点体控件写回 node.properties")
def _():
    page = make_page()
    g = page.graph
    node = page.canvas.add_node_at("resize", QPointF(40, 560))
    pump(30)
    widget = page.canvas.node_widget(node.id)
    assert_true(widget._body is not None, "resize 有自定义节点体")
    spins = widget._body.findChildren(QSpinBox)
    assert_true(len(spins) >= 2, "宽 / 高 SpinBox 存在")
    spins[0].setValue(1024)
    pump(20)
    assert_eq(node.properties.get("width"), 1024, "body SpinBox 写回")
    from PySide6.QtWidgets import QComboBox, QSlider
    page.canvas.select_nodes([node.id])
    page.panel_form.controls["width"].setValue(880)
    assert_eq(spins[0].value(), 880)
    page.panel_form.controls["interpolation"].setCurrentIndex(2)
    assert_eq(widget._body.findChild(QComboBox).currentIndex(), 2)
    g.remove_node(node.id)
    for kind, key, cls, value in (("gaussian_blur", "radius", QSlider, 29),
                                  ("transformer", "layers", QSpinBox, 14)):
        node = page.canvas.add_node_at(kind, QPointF(40, 560))
        page.canvas.select_nodes([node.id])
        page.panel_form.controls[key].setValue(value)
        body = page.canvas.node_widget(node.id)._body
        assert_eq(body.findChild(cls).value(), value)
        g.remove_node(node.id)
    page.close()


@check("低缩放降级：zoom 0.5 隐藏节点体、zoom 1.0 恢复")
def _():
    from InstructionX_UIKit.blueprint.node_widget import BODY_MIN_ZOOM
    page = make_page()
    cnn = next(n for n in page.graph.nodes() if n.type_name == "cnn")
    widget = page.canvas.node_widget(cnn.id)
    assert_true(widget._body is not None, "cnn 有自定义节点体")
    page.canvas.set_zoom(1.0)
    pump(160)
    assert_true(widget._body.isVisible(), "zoom 1.0 体可见")
    full_h = cnn.size.height()
    page.canvas.set_zoom(0.5)  # < BODY_MIN_ZOOM
    pump(160)
    assert_true(0.5 < BODY_MIN_ZOOM, "0.5 低于阈值")
    assert_true(not widget._body.isVisible(), "zoom 0.5 体隐藏")
    assert_true(cnn.size.height() < full_h,
                "隐藏体后节点尺寸仅按标题 + 引脚计算")
    page.canvas.set_zoom(1.0)
    pump(160)
    assert_true(widget._body.isVisible(), "zoom 回升后体恢复")
    assert_true(abs(cnn.size.height() - full_h) < 1e-6, "尺寸还原")
    page.close()


# ---------------------------------------------------------------------------
# 5. 序列化：保存 / 加载 / 往返
# ---------------------------------------------------------------------------

@check("正文折叠与展开时，手势中和结算后的节点及连线索引与实际几何一致")
def test_zoom_body_index():
    from PySide6.QtCore import QRectF
    from InstructionX_UIKit.blueprint.node_widget import BODY_MIN_ZOOM

    page = bp.BlueprintDemoPage()
    canvas = page.canvas
    canvas.resize(1200, 800)
    widget = canvas.node_widget(page.preset_ids[3])
    canvas._viewport.supports_node_proxy = True
    canvas._viewport.live_node_children = True

    def check_geometry():
        for node in page.graph.nodes():
            assert_eq(canvas._spatial_index.rect(node.id), QRectF(node.pos, node.size))
        for edge in page.graph.edges():
            assert_eq(canvas._edge_spatial_index.rect(edge.id),
                      canvas.edge_widget(edge.id).bounding_rect())

    try:
        for gesture in (True, False):
            for zoom in (BODY_MIN_ZOOM - 0.01, BODY_MIN_ZOOM, 1.2):
                canvas._zoom = zoom
                canvas._view_changed(gesture=gesture)
                assert_eq(widget._body.isHidden(), zoom < BODY_MIN_ZOOM)
                check_geometry()
            canvas._settle_view_gesture()
            check_geometry()
        # 快照视口进入手势前，屏外节点的正文仍具备独立可见状态。
        canvas._viewport.live_node_children = False
        canvas._offset = QPointF(-3000, -3000)
        canvas._update_view()
        assert_true(widget.isHidden() and not widget._body.isHidden())
        canvas._zoom = BODY_MIN_ZOOM - 0.01
        canvas._view_changed(gesture=True)
        assert_true(widget._gesture_proxy)
        canvas._settle_view_gesture()
        assert_true(widget._body.isHidden() and widget._proxy_state)
        check_geometry()
    finally:
        page.close()
        page.deleteLater()


@check("序列化：视图与旧图恢复、无效文件与保存失败后保留原状态")
def _():
    page = make_page()
    data = page.canvas.to_dict()
    text = json.dumps(data, ensure_ascii=False)
    page.canvas.from_dict(json.loads(text))
    pump(30)
    # 节点 size 由 NodeWidget 按字体度量重算（重建时可能微调），
    # 往返相等断言剔除 size 字段（库行为，位置 / 引脚 / 属性必须一致）。
    def _strip_size(gdata):
        return {**gdata, "nodes": [{k: v for k, v in nd.items() if k != "size"}
                                   for nd in gdata["nodes"]]}
    assert_eq(_strip_size(page.canvas.graph.to_dict()),
              _strip_size(data["graph"]), "画布图往返相等（剔除 size）")
    assert_eq(len(page.graph.nodes()), 6, "往返后节点数")

    # 测试仅操作自己的临时目录，避免覆盖使用者同名的本地示例。
    from tempfile import TemporaryDirectory
    (ROOT / "temp").mkdir(exist_ok=True)
    temp = TemporaryDirectory(dir=ROOT / "temp")
    path = Path(temp.name) / "节点图.json"
    page._json_path = lambda save: str(path)
    try:
        page.canvas.set_zoom(1.35)
        page.canvas.center_on(page.preset_ids[3])
        view = page.canvas.to_dict()["view"]
        page.save_json()
        assert_true(path.exists(), "保存到临时目录")
        original = path.read_bytes()
        saved = json.loads(path.read_text(encoding="utf-8"))
        assert_eq(len(saved["graph"]["nodes"]), 6, "保存内容")
        page.graph.nodes()[0].properties["extra"] = set()
        page.save_json()
        assert "保存失败" in page.status_label.text() and path.read_bytes() == original
        page.canvas.set_zoom(0.5)
        page.graph.clear()
        pump(20)
        assert_eq(len(page.graph.nodes()), 0, "清空")
        page.load_json()
        pump(30)
        assert_eq(len(page.graph.nodes()), 6, "加载恢复节点")
        assert_eq(len(page.graph.edges()), 9, "加载恢复边")
        assert_eq(page.canvas.to_dict()["view"], view, "还原视角")
        page.canvas.select_nodes([page.preset_ids[3]])
        before = page.canvas.to_dict()
        page.delay_range = (5000, 5000)
        page.run_all()
        for bad in ("[]", "{", '{"graph": {}}', '{"nodes": [], "view": 3}'):
            path.write_text(bad, encoding="utf-8")
            page.load_json()
            assert "加载失败" in page.status_label.text()
            assert page.canvas.to_dict() == before
            assert page.canvas.selected_nodes() == [page.preset_ids[3]]
            assert page._timer.isActive()
        saved["graph"]["nodes"][3]["properties"]["layers"] = "无效"
        path.write_text(json.dumps(saved), encoding="utf-8")
        page.load_json()
        assert "加载失败" in page.status_label.text()
        assert page.canvas.to_dict() == before
        assert page._timer.isActive()
        path.write_text(json.dumps(before["graph"]), encoding="utf-8-sig")
        page.load_json()
        assert "已加载" in page.status_label.text()
        assert not page._timer.isActive()
    finally:
        temp.cleanup()
    page.close()


# ---------------------------------------------------------------------------
# 6. 截图：亮 / 暗
# ---------------------------------------------------------------------------

@check("截图：亮 / 暗 blueprint_demo_*.png 且主题差异生效")
def _():
    SHOTS.mkdir(parents=True, exist_ok=True)
    tm = ThemeManager.instance()
    tm.set_mode("light")
    tm.apply(app)
    page = make_page()
    page.delay_range = (0, 0)
    page.run_all()
    pump(300)
    # 低缩放下节点体自动隐藏（BODY_MIN_ZOOM），fit_view 全图无挤压重叠
    page.canvas.fit_view()
    pump(60)
    pm = page.grab()
    assert_true(pm.save(str(SHOTS / "blueprint_demo_light.png")), "亮截图保存")
    tm.set_mode("dark")
    tm.apply(app)
    pump(150)
    pm2 = page.grab()
    assert_true(pm2.save(str(SHOTS / "blueprint_demo_dark.png")), "暗截图保存")

    def avg_lum(pixmap):
        img = pixmap.toImage().scaled(64, 64)
        total = 0
        for x in range(img.width()):
            for y in range(img.height()):
                cc = img.pixelColor(x, y)
                total += (cc.red() + cc.green() + cc.blue()) / 3
        return total / (img.width() * img.height())

    assert_true(avg_lum(pm) - avg_lum(pm2) > 20, "亮暗主题像素差异")
    tm.set_mode("light")
    tm.apply(app)
    page.close()


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def main():
    print("== B2 蓝图 Demo 页自测 ==")
    print(f"\n共 {len(_FAILURES)} 项失败" if _FAILURES else "\n全部通过")
    for name in _FAILURES:
        print(f"  失败: {name}")
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
