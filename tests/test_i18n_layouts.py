# -*- coding: utf-8 -*-
"""逐项检查全部布局的内置文案、聊天操作、导航和重挂载。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import re
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from InstructionX_UIKit import layouts
from InstructionX_UIKit.components import Empty


def check_labels(layout):
    for child in [layout, *layout.findChildren(QWidget)]:
        for prop in ("text", "toolTip", "placeholderText", "accessibleName",
                     "accessibleDescription", "windowTitle"):
            getter = getattr(child, prop, None)
            if not callable(getter):
                continue
            try:
                text = getter()
            except TypeError:
                continue
            if isinstance(text, str):
                assert not re.search("[一-龥]", text), (type(layout), type(child), prop, text)


def main():
    root = QWidget()
    independent = QWidget()
    empty = Empty(parent=independent)
    set_language("en", root=root)
    independent.setParent(root)
    assert empty.description() == "No data"
    independent.setParent(None)
    assert empty.description() == "暂无数据"
    delete(independent)
    factories = [k for k in layouts.__all__ if k.startswith("create_")]
    assert len(factories) >= 13
    for name in factories:
        panel = getattr(layouts, name)(parent=root)
        check_labels(panel)
        set_language("zh", root=panel)
        set_language(None, root=panel)
        check_labels(panel)
        delete(panel)
    print(f"[通过] {len(factories)} 个布局的首次显示、动态切换和重新挂载")

    side = layouts.SidebarLayout(brand="调用方", parent=root)
    set_translations({"layout.expand": "Open", "layout.collapse": "Close"}, root=side)
    assert side._toggle.text() == "Close"
    side.toggle_sidebar()
    assert side._toggle.toolTip() == side._toggle.accessibleName() == "Open"
    set_translations(None, root=side)
    assert side._toggle.text() == "" and side._toggle.accessibleName() == "Expand navigation"
    assert side._brand.text() == "调用方"

    chat = layouts.ChatConversation(parent=root)
    chat.input_edit.setPlainText("草稿")
    first = chat.add_message("user", "用户")
    second = chat.add_message("assistant", "回答", info="自定义")
    chat.set_message_stats(second, tokens=17, speed=8.5, elapsed=2.0)
    user = chat._bubbles[first]
    user.start_edit("内容")
    assert user._action_buttons["edit"].toolTip() == "Edit"
    assert chat._stats_text(second) == "自定义 · About 17 tokens · 8.5 tok/s · Elapsed: 2.0s"
    set_language("zh_CN", root=root)
    set_translations({"chat.edit": "修改", "chat.send": "提交", "chat.tokens": "{tokens} 个"}, root=chat)
    assert user._action_buttons["edit"].accessibleName() == "修改"
    assert chat.send_button.text() == "提交" and "17 个" in chat._stats_text(second)
    set_translations({"chat.tokens": "", "chat.elapsed": "", "chat.separator": " | ",
                      "chat.speed": "{speed:.1f} units", "chat.copy": "Duplicate"}, root=chat)
    assert chat._stats_text(second) == "自定义 | 8.5 units"
    last = chat.add_message("user", "新消息")
    assert chat._bubbles[last]._action_buttons["copy"].toolTip() == "Duplicate"
    assert chat._stats_text(last) == ""
    assert chat.input_edit.toPlainText() == "草稿" and user.edit_text() == "内容"
    assert chat._messages[first]["content"] == "用户" and chat._messages[second]["content"] == "回答"
    delete(root)
    print("[通过] 折叠菜单、聊天工具提示、读屏、统计、消息与草稿保持")




if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
