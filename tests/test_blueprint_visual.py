# -*- coding: utf-8 -*-
"""GraphNodeVisualContribution 注册、状态和显式生命周期测试。"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.blueprint import (
    GraphNodeVisualContribution,
    GraphNodeVisualRegistry,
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


def main() -> int:
    node = SimpleNamespace(type_name="preview", enabled=True)

    def registration_and_queries() -> None:
        registry = GraphNodeVisualRegistry()
        registry.register(
            GraphNodeVisualContribution(
                "preview.card",
                "preview",
                "预览卡片",
                owner="plugin_a",
                version="1.2",
                icon="preview",
                factory=lambda current, parent: (current, parent),
                visible_when=lambda current: current.enabled,
                enabled_when=lambda current: current.enabled,
            )
        )
        assert registry.visual_ids == ("preview.card",)
        contribution = registry.contribution("preview.card")
        assert contribution is not None
        assert contribution.version == "1.2"
        assert contribution.is_visible(node)
        assert contribution.is_enabled(node)
        assert registry.is_visible("preview.card", node)
        assert registry.is_enabled("preview.card", node)
        assert registry.create("preview.card", node, "parent") == (node, "parent")

    def lifecycle_and_owner_cleanup() -> None:
        destroyed = []
        registry = GraphNodeVisualRegistry()
        for visual_id, owner in (("a.one", "a"), ("a.two", "a"), ("b.one", "b")):
            registry.register(
                GraphNodeVisualContribution(
                    visual_id,
                    "preview",
                    visual_id,
                    owner=owner,
                    factory=lambda current, parent: object(),
                    destroy=lambda visual, key=visual_id: destroyed.append(key),
                )
            )
        assert registry.owner_visual_ids("a") == ("a.one", "a.two")
        assert registry.destroy("a.one", object())
        assert destroyed == ["a.one"]
        assert registry.clear_owner("a") == ("a.one", "a.two")
        assert registry.clear_owner("a") == ()
        assert registry.visual_ids == ("b.one",)
        assert registry.destroy("a.two", object()) is False

    def conflicts_and_invalid_inputs() -> None:
        registry = GraphNodeVisualRegistry()
        contribution = GraphNodeVisualContribution(
            "preview.card", "preview", "预览", factory=lambda current, parent: None
        )
        registry.register(contribution)
        try:
            registry.register(contribution)
        except ValueError:
            pass
        else:
            raise AssertionError("重复视觉贡献 ID 未被拒绝")
        try:
            registry.create("preview.card", SimpleNamespace(type_name="other"))
        except ValueError:
            pass
        else:
            raise AssertionError("不匹配的节点类型未被拒绝")
        try:
            registry.register(
                GraphNodeVisualContribution(
                    "missing.factory", "preview", "缺少工厂"
                )
            )
        except ValueError:
            pass
        else:
            raise AssertionError("缺少工厂的贡献未被拒绝")
        try:
            registry.clear_owner(None)
        except ValueError:
            pass
        else:
            raise AssertionError("视觉贡献 clear_owner(None) 未被拒绝")

    def visibility_and_missing_queries() -> None:
        registry = GraphNodeVisualRegistry()
        registry.register(
            GraphNodeVisualContribution(
                "conditional",
                "preview",
                "条件视觉",
                factory=lambda current, parent: "created",
                visible_when=lambda current: False,
            )
        )
        assert registry.create("conditional", node) is None
        assert registry.is_visible("missing", node) is False
        assert registry.is_enabled("missing", node) is False
        try:
            registry.create("missing", node)
        except KeyError:
            pass
        else:
            raise AssertionError("未知视觉贡献未被拒绝")

    check("视觉贡献注册、查询和创建", registration_and_queries)
    check("显式销毁与 owner 清理", lifecycle_and_owner_cleanup)
    check("冲突、类型和非法输入", conflicts_and_invalid_inputs)
    check("可见性与缺失查询", visibility_and_missing_queries)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
