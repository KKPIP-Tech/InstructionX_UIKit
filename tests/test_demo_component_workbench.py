# -*- coding: utf-8 -*-
"""从手册打开工作台，覆盖预览、布局与复制脚本。--desktop 单独检查真实屏幕与 QRhi。"""

import ast
import os
from pathlib import Path
import sys

if "--desktop" not in sys.argv:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QStyle, QStyleOptionSlider
from shiboken6 import isValid

from InstructionX_UIKit.blueprint import NodeRegistry
from InstructionX_UIKit.code_editor import CodeEditor
from InstructionX_UIKit.components import Button, CircleProgress, DataGrid, ProgressBar, Slider, Switch, Tree
from InstructionX_UIKit.theme import ThemeManager
from demo.main_window import MainWindow
from demo.manual.examples import lessons
from demo.pages.showcase_workbench import ShowcaseWorkbench, WorkbenchLauncher
from demo.workbench.window import ComponentWorkbench
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive, send_mouse


def settle():
    for _ in range(3):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def click(widget):
    QTest.mouseClick(widget, Qt.LeftButton)
    settle()


def drag_slider(slider, value):
    opt = QStyleOptionSlider()
    slider.initStyleOption(opt)
    rect = slider.style().subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, slider)
    shift = (slider.width() - rect.width()) * (value - slider.value())
    delta = QPoint(round(shift / (slider.maximum() - slider.minimum())), 0)
    start = slider.mapToGlobal(rect.center())
    send_mouse(slider, QEvent.MouseButtonPress, start)
    send_mouse(slider, QEvent.MouseMove, start + delta)
    send_mouse(slider, QEvent.MouseButtonRelease, start + delta)
    settle()


def check_progress(window):
    panel = window.inspector
    preview = window.preview.progress
    assert window.tabs.tab_ids == ("preview", "charts", "blueprint")
    assert window.tabs.current_tab_id == "preview" and window.preview.current == "progress"
    assert window.left.isVisible() and window.right.isVisible() and window.code.isVisible()
    assert preview.ring.value() == preview.slider.value() == preview.bar.value() == 47
    assert panel.diameter.value() == 148 and panel.stroke.value() == 12
    assert preview.findChild(CircleProgress) is preview.ring and preview.ring.width() == 148
    assert preview.findChild(Slider) is preview.slider and preview.findChild(ProgressBar) is preview.bar
    assert preview.slider.size_name() == preview.bar.size_name() == "lg"
    for control in (preview.slider, preview.bar):
        reference = type(control)(size="lg", parent=window)
        assert control.styleSheet() == reference.styleSheet()
        reference.deleteLater()
    assert window.code.toPlainText().count("value=47") == 3
    assert window.code.toPlainText().count('size="lg"') == 2
    assert preview.circle_card.width() < preview.slider_card.width()
    assert preview.circle_card.height() > preview.slider_card.height() + preview.bar_card.height()
    source = window.code.toPlainText()
    initial_size = window.size()
    window.resize(860, 540)
    settle()
    assert window.code.horizontalScrollBar().maximum() == 0
    assert window.code.toPlainText() == source and window.code.document().blockCount() == 6
    window.resize(initial_size)
    settle()
    assert window.code.toPlainText() == source
    for slider, target in ((panel.value, 32), (preview.slider, 77)):
        drag_slider(slider, target)
        assert abs(slider.value() - target) <= 1
        assert panel.value.value() == preview.ring.value() == preview.slider.value() == preview.bar.value()
        assert window.code.toPlainText().count(f"value={slider.value()}") == 3
    panel.value.setValue(77)
    click(panel.readonly)
    drag_slider(preview.slider, 10)
    assert preview.slider.value() == 77
    click(panel.readonly)
    old = preview.ring
    panel.diameter.setValue(158)
    panel.stroke.setValue(8)
    click(panel.colors.button(1))
    assert not isValid(old) and preview.ring.width() == 158
    assert 'width=158, stroke=8, status="success"' in window.code.toPlainText()
    click(panel.preview)
    assert preview.isHidden()
    click(window.preview.paused)
    assert preview.isVisible()
    click(window.bar.tools["theme"])
    assert ThemeManager.instance().mode == "dark"
    print("[通过] 首屏、窄屏折行、双向拖动、代码联动、形状、只读、暂停与换肤")


