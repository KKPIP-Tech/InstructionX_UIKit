# -*- coding: utf-8 -*-
"""WorkspaceView 与 BottomPanel 的容器、可见状态和所有权测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import BottomPanel, WorkspaceView


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def bottom_panel_content_and_state() -> None:
        content = QLabel("输出")
        panel = BottomPanel("输出", content)
        assert panel.title() == "输出"
        assert panel.content() is content
        assert panel.is_closable()
        visibility = []
        closed = []
        panel.visibility_changed.connect(visibility.append)
        panel.closed.connect(lambda: closed.append(True))
        panel.hide_panel()
        assert not panel.is_panel_visible()
        assert visibility == [False]
        assert closed == [True]
        replacement = QLabel("替换")
        old = panel.set_content(replacement)
        assert old is content and old.parent() is None
        assert panel.content() is replacement
        panel.deleteLater()

    def workspace_composition_and_ownership() -> None:
        workspace = WorkspaceView()
        workspace.resize(800, 600)
        workspace.tab_workspace.add_tab("doc", QLabel("文档"), "文档")
        assert workspace.tab_workspace.current_tab_id == "doc"
        content = QLabel("日志")
        assert workspace.set_bottom_panel(content, "日志") is None
        assert workspace.bottom_panel is not None
        assert workspace.bottom_panel.content() is content
        assert workspace.is_bottom_panel_visible()
        assert workspace.set_bottom_panel_visible(False) is False
        assert not workspace.is_bottom_panel_visible()
        assert workspace.set_bottom_panel_visible(True) is True
        assert workspace.restore_splitter_sizes((480, 120))
        assert not workspace.restore_splitter_sizes((1,))
        assert not workspace.restore_splitter_sizes("bad")
        removed = workspace.clear_bottom_panel()
        assert removed is content and removed.parent() is None
        assert workspace.bottom_panel is None
        assert workspace.splitter.count() == 1
        workspace.deleteLater()

    def replacement_and_validation() -> None:
        workspace = WorkspaceView()
        first = QLabel("第一")
        second = QLabel("第二")
        assert workspace.set_bottom_panel(first, "一") is None
        replaced = workspace.set_bottom_panel(second, "二", closable=False)
        assert replaced is first and first.parent() is None
        assert workspace.bottom_panel.title() == "二"
        assert not workspace.bottom_panel.is_closable()
        try:
            workspace.set_bottom_panel(object())
        except TypeError:
            pass
        else:
            raise AssertionError("非 QWidget 底部内容未被拒绝")
        workspace.clear_bottom_panel()
        workspace.deleteLater()

    check("底部面板内容和可见状态", bottom_panel_content_and_state)
    check("工作区组合和内容所有权", workspace_composition_and_ownership)
    check("面板替换和参数校验", replacement_and_validation)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
