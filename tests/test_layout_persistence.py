# -*- coding: utf-8 -*-
"""LayoutPersistence 原子保存、恢复和诊断测试。"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import LayoutPersistence, PanelPlacement, WorkspaceLayout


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
    def round_trip_and_atomic_replace() -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "layout.json"
            layout = WorkspaceLayout("main")
            layout.add_panel(PanelPlacement("explorer", area="left"))
            layout.add_panel(PanelPlacement("output", area="bottom", visible=False))
            layout.set_active_panel("explorer")
            layout.set_split_tree({"orientation": "vertical", "sizes": [3, 1]})
            assert LayoutPersistence.save(path, layout) == path
            assert path.exists()
            assert not path.with_name("layout.json.tmp").exists()
            restored, diagnostics = LayoutPersistence.load(path)
            assert restored is not None
            assert restored.to_dict() == layout.to_dict()
            assert diagnostics == ()

    def corrupt_and_missing_diagnostics() -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            missing, diagnostics = LayoutPersistence.load(root / "missing.json")
            assert missing is None and diagnostics and "不存在" in diagnostics[0]
            corrupt = root / "corrupt.json"
            corrupt.write_text("{", encoding="utf-8")
            loaded, diagnostics = LayoutPersistence.load(corrupt)
            assert loaded is None and diagnostics and "读取失败" in diagnostics[0]
            invalid = root / "invalid.json"
            invalid.write_text(json.dumps({"layout_version": 99}), encoding="utf-8")
            loaded, diagnostics = LayoutPersistence.load(invalid)
            assert loaded is None and diagnostics and "校验失败" in diagnostics[0]
            array = root / "array.json"
            array.write_text("[]", encoding="utf-8")
            loaded, diagnostics = LayoutPersistence.load(array)
            assert loaded is None and diagnostics and "顶层" in diagnostics[0]

    def validation_and_workspace_fallback() -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layout.json"
            layout = WorkspaceLayout("fallback")
            assert LayoutPersistence.save(path, layout)
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload.pop("workspace_id")
            path.write_text(json.dumps(payload), encoding="utf-8")
            restored, diagnostics = LayoutPersistence.load(path, workspace_id="host")
            assert restored is not None and restored.workspace_id == "host"
            assert diagnostics == ()
            try:
                LayoutPersistence.save(path, object())
            except TypeError:
                pass
            else:
                raise AssertionError("非法布局对象未被拒绝")
            try:
                LayoutPersistence.save(Path(directory), layout)
            except ValueError:
                pass
            else:
                raise AssertionError("目录路径未被拒绝")

    check("布局往返和原子替换", round_trip_and_atomic_replace)
    check("损坏文件和缺失诊断", corrupt_and_missing_diagnostics)
    check("输入校验和工作区回退", validation_and_workspace_fallback)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
