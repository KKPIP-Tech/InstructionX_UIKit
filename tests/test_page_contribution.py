# -*- coding: utf-8 -*-
"""页面 UI 贡献注册、工厂和 owner 生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import PageContribution, PageContributionRegistry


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

    def metadata_and_registration() -> None:
        events: list[tuple[str, str]] = []
        registry = PageContributionRegistry()
        registry.registered.connect(lambda page_id: events.append(("add", page_id)))
        registry.unregistered.connect(
            lambda page_id: events.append(("remove", page_id))
        )
        first = PageContribution(
            page_id="editor",
            title="编辑器",
            owner="plugin_a",
            version="2.1",
            icon="code",
            factory=lambda context, parent: QLabel(
                str(context["text"]), parent
            ),
            closable=False,
        )
        second = PageContribution(
            page_id="settings",
            title="设置",
            owner="plugin_b",
            factory=lambda _context, parent: QWidget(parent),
        )
        assert registry.register(first) is first
        assert registry.register(second) is second
        assert registry.page_ids == ("editor", "settings")
        assert registry.contribution("editor") is first
        assert registry.owner_page_ids("plugin_a") == ("editor",)
        assert registry.owner_page_ids("missing") == ()
        assert first.version == "2.1"
        assert first.icon == "code"
        assert not first.closable
        assert events == [("add", "editor"), ("add", "settings")]
        assert registry.unregister("settings")
        assert not registry.unregister("settings")
        assert events[-1] == ("remove", "settings")

    def visibility_creation_and_destroy() -> None:
        destroyed: list[QWidget] = []
        registry = PageContributionRegistry()
        contribution = PageContribution(
            page_id="conditional",
            title="条件页面",
            owner="plugin_a",
            factory=lambda context, parent: QLabel(context["title"], parent),
            destroy=destroyed.append,
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
        )
        registry.register(contribution)
        hidden = {"visible": False, "enabled": True, "title": "隐藏"}
        assert not registry.is_visible("conditional", hidden)
        assert registry.is_enabled("conditional", hidden)
        assert registry.create("conditional", hidden) is None

        context = {"visible": True, "enabled": False, "title": "内容"}
        assert registry.is_visible("conditional", context)
        assert not registry.is_enabled("conditional", context)
        parent = QWidget()
        widget = registry.create("conditional", context, parent)
        assert isinstance(widget, QLabel)
        assert widget.parent() is parent
        assert widget.text() == "内容"
        assert registry.destroy("conditional", widget)
        assert destroyed == [widget]
        assert not registry.destroy("missing", widget)

    def conflicts_and_invalid_factories() -> None:
        registry = PageContributionRegistry()
        try:
            registry.register(
                PageContribution("duplicate", "一", factory=lambda _c, _p: QWidget())
            )
            registry.register(
                PageContribution("duplicate", "二", factory=lambda _c, _p: QWidget())
            )
        except ValueError as exc:
            assert "已存在" in str(exc)
        else:
            raise AssertionError("重复页面 ID 未被拒绝")

        try:
            registry.register(PageContribution("no-factory", "缺失"))
        except ValueError as exc:
            assert "factory" in str(exc)
        else:
            raise AssertionError("缺失工厂未被拒绝")

        invalid = PageContribution(
            "invalid-result", "错误返回", factory=lambda _c, _p: object()  # type: ignore
        )
        registry.register(invalid)
        try:
            registry.create("invalid-result")
        except TypeError as exc:
            assert "QWidget" in str(exc)
        else:
            raise AssertionError("非 QWidget 工厂返回未被拒绝")

        try:
            registry.create("missing")
        except KeyError as exc:
            assert "未注册" in str(exc)
        else:
            raise AssertionError("未注册页面未抛出 KeyError")

    def owner_cleanup_is_idempotent() -> None:
        registry = PageContributionRegistry()
        for page_id, owner in (("a", "plugin_a"), ("b", "plugin_b"), ("c", "plugin_a")):
            registry.register(
                PageContribution(
                    page_id,
                    page_id,
                    owner=owner,
                    factory=lambda _context, parent: QWidget(parent),
                )
            )
        assert registry.clear_owner("plugin_a") == ("a", "c")
        assert registry.page_ids == ("b",)
        assert registry.clear_owner("plugin_a") == ()
        assert registry.clear_owner("plugin_b") == ("b",)
        assert registry.page_ids == ()
        try:
            registry.clear_owner(None)  # type: ignore[arg-type]
        except ValueError:
            pass
        else:
            raise AssertionError("None owner 未被拒绝")

    def invalid_metadata() -> None:
        for field in ("page_id", "title", "owner", "version"):
            values = {
                "page_id": "ok",
                "title": "标题",
                "owner": "owner",
                "version": "1.0",
            }
            values[field] = " "
            try:
                PageContribution(**values, factory=lambda _c, _p: QWidget())
            except ValueError:
                continue
            raise AssertionError(f"{field} 空值未被拒绝")

    check("元数据、注册顺序和 owner 查询", metadata_and_registration)
    check("可见性、工厂创建和显式销毁", visibility_creation_and_destroy)
    check("重复 ID、缺失工厂和返回类型诊断", conflicts_and_invalid_factories)
    check("owner 清理幂等", owner_cleanup_is_idempotent)
    check("元数据空值校验", invalid_metadata)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
