# -*- coding: utf-8 -*-
"""核对组件入口、用法示例，以及拆出的两个独立页面交互。"""

import inspect
import os
from pathlib import Path
import sys
import tomllib

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget
from shiboken6 import delete

from demo.main_window import MainWindow
from demo.pages import NAV, NEW_COMPONENTS, USAGE
from InstructionX_UIKit import __version__, components
from InstructionX_UIKit.components import CircleProgress, DoubleSpinBox, SegmentedControl, Slider
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def check_catalog():
    pages = [(key, title) for _, _, group in NAV for key, title, _ in group]
    assert len({key for key, _ in pages}) == len(pages)
    docs = (ROOT / "docs/USAGE.md").read_text(encoding="utf-8")
    widgets = [name for name, obj in vars(components).items()
               if not name.startswith("_") and inspect.isclass(obj)
               and issubclass(obj, QWidget)]
    assert len(widgets) >= 70
    count = f"{len(widgets)} 个 QWidget 组件"
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert count in meta["project"]["description"], "项目描述的组件数未随导出更新"
    for path, content in (("README.md", (ROOT / "README.md").read_text(encoding="utf-8")),
                          ("docs/USAGE.md", docs)):
        assert count in content.partition("\n## ")[0], f"{path} 简介的组件数未随导出更新"
    english = (ROOT / "README.en.md").read_text(encoding="utf-8")
    assert f"{len(widgets)} QWidget components" in english.partition("\n## ")[0]
    for name in widgets:
        keys = [key for key, title in pages if title.split()[0] == name]
        assert len(keys) == 1, (name, keys)
        assert name in USAGE[keys[0]] and name in docs, name
    print(f"[通过] {len(widgets)} 个公开组件的独立入口、用法及手册，{len(pages)} 个页面键唯一")


def check_version(window):
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    versions = [pkg["version"] for pkg in lock["package"] if pkg["name"] == meta["name"]]
    assert versions == [meta["version"]], "锁文件与项目版本不一致"
    release, _, alpha = meta["version"].partition("a")
    assert alpha.isdecimal() and __version__ == f"alpha-v{release}"
    caption = f"alpha v{release}"
    labels = [label for label in window.findChildren(QLabel) if label.text() == caption]
    assert len(labels) == 1 and labels[0].isVisible(), caption
    assert labels[0].width() >= labels[0].fontMetrics().horizontalAdvance(caption)
    print(f"[通过] 项目、锁文件、包和手册顶栏版本同步，显示为 {caption}")