def check_layout(window):
    charts = window.contributions.widget("charts")
    assert len(charts.charts) == 4 and not any(chart.option() for chart in charts.charts)
    assert window.graph_page.canvas is None
    click(window.bar.tools["code"])
    assert not window.workspace.is_bottom_panel_visible()
    click(window.bar.tools["code"])
    QTest.mouseDClick(window.right, Qt.LeftButton, Qt.NoModifier, QPoint(82, 14))
    settle()
    assert window.right.isFloating()
    click(window.catalog.items["charts"])
    assert all(chart.isVisible() and chart.option() for chart in charts.charts)
    window.activateWindow()
    window.tabs.setFocus()
    settle()
    QTest.keyClick(window.tabs, Qt.Key_K, Qt.ControlModifier)
    settle()
    assert window.palette_window.isVisible()
    search = window.palette_window.search_input()
    search.setText("恢复")
    QTest.keyClick(search, Qt.Key_Return)
    settle()
    assert not window.palette_window.isVisible() and not window.shade.isVisible()
    assert not window.right.isFloating() and window.right.isVisible()
    assert window.preview.current == "progress" and window.tabs.current_tab_id == "preview"
    assert window.workspace.is_bottom_panel_visible() and window.inspector.value.value() == 77
    window.commands.execute("float")
    window.tabs.tabBar().moveTab(2, 0)
    window.workspace.restore_splitter_sizes((438, 161))
    click(window.catalog.items["blueprint"])
    canvas = window.graph_page.canvas
    assert len(canvas.graph.nodes()) == 8 and len(canvas.graph.edges()) == 10
    node = canvas.graph.nodes()[3]
    before = QPointF(node.pos)
    widget = canvas.node_widget(node.id)
    start = widget.mapToGlobal(QPoint(25, 7))
    end = start + QPoint(32, 12)
    send_mouse(widget, QEvent.MouseButtonPress, start)
    send_mouse(widget, QEvent.MouseMove, end)
    send_mouse(widget, QEvent.MouseButtonRelease, end)
    settle()
    assert node.pos != before
    saved = window.workspace.splitter_sizes()
    window.commands.execute("save")
    window.restore_default()
    settle()
    assert window.tabs.tab_ids[0] == "preview" and not window.right.isFloating()
    window.restore_preview()
    settle()
    assert window.right.isFloating() and window.tabs.tab_ids[0] == "blueprint"
    assert window.tabs.current_tab_id == "blueprint" and window.workspace.splitter_sizes() == saved
    window.restore_default()
    settle()
    print("[通过] 面板浮动、四图、命令搜索、蓝图节点拖动、布局保存与恢复")


def check_items(window):
    items = window.catalog.items
    click(items["button"])
    click(window.preview.currentWidget().findChild(Button))
    assert window.inspector.value.value() == 87
    click(items["switch"])
    click(window.preview.currentWidget().findChild(Switch))
    click(items["slider"])
    assert not window.preview.progress.slider.isEnabled()
    click(window.inspector.enabled)
    click(items["editor"])
    editor = window.preview.currentWidget().findChild(CodeEditor)
    editor.set_text("value = 91")
    click(items["tree"])
    tree = window.preview.currentWidget().findChild(Tree)
    tree.setCurrentItem(tree.topLevelItem(1).child(1))
    QTest.keyClick(tree, Qt.Key_Return)
    settle()
    assert window.preview.current == "grid"
    grid = window.preview.currentWidget().findChild(DataGrid)
    model = grid.model()
    row = next(i for i in range(model.rowCount()) if model.value(i, "id") == "charts")
    grid.setCurrentIndex(model.index(row, 1))
    QTest.keyClick(grid, Qt.Key_Return)
    settle()
    assert window.tabs.current_tab_id == "charts"
    click(items["editor"])
    assert editor.text() == "value = 91"
    print("[通过] 组件目录导航、按钮、开关、树、表格与独立草稿")


