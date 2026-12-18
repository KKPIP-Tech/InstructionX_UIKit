# -*- coding: utf-8 -*-
"""编辑器语言服务的装卸、覆盖优先级、可见提示和释放回归。"""

import os
import sys
import traceback
from pathlib import Path
from threading import Thread

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit.code_editor import (
    CodeEditor, HighlightEngine, HighlightRule, LanguageProvider,
    completion_languages, completion_provider_for, language_for_file,
    language_provider_for, register_completion, register_language,
    register_language_provider, registered_languages, unregister_completion,
    unregister_language, unregister_language_provider,
)
from InstructionX_UIKit.theme import ThemeManager

app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)
failures = []


def case(name):
    def check(fn):
        try:
            fn()
            print(f"[通过] {name}")
        except Exception:
            traceback.print_exc()
            failures.append(name)
        finally:
            for language in ("rules", "python", "custom"):
                unregister_language_provider(language)
            unregister_completion("rules")
            unregister_language("custom")
            app.sendPostedEvents(None, QEvent.DeferredDelete)
    return check


def make_engine(document):
    return HighlightEngine(document, "rules", [HighlightRule(r"\bwhen\b", "keyword")])


def complete(prefix, line, col, language):
    return [{"label": "when", "insert": "when ", "detail": language}]


def hover(line, col):
    return f"第 {line} 行，第 {col} 列"


service = LanguageProvider("rules", (".rule", "RULE", "d.ts", ".py"),
                           make_engine, complete, hover)


@case("同时更新两个已打开的编辑器，卸载关闭实际补全和悬停，保留光标与撤销")
def live():
    editors = [CodeEditor(), CodeEditor()]
    changes = []
    for editor in editors:
        editor.set_language("rules")
        editor.language_changed.connect(changes.append)
        editor.resize(660, 420)
        editor.show()
        editor.set_text("when\n")
        editor.goto_line(2, 1)
        QTest.keyClicks(editor.text_area(), "wh")
    app.processEvents()
    register_language_provider(service)
    app.processEvents()
    assert "rules" in completion_languages() and "rules" in registered_languages()
    assert language_provider_for("rules") == service
    assert service.extensions == ("rule", "d.ts", "py")
    assert language_for_file("dir.with.dots/test.D.TS") == "rules"
    assert language_for_file("f.PY") == "rules"
    for editor in editors:
        assert editor.highlight_engine().language == "rules"
        assert editor.text_area().document().firstBlock().layout().formats()
        assert editor.completion_provider() is complete and editor.hover_provider() is hover
    editor._trigger_completion()
    assert editor.completion_popup().isVisible()
    assert editor.completion_popup().current_insert_text() == "when "
    editor._show_hover_at(editor.text_area().cursorRect().center())
    assert editor.hover_bubble().isVisible()
    assert editor.hover_bubble()._label.text() == "第 2 行，第 3 列"
    old = editor.highlight_engine()
    unregister_language_provider("rules")
    assert old.document() is None
    assert not editor.completion_popup().isVisible() and not editor.completion_popup().count()
    assert not editor.hover_bubble().isVisible()
    assert language_provider_for("rules") is None
    assert "rules" not in registered_languages() and "rules" not in completion_languages()
    assert language_for_file("f.PY") == "python" and language_for_file("f.d.TS") == "ts"
    assert changes == []
    for editor in editors:
        assert editor.highlight_engine() is None
        assert editor.cursor_position() == (2, 3) and editor.text() == "when\nwh"
        editor.text_area().undo()
        assert editor.text() == "when\n"
        editor.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not isValid(old) and not any(map(isValid, editors))
    register_language_provider(service)
    unregister_language_provider("rules")


@case("分项回调、实例回调和内置高亮可独立恢复")
def precedence():
    editor = CodeEditor()
    editor.set_language("python")
    first = editor.highlight_engine()
    default = completion_provider_for("python")
    register_language_provider(LanguageProvider("python", hover=hover))
    assert editor.hover_provider() is hover
    assert editor.highlight_engine() is first and editor.completion_provider() is default
    assert language_provider_for("python").engine_factory is not None
    unregister_language_provider("python")
    assert editor.highlight_engine() is first and editor.hover_provider() is None
    register_language_provider(service)
    editor.set_language("rules")

    def local(*args):
        return []

    def legacy(prefix, line, col):
        return []

    register_completion("rules", legacy)
    assert editor.completion_provider() is legacy
    assert language_provider_for("rules").completion is legacy
    editor.set_completion_provider(local)
    editor.set_hover_provider(local)
    assert editor.completion_provider() is local and editor.hover_provider() is local
    editor.set_completion_provider(None)
    editor.set_hover_provider(None)
    assert editor.completion_provider() is legacy and editor.hover_provider() is hover
    unregister_completion("rules")
    assert editor.completion_provider() is complete
    editor.set_completion_enabled(False)
    assert editor.completion_provider() is None
    register_completion("rules", legacy)
    unregister_language_provider("rules")
    editor.set_completion_enabled(True)
    assert editor.completion_provider() is legacy
    editor.deleteLater()


@case("扩展名遮盖、重注册、卸载顺序和旧接口生成器")
def mappings():
    register_language("custom", None, (ext for ext in [".PY", ".rule"]))
    assert language_for_file("file.py") == "custom"
    register_language_provider(service)
    assert language_for_file("file.py") == "rules"
    unregister_language_provider("rules")
    assert language_for_file("file.py") == "custom"
    register_language("custom", None, ["LOG"])
    assert language_for_file("file.py") == "python"
    assert language_for_file("file.log") == "custom"
    unregister_language("custom")
    assert language_for_file("file.log") == "log"
    assert language_for_file("file.rule") == "plain"


@case("拒绝非法注册、重复服务和后台线程卸载，原注册保持有效")
def validation():
    register_language_provider(service)
    for invalid in (lambda: LanguageProvider(" "), lambda: LanguageProvider("a", ("",)),
                    lambda: LanguageProvider("a", hover="错误回调"),
                    lambda: register_language_provider(None),
                    lambda: register_language_provider(LanguageProvider("rules"))):
        try:
            invalid()
        except (ValueError, TypeError):
            continue
        raise AssertionError("接受了无效服务")
    rejected = []

    def worker():
        try:
            unregister_language_provider("rules")
        except RuntimeError:
            rejected.append(True)

    thread = Thread(target=worker)
    thread.start()
    thread.join()
    assert rejected == [True] and language_provider_for("rules") == service


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if failures else 0)
