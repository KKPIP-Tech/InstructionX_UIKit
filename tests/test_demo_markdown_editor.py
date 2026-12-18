# -*- coding: utf-8 -*-
"""Demo Markdown 编辑器入口回归。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demo.pages.code_editor import create_page


def main() -> int:
    app = QApplication.instance() or QApplication([])
    page = create_page()
    page.resize(1000, 800)
    page.show()
    app.processEvents()
    assert page.tabs.count() == 4
    editor = page.editor_demo.editor
    before = editor.text()
    page.editor_demo.btn_cursors.click()
    assert len(editor.multi_selections()) == 3
    QTest.keyClicks(editor.text_area(), "xyz")
    lines = before.split("\n")
    assert editor.text() == "\n".join([s + "xyz" for s in lines[:3]] + lines[3:])
    print("[通过] 代码编辑器多光标示例只在前三行末尾插入")
    assert page.tabs.tabText(3) == "Markdown 编辑器"
    assert page.markdown_demo.editor.markdown()
    page.markdown_demo.mode.setCurrentText("预览")
    app.processEvents()
    assert page.markdown_demo.editor.mode() == "preview"
    page.close()
    print("[通过] Demo Markdown 编辑器入口和模式切换")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
