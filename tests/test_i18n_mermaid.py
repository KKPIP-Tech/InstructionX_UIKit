# -*- coding: utf-8 -*-
"""图示查看器工具栏在原生降级和实时 SVG 模式下均可定制。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import json
from PySide6.QtCore import QTimer
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from InstructionX_UIKit.mermaid import view as viewer


def check_canvas():
    original = viewer._webengine_ok
    viewer._webengine_ok = False
    try:
        view = viewer.MermaidView()
    finally:
        viewer._webengine_ok = original
    bar = view._toolbar
    assert bar.btn_reset.text() == "复位"
    set_translations({"mermaid.fit_button": "Fit to width", "mermaid.zoom_in_button": "Zoom",
                      "mermaid.zoom_out": "Reduce", "mermaid.failed": "Failure: {error}"},
                     root=view)
    assert bar.btn_fit.text() == "Fit to width" and bar.btn_zoom_in.icon().isNull()
    assert bar.btn_zoom_out.accessibleName() == bar.btn_zoom_out.toolTip() == "Reduce"
    messages = []
    view.render_failed.connect(messages.append)
    view._poll_timer = QTimer(view)
    view._poll_gen = view._render_gen
    view._on_poll_result(json.dumps({"ok": False, "reason": "svg_empty"}), view._poll_gen)
    assert messages == ["Failure: mermaid 产出 SVG 尺寸为零"]
    set_language("en", root=view)
    assert bar.btn_reset.text() == "Reset" and bar.btn_zoom_out.toolTip() == "Reduce"
    delete(view)
    print("[通过] 图示原生工具栏与错误文字")


def check_web():
    from tests.perf.qt_workspace import passive
    from PySide6.QtTest import QTest

    view = viewer.MermaidView("flowchart LR\n    A[用户文字] --> B[End]")
    passive(view)
    view.resize(720, 350)
    set_translations({"mermaid.reset_button": "Home"}, root=view)
    view.show()

    def query(source):
        results = []
        view._web.page().runJavaScript(source, results.append)
        for _ in range(100):
            if results:
                return results[0]
            QTest.qWait(30)
        raise AssertionError("查看器未返回结果")

    try:
        for _ in range(500):
            if view.web_active and view.natural_size().isValid():
                break
            QTest.qWait(50)
        assert view.web_active and view.natural_size().isValid()
        assert query("document.getElementById('tb-reset').textContent") == "Home"
        before = query("window.__uikViewer.zoomOut(); window.__uikViewer.state()")
        text = """Retour <b> & " ' \u2028"""
        set_translations({"mermaid.reset_button": text, "mermaid.reset": "Revenir",
                          "mermaid.fit_button": ""}, root=view)
        assert query("document.getElementById('tb-reset').textContent") == text
        assert query("document.getElementById('tb-reset').children.length") == 0
        assert query("document.getElementById('tb-reset').getAttribute('aria-label')") == "Revenir"
        assert query("document.getElementById('tb-fit').textContent") == ""
        assert query("window.__uikViewer.state()") == before
        assert "用户文字" in query("document.getElementById('wrapper').textContent")
    finally:
        view.close()
        delete(view)
    print("[通过] 独立 SVG 工具条纯文本更新，保留内容、平移和缩放")


def check_shared_errors():
    from InstructionX_UIKit.mermaid.hub import MermaidRenderHub
    hub = MermaidRenderHub.instance()
    original = viewer._webengine_ok
    viewer._webengine_ok = False
    hub._web_failed = True
    try:
        first, second = viewer.MermaidView(), viewer.MermaidView()
        set_translations({"mermaid.no_nodes": "Missing", "mermaid.failed": "{error}"}, root=first)
        set_language("en", root=second)
        code = "flowchart LR"
        style, pt = viewer._mermaid_style(), viewer._pt()
        key = hub.key_for(code, style, pt)
        try:
            hub.render_sync(code, style, pt)
        except ValueError as error:
            assert "流程图无任何节点" in str(error)
        else:
            raise AssertionError("无节点的流程图应报告错误")
        assert hub._error_for(key, first) == "Missing"
        assert hub._error_for(key, second) == "The flowchart contains no nodes"
        assert hub.last_error(key) == "流程图无任何节点"
        messages = []
        first.render_failed.connect(messages.append)
        first.set_code(code)
        assert messages == ["Missing"]
        set_translations({"mermaid.no_nodes": "", "mermaid.failed": "{error}"}, root=first)
        first._on_canvas_ready(key)
        assert messages == ["Missing", ""]
        delete(first)
        delete(second)
        print("[通过] 共享图示失败记录按实例生成提示，不保留异常堆栈")
    finally:
        hub.shutdown()
        viewer._webengine_ok = original


def main():
    check_canvas()
    if QApplication.platformName() not in ("offscreen", "minimal"):
        check_web()
    check_shared_errors()


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