def check_manual():
    host = MainWindow()
    host.resize(1080, 680)
    host.show()
    settle()
    for query in ("宣传片", "Workspace", "00:33"):
        host._sidebar._search.setText(query)
        settle()
        assert "showcase_workbench" in [row.topic.key for row in host._sidebar._results]
    host._sidebar._results[0].click()
    settle()
    page = host._stack._current
    box = page.findChild(WorkbenchLauncher)
    assert host._current == "showcase_workbench" and box.open_button.isVisible()
    assert not page.findChild(ShowcaseWorkbench) and not page.findChild(ComponentWorkbench)
    assert page.horizontalScrollBar().maximum() == 0
    sample = page.article.sample
    count = len(NodeRegistry.instance().specs())
    click(box.open_button)
    window = host._example_runner.preview
    assert isinstance(window, ComponentWorkbench) and window.isVisible() and not window.en
    check_progress(window)
    sample.run.click()
    settle()
    assert host._example_runner.preview is window and window.inspector.value.value() == 77
    check_layout(window)
    check_items(window)
    window.close()
    settle()
    assert not isValid(window) and len(NodeRegistry.instance().specs()) == count
    box.language.set_current(1, animate=False)
    settle()
    sample.run.click()
    settle()
    english = host._example_runner.preview
    assert english.en and english.isVisible()
    assert english.inspector.value.value() == 47
    english.resize(860, 540)
    english.inspector.diameter.setValue(english.inspector.diameter.maximum())
    settle()
    progress = english.preview.progress
    caption = next(label for label in progress.circle_card.findChildren(QLabel)
                   if label.text().startswith("Update"))
    assert progress.ring.width() == 196 and progress.ring.geometry().bottom() < caption.y()
    source = lessons()["showcase_workbench"].source(runnable=True, english=True)
    sample.toggle.click()
    settle()
    assert sample.text.toPlainText() == source.rstrip()
    assert not any(isinstance(node, ast.ImportFrom) and
                   (node.level or (node.module or "").startswith("demo"))
                   for node in ast.walk(ast.parse(source)))
    namespace = {"__name__": "example"}
    exec(compile(source, "workbench.py", "exec"), namespace)
    copy = namespace["showcase_workbench"]()
    copy.show()
    settle()
    assert copy.en and copy.tabs.tab_ids == english.tabs.tab_ids
    dispose(copy)
    english.commands.execute("float")
    host.close()
    settle()
    assert not isValid(english) and not any(w.isVisible() for w in QApplication.topLevelWidgets())
    print("[通过] 专题替换、两处入口复用、中英文、独立脚本、浮窗与节点回收")


def check_desktop(app):
    """校验每块屏上的第一帧和拖出属性面板后的实际视口，不切换系统前台。"""
    from PySide6.QtCanvasPainter import QCanvasPainterWidget

    from tests.perf.qt_frame_probe import device_info
    from tests.perf.run_dock_interaction import drag, title

    assert app.platformName() not in ("offscreen", "minimal", "minimalegl")
    # PySide6 可能随上一个顶层窗口释放屏幕包装对象，每轮重新获取。
    for index in range(len(app.screens())):
        screen = app.screens()[index]
        area = screen.availableGeometry()
        window = ComponentWorkbench(english=bool(index % 2))
        passive(window)
        window.right.setAttribute(Qt.WA_ShowWithoutActivating)
        if screen is not app.primaryScreen():
            window.place_on_screen(screen)
        try:
            window.show()
            assert QTest.qWaitForWindowExposed(window, 5000)
            QTest.qWait(180)
            assert app.screenAt(window.frameGeometry().center()) is screen
            frame = window.frameSize() - window.size()
            for actual, desired, available, border, minimum in (
                (window.width(), 1240, area.width(), frame.width(), window.minimumWidth()),
                (window.height(), 659, area.height(), frame.height(), window.minimumHeight()),
            ):
                assert abs(actual - max(minimum, min(desired, available - border))) <= 2
            assert window.code.horizontalScrollBar().maximum() == 0
            handle = window.winId()
            drag_slider(window.inspector.value, 77)
            value = window.inspector.value.value()
            assert abs(value - 77) <= 1
            panel = window.right
            end = window.mapToGlobal(QPoint(window.width() + 140, window.bar.height()))
            positions = drag(panel, title(panel), end, lambda: panel.mapToGlobal(QPoint()).toTuple())
            assert panel.isFloating() and len(set(positions)) > 2
            for tab in ("charts", "blueprint"):
                window.select(tab)
                views = (window.contributions.widget(tab).charts if tab == "charts"
                         else [window.graph_page.canvas])
                for item in views:
                    viewport = item._viewport
                    assert isinstance(viewport, QCanvasPainterWidget)
                    wait_for_scene(lambda: viewport.isVisible() and viewport.paint_times, tab)
                    info = device_info(viewport)
                    assert min(info["target_pixels"]) > 0
                assert window.winId() == handle
            window.restore_default()
            settle()
            assert not panel.isFloating() and window.preview.progress.ring.value() == value
            print(f"[通过] {screen.name()}，{window.size().toTuple()}，"
                  f"缩放 {window.devicePixelRatioF()}，图表与蓝图 {info['api']}")
        finally:
            dispose(window)


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    ThemeManager.instance().set_mode("light")
    with checked_callbacks():
        if "--desktop" in sys.argv:
            check_desktop(app)
        else:
            check_manual()
            print("[跳过] 实际多屏定位、浮动和图表、蓝图设备需要 --desktop")
