# -*- coding: utf-8 -*-
"""PropertyEditorContribution 与 EditorContribution 生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:\\Windows\\Fonts")

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import (
    DockManager,
    EditorContribution,
    EditorContributionHost,
    EditorContributionRegistry,
    PropertyEditorContribution,
    PropertyEditorContributionHost,
    PropertyEditorContributionRegistry,
    TabWorkspace,
)


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def property_editor_registry_and_host() -> None:
    registry = PropertyEditorContributionRegistry()
    destroyed: list[str] = []
    registry.register(PropertyEditorContribution(
        "inspector",
        "属性编辑器",
        owner="sample",
        property_type="selection",
        area="right",
        factory=lambda context, parent: QLabel(context["text"], parent),
        destroy=lambda widget: destroyed.append(widget.text()),
        visible_when=lambda context: bool(context.get("visible")),
        enabled_when=lambda context: bool(context.get("enabled")),
    ))
    assert registry.property_editor_ids == ("inspector",)
    assert registry.owner_property_editor_ids("sample") == ("inspector",)
    assert registry.create("inspector", {"visible": False}) is None
    try:
        registry.register(PropertyEditorContribution(
            "inspector", "重复", factory=lambda _c, _p: QWidget()
        ))
    except ValueError:
        pass
    else:
        raise AssertionError("重复属性编辑器 ID 未被拒绝")

    window = QMainWindow()
    manager = DockManager(window, "property-editor-test")
    host = PropertyEditorContributionHost(manager, registry)
    context = {"visible": True, "enabled": False, "text": "当前选择"}
    assert host.mount("inspector", context)
    assert host.mounted_property_editor_ids == ("inspector",)
    assert manager.spec("inspector").panel_type == "selection"
    assert not host.widget("inspector").isEnabled()
    assert host.refresh("inspector", {"visible": True, "enabled": True})
    assert host.widget("inspector").isEnabled()
    assert not host.refresh("inspector", {"visible": False, "enabled": True})
    assert host.mounted_property_editor_ids == ()
    assert destroyed == ["当前选择"]
    registry.register(PropertyEditorContribution(
        "cleanup", "清理", owner="sample",
        factory=lambda _context, parent: QLabel("注销", parent),
        destroy=lambda widget: destroyed.append(widget.text()),
    ))
    assert host.mount("cleanup")
    assert registry.unregister("cleanup")
    assert host.mounted_property_editor_ids == ()
    assert destroyed == ["当前选择", "注销"]
    assert host.clear_owner("sample") == ()
    app = QApplication.instance()
    app.processEvents()
    window.close()


def editor_registry_and_host() -> None:
    registry = EditorContributionRegistry()
    destroyed: list[str] = []
    registry.register(EditorContribution(
        "document",
        "文档",
        owner="sample",
        editor_type="markdown",
        language="markdown",
        factory=lambda context, parent: QLabel(context["text"], parent),
        destroy=lambda widget: destroyed.append(widget.text()),
        visible_when=lambda context: bool(context.get("visible")),
        enabled_when=lambda context: bool(context.get("enabled")),
    ))
    assert registry.editor_ids == ("document",)
    assert registry.contribution("document").language == "markdown"
    assert registry.create("document", {"visible": False}) is None

    workspace = TabWorkspace()
    host = EditorContributionHost(workspace, registry)
    context = {"visible": True, "enabled": False, "text": "文档内容"}
    index = host.mount("document", context, select=True)
    assert index == 0
    assert host.mounted_editor_ids == ("document",)
    widget = host.widget("document")
    assert widget.property("uikeditorid") == "document"
    assert widget.property("uikeditortype") == "markdown"
    assert widget.property("uiklanguage") == "markdown"
    assert workspace.current_tab_id == "document"
    assert not widget.isEnabled()
    assert host.refresh("document", {"visible": True, "enabled": True})
    assert widget.isEnabled()
    assert workspace.remove_tab("document") is widget
    assert host.mounted_editor_ids == ()
    assert destroyed == ["文档内容"]
    assert host.unmount("document") is False
    registry.register(EditorContribution(
        "cleanup", "清理", owner="sample",
        factory=lambda _context, parent: QLabel("注销", parent),
        destroy=lambda editor: destroyed.append(editor.text()),
    ))
    assert host.mount("cleanup") == 0
    assert registry.unregister("cleanup")
    assert host.mounted_editor_ids == ()
    assert destroyed == ["文档内容", "注销"]
    assert registry.clear_owner("sample") == ("document",)
    workspace.close()


def invalid_contributions() -> None:
    for cls, kwargs in (
        (PropertyEditorContribution, {"property_editor_id": "", "title": "标题"}),
        (PropertyEditorContribution, {"property_editor_id": "id", "title": "标题", "area": "center"}),
        (EditorContribution, {"editor_id": "", "title": "标题"}),
        (EditorContribution, {"editor_id": "id", "title": "标题", "editor_type": " "}),
    ):
        try:
            cls(**kwargs)
        except ValueError:
            continue
        raise AssertionError(f"{cls.__name__} 非法元数据未被拒绝")
    try:
        PropertyEditorContribution("id", "标题", icon=object())
    except TypeError:
        pass
    else:
        raise AssertionError("属性编辑器非法图标未被拒绝")


def main() -> int:
    app = QApplication.instance() or QApplication([])
    check("属性编辑器注册与宿主生命周期", property_editor_registry_and_host)
    check("编辑器注册与宿主生命周期", editor_registry_and_host)
    check("属性编辑器和编辑器非法元数据", invalid_contributions)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
