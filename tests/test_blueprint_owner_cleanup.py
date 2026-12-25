# -*- coding: utf-8 -*-
"""NodeRegistry 精确 owner 清理和兼容注销语义测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.blueprint import NodeRegistry, register_node_type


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
    def exact_owner_cleanup() -> None:
        registry = NodeRegistry.instance()
        global_type = "uik_owner_cleanup_global"
        shared_type = "uik_owner_cleanup_shared"
        private_type = "uik_owner_cleanup_private"
        owner_a = "uik_owner_cleanup_a"
        owner_b = "uik_owner_cleanup_b"
        register_node_type(global_type, "全局", "测试")
        register_node_type(shared_type, "A", "测试", owner=owner_a)
        register_node_type(shared_type, "B", "测试", owner=owner_b)
        register_node_type(private_type, "私有", "测试", owner=owner_a)
        assert registry.clear_owner(owner_a) == (shared_type, private_type)
        assert registry.clear_owner(owner_a) == ()
        assert registry.spec(shared_type, owner=owner_a) is None
        assert registry.spec(private_type, owner=owner_a) is None
        assert registry.spec(shared_type, owner=owner_b).title == "B"
        assert registry.spec(global_type).title == "全局"
        assert registry.create(shared_type, owner=owner_b).type_name == shared_type
        try:
            registry.create(shared_type, owner=owner_a)
        except KeyError:
            pass
        else:
            raise AssertionError("清理后的 owner 仍可创建节点")
        registry.unregister(shared_type, owner=owner_b)
        registry.unregister(global_type)

    def reject_global_cleanup_and_keep_legacy_unregister() -> None:
        registry = NodeRegistry.instance()
        global_type = "uik_owner_cleanup_legacy"
        register_node_type(global_type, "旧语义", "测试")
        try:
            registry.clear_owner(None)
        except ValueError:
            pass
        else:
            raise AssertionError("clear_owner(None) 未被拒绝")
        assert registry.unregister(global_type, owner="missing-owner")
        assert registry.spec(global_type) is None

    check("节点类型精确 owner 清理", exact_owner_cleanup)
    check("拒绝清理全局并保持旧注销语义", reject_global_cleanup_and_keep_legacy_unregister)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
