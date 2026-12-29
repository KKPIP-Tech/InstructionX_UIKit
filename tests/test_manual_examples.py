# -*- coding: utf-8 -*-
"""手册的条目和独立脚本必须提供同一组示例。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ast
import hashlib

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from demo.brand import BrandMark, window_icon
from demo.manual.examples import lessons
from demo.pages import NAV
from tests.perf.qt_window_check import checked_callbacks
from tests.medical_inputs import sample_root


def check_brand():
    mark = BrandMark()
    assert not window_icon().isNull()
    original = Path(__file__).resolve().parents[1] / "demo/assets/logo.png"
    assert hashlib.sha256(original.read_bytes()).hexdigest() == (
        "09be6d00997d63447c9f8e70bbd57476efbe6e095e06116d9d72262536543fe8"
    )
    for scale in (1, 1.25, 1.5, 2):
        image = QPixmap(mark.size() * scale)
        image.setDevicePixelRatio(scale)
        image.fill(Qt.transparent)
        mark.render(image)
        pixels = image.toImage()
        blue = pixels.pixelColor(round(mark.width() * scale / 4), pixels.height() // 2)
        assert blue.blue() > blue.red() and blue.alpha() == 255
    delete(mark)
    print("[通过] 品牌资源原文件和四档缩放绘制")


def check_example(key, lesson):
    assert lesson.build.__name__ == key
    assert min(map(len, (lesson.summary, lesson.action, lesson.note))) >= 10, key
    core = lesson.source()
    program = lesson.source(runnable=True)
    tree = ast.parse(program)
    assert all(
        not (node.module or "").startswith("demo")
        for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
    ), key
    definition = next(node for node in tree.body if isinstance(node, ast.FunctionDef))
    assert ast.dump(ast.parse(core)) == ast.dump(
        ast.Module(body=definition.body[:-1], type_ignores=[])
    ), key
    # 只运行版本库自带的示例，Demo 运行时不求值代码文本。
    namespace = {"__name__": "copied_sample"}
    exec(compile(program, f"<示例 {key}>", "exec"), namespace)
    options = {}
    if key.startswith("medical_") and "UIKIT_MEDICAL_SAMPLE_ROOT" in os.environ:
        options["root"] = sample_root()
    view = namespace[key](**options)
    host = namespace["_frame"](view) if lesson.framed else view
    try:
        assert isinstance(view, QWidget), key
        host.setAttribute(Qt.WA_ShowWithoutActivating)
        host.show()
        QApplication.processEvents()
        assert view.isVisible() and min(view.width(), view.height()) > 4, key
        assert host.width() >= 200 and host.height() >= 100, (key, host.size())
        if key == "i18n":
            from InstructionX_UIKit import translate
            from InstructionX_UIKit.components import Button, Empty, TextArea
            area, empty = view.findChild(TextArea), view.findChild(Empty)
            buttons = {button.text(): button for button in view.findChildren(Button)}
            area.setPlainText("No results")
            assert empty.description() == "No results"
            assert area._count_label.text() == "已输入 10 个字符"
            assert translate("empty.description") == "暂无数据"
            buttons["恢复默认"].click()
            assert empty.description() == "暂无数据" and area.toPlainText() == "No results"
            buttons["应用文案"].click()
            assert empty.description() == "No results"
            area.clear()
            assert empty.description() == "" and area._count_label.text() == "已输入 0 个字符"
        if key == "button":
            view.click()
            assert view.is_loading()
        if key == "icon_button":
            view.click()
            assert view.isChecked() and view.accessibleName() == "取消收藏"
        if key in {"drawer", "message", "notification", "steps", "tour"}:
            button = view.findChild(QPushButton)
            button.click()
            QApplication.processEvents()
            if key == "drawer":
                from InstructionX_UIKit.components import Drawer
                assert view.findChild(Drawer).isVisible()
            if key == "tour":
                from InstructionX_UIKit.components import Tour
                assert view.findChild(Tour).is_running()
            if key == "steps":
                from InstructionX_UIKit.components import Steps
                assert view.findChild(Steps).current() == 1
        if key == "missing_dock":
            view.centralWidget().click()
            assert not view.centralWidget().isEnabled()
        if key == "blueprint":
            assert len(view.graph.nodes()) == 2 and len(view.graph.edges()) == 1
        if key == "charts":
            assert view.option()["series"][0]["data"] == [3, 7, 5, 8, 11]
        if key == "trace_waterfall":
            from InstructionX_UIKit.components import TraceWaterfall
            trace = view.findChild(TraceWaterfall)
            for action in ["定位失败步骤", "取消定位", "追加记录"]:
                next(b for b in view.findChildren(QPushButton) if b.text() == action).click()
            assert len(trace.spans()) == 3 and trace.span("2").end == 3
        if key == "dot_flow":
            from InstructionX_UIKit.components import DotFlow, SegmentedControl, Slider
            flow = view.findChild(DotFlow)
            view.findChild(Slider).setValue(76)
            view.findChild(SegmentedControl).set_current(1)
            assert flow.current_step() == 4 and flow.progress() == 0.76
            assert flow.presentation() == "timeline"
    finally:
        host.close()
        delete(host)
        QApplication.processEvents()


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        check_brand()
        entries = lessons()
        expected = {key for _, _, pages in NAV for key, _, _ in pages}
        assert expected == set(entries), expected ^ set(entries)
        for key, lesson in entries.items():
            check_example(key, lesson)
        print(f"[通过] {len(entries)} 个独立脚本与核心代码一致，脱离手册创建窗口并显示")


if __name__ == "__main__":
    main()
