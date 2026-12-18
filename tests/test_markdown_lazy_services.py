# -*- coding: utf-8 -*-
"""普通 Markdown 不启动重依赖，首个公式和图表按需连接渲染服务。"""

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.code_editor import MarkdownEditor
from InstructionX_UIKit.components.math_render import MathRenderHub
from InstructionX_UIKit.mermaid import MermaidRenderHub
from InstructionX_UIKit.theme import ThemeManager


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    editor = MarkdownEditor("# 标题\n\n一段普通文本。", mode="split")
    editor.show()
    app.processEvents()
    preview = editor.preview()
    assert MathRenderHub._instance is None and MermaidRenderHub._instance is None
    assert "matplotlib" not in sys.modules
    assert not any(key.startswith("PySide6.QtWebEngine") for key in sys.modules)
    print("[通过] 普通文本未导入 matplotlib 和 WebEngine，未创建公式或图表服务")
    editor.set_mode("source")
    editor.set_markdown(r"$x^2 + y^2$")
    app.processEvents()
    assert "matplotlib" not in sys.modules and MathRenderHub._instance is None
    editor.set_mode("preview")
    hub = MathRenderHub.instance()
    try:
        key = next(iter(preview._pending_math))
        deadline = time.monotonic() + 35
        while preview._pending_math and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        image = hub.get(key)
        assert not preview._pending_math and image and not image.isNull()
        assert image.devicePixelRatio() == 2 and image.hasAlphaChannel()
        assert "matplotlib" in sys.modules
        editor.set_markdown("# 复用相同公式\n\n$x^2 + y^2$")
        assert not preview._pending_math and preview._math_hub is hub
        assert MermaidRenderHub._instance is None
        print("[通过] 从源码切回预览才加载首个公式，透明双倍像素与缓存复用正常")

        editor.set_markdown("```mermaid\ngraph LR\nA-->B")
        assert MermaidRenderHub._instance is None
        # 离屏只验证请求归属，真实 WebEngine 与实时 SVG 由原生脚本另验。
        with patch.object(MermaidRenderHub, "request", autospec=True) as request:
            editor.set_markdown("```mermaid\ngraph LR\nA-->B\n```")
            assert request.call_count == 1
            assert preview._diagram_hub is MermaidRenderHub.instance()
            editor.set_markdown("普通文本")
            assert not preview._pending_diagrams and not preview._diagram_keys
        print("[通过] 只有闭合的 Mermaid 围栏请求渲染，替换文档后移除待处理键")
    finally:
        editor.close()
        editor.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        hub.shutdown(10)


if __name__ == "__main__":
    main()
