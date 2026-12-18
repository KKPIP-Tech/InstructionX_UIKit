# -*- coding: utf-8 -*-
"""MarkdownEditor 源码、预览和模式切换测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.code_editor import MarkdownEditor
from InstructionX_UIKit.components import MarkdownView


def check_lazy_preview(app):
    editor = MarkdownEditor("```mermaid\ngraph LR\n A-->B\n```", mode="source")
    editor.resize(900, 400)
    editor.show()
    app.processEvents()
    assert editor.source_editor().isVisible() and not editor.findChildren(MarkdownView)
    editor.source_editor().set_text("第一版")
    editor.set_markdown("第二版")
    assert not editor.findChildren(MarkdownView)
    assert "PySide6.QtWebEngineWidgets" not in sys.modules
    editor.set_mode("split")
    app.processEvents()
    preview = editor.preview()
    assert preview.isVisible() and preview.markdown() == "第二版"
    left, right = editor._splitter.sizes()
    assert abs(left - right) <= 1 and min(left, right) > 400
    editor._splitter.setSizes([530, 360])
    expected = editor._splitter.sizes()
    with patch.object(preview, "set_markdown", wraps=preview.set_markdown) as render:
        editor.set_mode("source")
        editor.source_editor().set_text("第三版")
        editor.source_editor().set_text("第四版")
        assert not preview.isVisible() and not render.called
        editor.set_mode("preview")
        render.assert_called_once_with("第四版")
        editor.set_mode("split")
        assert editor._splitter.sizes() == expected
        editor.hide()
        editor.set_markdown("第五版")
        assert render.call_count == 1
        editor.show()
        app.processEvents()
        assert render.call_count == 2 and editor.preview() is preview
        assert preview.markdown() == "第五版" and editor._splitter.sizes() == expected
        editor.set_mode("source")
        editor.set_markdown("第六版")
        assert editor.preview().markdown() == "第六版" and not preview.isVisible()
    editor.close()
    for mode in ("split", "preview"):
        hidden = MarkdownEditor("# 尚未显示", mode=mode)
        hidden.set_markdown("最终文本")
        assert not hidden.findChildren(MarkdownView)
        hidden.show()
        app.processEvents()
        assert hidden.preview().markdown() == "最终文本" and hidden.preview().isVisible()
        assert hidden.source_editor().isVisible() == (mode == "split")
        hidden.close()
    print("[通过] 源码与隐藏状态不渲染，首次预览、最新文本及手动分栏比例保持")


def main() -> int:
    app = QApplication.instance() or QApplication([])
    check_lazy_preview(app)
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
