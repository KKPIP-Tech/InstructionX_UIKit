# -*- coding: utf-8 -*-
"""蓝图菜单、两种绘制路径、搜索和图数据的语言边界。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from InstructionX_UIKit.blueprint import (
    BlueprintCanvas, BlueprintGraph, BlueprintNode, NodeContextMenu, NodeCreationMenu,
    NodeRegistry,
)
from InstructionX_UIKit.blueprint.canvas_scene import _node_content
from InstructionX_UIKit.blueprint.node_widget import format_elapsed


def main():
    host = QWidget()
    canvas = BlueprintCanvas(BlueprintGraph(), parent=host)
    node = canvas.add_node_at("start", QPointF(0, 0))
    widget = canvas.node_widget(node.id)
    actions = NodeContextMenu(node.id, canvas)
    create = NodeCreationMenu(canvas)
    create._rebuild()
    saved = canvas.graph.to_dict()
    assert widget._display_title() == node.title == "开始"
    set_language("en", root=host)
    assert widget._display_title() == widget._pin_label(node.outputs[0]) == "Start"
    assert actions.actions()[0].text() == "Rename"
    assert create.search_edit.placeholderText() == "Search nodes…"
    assert create.list.item(0).text() == "Flow"
    assert create.list.item(1).text().strip() == "Start"
    assert canvas.graph.to_dict() == saved
    assert NodeRegistry.instance().spec("start").title == "开始"

    set_translations({"blueprint.start": "Entry", "blueprint.start_output": "Next",
                      "blueprint.pin": "{type_name} / {name}"}, root=canvas)
    assert canvas.search_nodes("entry") == [node]
    create.search_edit.setText("entry")
    assert create.list.item(1).text().strip() == "Entry"
    widget._ensure_handles()
    assert [h.toolTip() for h in widget._handles.values()] == ["exec / Next"]
    commands = []
    _node_content(commands, widget)
    assert [cmd[1] for cmd in commands if cmd[0] == "text"] == ["Entry", "Next"]
    assert canvas.graph.rename_node(node.id, "发布")
    assert widget._display_title() == "发布"
    canvas.graph.undo()
    assert widget._display_title() == "Entry"
    assert canvas.graph.to_dict() == saved

    # 字典往返与真实 JSON 文件的语义一致，读入的标题属于调用方。
    original = BlueprintNode.from_dict(node.to_dict())
    assert type(original.title) is str and type(original.outputs[0].name) is str
    node.set_title("开始")
    assert widget._display_title() == "开始"
    set_language("en")
    assert NodeRegistry.instance().create("start").title == "Start"
    assert widget._display_title() == "开始"
    set_translations({"blueprint.elapsed_ms": "{ms:.0f} ms!"})
    assert format_elapsed(400) == "400 ms!"
    node.set_properties({"项目": "UIKit"})
    set_translations({"blueprint.property": "{value} ({name})"}, root=canvas)
    commands = []
    _node_content(commands, widget)
    assert "UIKit (项目)" in [c[1] for c in commands if c[0] == "text"]
    assert node.properties == {"项目": "UIKit"}
    delete(host)
    set_language(None)
    set_translations(None)
    print("通过：蓝图默认文案、菜单、搜索和图数据")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