def check_search(window):
    sidebar = window._sidebar
    edit = sidebar._search
    initial = set(window._page_cache)
    assert initial == {"home"}

    def visible_keys():
        return {key for key, item in sidebar._items.items() if not item.isHidden()}

    def check_search_row(searching):
        for button in sidebar.findChildren(QAbstractButton):
            assert not button.text().startswith("新增组件") and button.text() != "查看全部"
        assert sidebar._count.isVisible() == searching
        assert sidebar._fold_all.isVisible() != searching
        assert sidebar._fold_all.accessibleName() == sidebar._fold_all.text()
        assert sidebar._scroll.y() == list_top

    list_top = sidebar._scroll.y()
    check_search_row(False)
    assert sidebar._fold_all.text() == "全部展开"
    assert not visible_keys()
    QTest.mouseClick(sidebar._fold_all, Qt.LeftButton)
    all_keys = visible_keys()
    assert all_keys == set(sidebar._items)
    assert sidebar._fold_all.text() == "全部收起"
    expected = {
        "TraceWaterfall",
        "AttachmentComposer",
        "DotFlow",
        "HoldToButton",
        "DataGrid", "TreeTable", "PropertyGrid", "FilterPanel", "DataInspector",
        "LogViewer", "TaskPanel", "WorkspaceView", "TabWorkspace", "BottomPanel",
        "FloatingPanel", "CommandPalette", "JsonEditor", "MarkdownEditor",
        "DockManager", "AutoHideDockWidget", "MissingDockPanel", "LinePrimitiveView", "SpatialView",
    }
    instruments = {title.split()[0] for category, _, pages in NAV if category == "flight_instruments"
                   for _, title, _ in pages}
    assert "Attitude" in instruments and not instruments.intersection(expected)
    expected.update(instruments)
    media = {title.split()[0] for category, _, pages in NAV if category == "advanced_media"
             for _, title, _ in pages if title.split()[0] in vars(components)}
    assert "VideoViewer" in media and not expected.intersection(media)
    expected.update(media)
    assert len(NEW_COMPONENTS) == len(expected) and set(NEW_COMPONENTS.values()) == expected
    for keyword in ("新增组件", "本轮新增", "新增"):
        edit.setText(keyword)
        QApplication.processEvents()
        check_search_row(True)
        assert visible_keys() == set(NEW_COMPONENTS)
        assert sidebar._count.text() == f"{len(expected)} 个条目"
    assert {header.group.key for header, _, _ in sidebar._categories if header.isVisible()} == {
        "actions", "advanced", "advanced_media", "data_views", "workspaces", "flight_instruments",
    }
    ThemeManager.instance().toggle()
    QApplication.processEvents()
    check_search_row(True)
    assert visible_keys() == set(NEW_COMPONENTS)
    QTest.keyClick(edit, Qt.Key_Escape)
    QApplication.processEvents()
    check_search_row(False)
    assert visible_keys() == all_keys and not edit.text()
    QTest.mouseClick(sidebar._fold_all, Qt.LeftButton)
    assert not visible_keys() and sidebar._fold_all.text() == "全部展开"
    QTest.mouseClick(sidebar._fold_all, Qt.LeftButton)
    assert visible_keys() == all_keys
    for key, name in NEW_COMPONENTS.items():
        edit.setText(f" {name.swapcase()} ")
        assert visible_keys() == {key}, name
        assert name in sidebar._items[key].accessibleName() and name in USAGE[key]
    for key, name in (("charts", "ChartWidget"), ("blueprint", "BlueprintCanvas"),
                      ("code_editor", "CodeEditor"), ("line_primitive", "QRhi 折线图元")):
        edit.setText(name)
        assert key in visible_keys()
    for category, _, pages in NAV:
        if category != "layouts":
            continue
        for key, _, _ in pages:
            edit.setText(key.replace("_", ""))
            assert key in visible_keys(), key
    edit.setText("不会匹配的页面")
    QTest.keyClick(edit, Qt.Key_Return)
    assert sidebar._empty.isVisible() and window._current == "home"
    assert set(window._page_cache) == initial
    for name, key in (("trace-waterfall", "trace_waterfall"),
                      ("attachment-composer", "attachment_composer"),
                      ("dot-flow", "dot_flow"),
                      ("hold-to-delete", "hold_to_button"), ("SpinBox", "spin_box"), ("Tree", "tree"),
                      ("Table", "table"), ("CircleProgress", "circle_progress")):
        edit.setText(name)
        QTest.keyClick(edit, Qt.Key_Return)
        QApplication.processEvents()
        assert window._current == key, (key, window._current)
    edit.clear()
    ThemeManager.instance().toggle()
    assert visible_keys() == all_keys and not sidebar._empty.isVisible()
    print(f"[通过] 精确筛选新增 {len(expected)} 页、布局和旧标题搜索、懒加载、亮暗切换与回车跳转")


def check_pages(window):
    window.navigate("double_spin_box")
    page = window._page_cache["double_spin_box"]
    boxes = page.findChildren(DoubleSpinBox)
    assert len(boxes) == 5 and sum(box.isEnabled() for box in boxes) == 4
    rate = next(box for box in boxes if box.accessibleName() == "播放倍速")
    assert rate.singleStep() == 0.25 and rate.value() == 1.25
    rate.stepUp()
    assert any("40.0 秒" in label.text() for label in page.findChildren(QLabel))
    rate.setValue(0)
    assert rate.value() == 0.25
    assert any("240.0 秒" in label.text() for label in page.findChildren(QLabel))
    window.navigate("circle_progress")
    page = window._page_cache["circle_progress"]
    ring = page.findChild(CircleProgress)
    state = page.findChild(SegmentedControl)
    slider = page.findChild(Slider)
    for value in (0, 50, 100):
        slider.setValue(value)
        assert ring.value() == value
        for i, status in enumerate(("normal", "success", "warning", "error")):
            state.set_current(i, animate=False)
            assert ring.status() == status and ring.value() == value
    window.navigate("double_spin_box")
    assert rate.value() == 0.25 and rate.isVisible()
    print("[通过] 小数步进、下限、环形进度与四种状态可独立调整，切页保存输入")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    check_catalog()
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1280, 820)
    window.show()
    app.processEvents()
    try:
        check_version(window)
        check_search(window)
        check_pages(window)
    finally:
        window.close()
        delete(window)
        app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
