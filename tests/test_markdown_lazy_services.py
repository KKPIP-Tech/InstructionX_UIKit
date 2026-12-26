# -*- coding: utf-8 -*-
"""普通 Markdown 不启动重依赖，首个公式和图表按需连接渲染服务。"""

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QProcess, QThread
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.code_editor import MarkdownEditor
from InstructionX_UIKit.components.math_render import MathRenderHub
from InstructionX_UIKit.mermaid import MermaidRenderHub
from InstructionX_UIKit.theme import ThemeManager


def wait_for(app, ready):
    deadline = time.monotonic() + 35
    while not ready() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert ready(), "等待公式结果超时"


def check_recovery(app, hub):
    """中断正在处理的请求，校验完成信号、去重、重启和错误回退。"""
    completions = []

    def record(key):
        completions.append((key, QThread.currentThread() == app.thread()))

    connection = hub.image_ready.connect(record)
    try:
        worker = hub._worker
        assert worker.state() == QProcess.Running
        exits = QSignalSpy(worker.finished)
        restarts = QSignalSpy(worker.started)
        for _ in range(3):
            hub.request("interrupted", "x+1", "red", 12)
            hub.request("invalid", r"\nosuchfunction{x}", "red", 12)
            hub.request("valid", r"\frac{x}{2}", "blue", 12)

        # 子进程按行读取 JSON。仅将首包末尾的换行替换为等长空格，
        # 让真实管道完成写入，同时保证子进程在被中断前无法回传首条结果。
        write = worker.write

        def hold_first_line(packet):
            assert packet.endswith(b"\n") and packet.count(b"\n") == 1
            return write(packet[:-1] + b" ")

        hub._dispatch.stop()
        with patch.object(worker, "write", side_effect=hold_first_line) as send:
            hub._next()
            send.assert_called_once()
        wait_for(app, lambda: worker.bytesToWrite() == 0)
        assert hub._current == "interrupted" and not completions
        assert worker.state() == QProcess.Running and hub._watchdog.isActive()
        worker.kill()
        wait_for(app, lambda: not hub._pending)
        assert exits.count() == restarts.count() == 1
        assert completions == [("interrupted", True), ("invalid", True), ("valid", True)]
        assert not hub._queue and hub._current is None and not hub._watchdog.isActive()
        assert hub.is_failed("interrupted") and hub.is_failed("invalid")
        assert hub.get("valid") and hub.get("valid").devicePixelRatio() == 2
        assert worker.state() == QProcess.Running and worker.processId()
        assert "matplotlib" not in sys.modules
        print("[通过] 渲染进程中断后继续清空队列，无效公式不阻塞后续图片，完成信号仅在界面线程分发一次")
    finally:
        hub.image_ready.disconnect(connection)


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
        wait_for(app, lambda: not preview._pending_math)
        image = hub.get(key)
        assert not preview._pending_math and image and not image.isNull()
        assert image.devicePixelRatio() == 2 and image.hasAlphaChannel()
        assert "matplotlib" not in sys.modules
        pid = hub._worker.processId()
        assert pid and pid != os.getpid() and hub._worker.state() == QProcess.Running
        editor.set_markdown("# 复用相同公式\n\n$x^2 + y^2$")
        assert not preview._pending_math and preview._math_hub is hub
        assert MermaidRenderHub._instance is None
        assert hub._worker.processId() == pid
        print("[通过] 从源码切回预览才启动本地公式进程，透明双倍像素与缓存复用正常")
        check_recovery(app, hub)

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
        assert hub._worker.state() == QProcess.NotRunning
        assert not hub._pending and not hub._dispatch.isActive() and not hub._watchdog.isActive()


if __name__ == "__main__":
    main()
