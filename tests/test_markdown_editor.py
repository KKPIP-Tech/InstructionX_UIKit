# -*- coding: utf-8 -*-
"""MarkdownEditor 源码、预览和模式切换测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.code_editor import MarkdownEditor


def main() -> int:
    app = QApplication.instance() or QApplication([])
    editor = MarkdownEditor("# 标题\n\n正文", mode="split")
    editor.resize(800, 400)
    editor.show()
    app.processEvents()
    assert editor.mode() == "split"
    assert editor.source_editor().language() == "markdown"
    assert editor.preview().markdown() == editor.markdown()

    changes: list[str] = []
    modes: list[str] = []
    editor.markdown_changed.connect(changes.append)
    editor.mode_changed.connect(modes.append)
    editor.source_editor().set_text("## 修改")
    assert editor.markdown() == "## 修改"
    assert changes == ["## 修改"]
    editor.set_mode("source")
    assert editor.source_editor().isVisible() and not editor.preview().isVisible()
    editor.set_mode("preview")
    assert not editor.source_editor().isVisible() and editor.preview().isVisible()
    assert modes == ["source", "preview"]
    editor.set_markdown("### 外部文本")
    assert editor.text() == "### 外部文本"
    editor.set_readonly(True)
    assert editor.is_readonly()
    for bad in ("bad", "", None):
        try:
            editor.set_mode(bad)
        except (TypeError, ValueError):
            pass
        else:
            raise AssertionError(f"非法模式未被拒绝: {bad!r}")
    editor.close()
    print("[通过] MarkdownEditor 源码、预览和模式切换")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
