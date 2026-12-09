# -*- coding: utf-8 -*-
"""LayoutPersistence 版本迁移接口测试。"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import LayoutPersistence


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
    def migration_round_trip() -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            path.write_text(
                json.dumps(
                    {
                        "workspace_id": "main",
                        "layout_version": 0,
                        "panels": [{"id": "explorer", "area": "left"}],
                    }
                ),
                encoding="utf-8",
            )

            def migrate_v0(payload):
                migrated = dict(payload)
                migrated["layout_version"] = 1
                migrated["panels"] = [
                    {
                        "panel_id": panel["id"],
                        "area": panel.get("area", "left"),
                    }
                    for panel in payload["panels"]
                ]
                return migrated

            layout, diagnostics = LayoutPersistence.load(
                path,
                migrations={0: migrate_v0},
            )
            assert layout is not None
            assert layout.panel_ids == ("explorer",)
            assert diagnostics == ()

    def missing_and_invalid_migrations() -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            path.write_text(json.dumps({"layout_version": 0}), encoding="utf-8")
            layout, diagnostics = LayoutPersistence.load(path)
            assert layout is None
            assert "缺少布局迁移" in diagnostics[0]

            def no_progress(payload):
                return dict(payload)

            layout, diagnostics = LayoutPersistence.load(
                path,
                migrations={0: no_progress},
            )
            assert layout is None
            assert "版本未前进" in diagnostics[0]

            layout, diagnostics = LayoutPersistence.load(
                path,
                migrations={0: lambda payload: None},
            )
            assert layout is None
            assert "迁移结果必须是对象" in diagnostics[0]

    def migration_failure_is_diagnosed() -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            path.write_text(json.dumps({"layout_version": 0}), encoding="utf-8")

            def fail(_payload):
                raise RuntimeError("宿主迁移规则失败")

            layout, diagnostics = LayoutPersistence.load(path, migrations={0: fail})
            assert layout is None
            assert "宿主迁移规则失败" in diagnostics[0]

    check("旧布局通过调用方迁移函数恢复", migration_round_trip)
    check("缺失和无效迁移返回诊断", missing_and_invalid_migrations)
    check("迁移函数异常返回诊断", migration_failure_is_diagnosed)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
