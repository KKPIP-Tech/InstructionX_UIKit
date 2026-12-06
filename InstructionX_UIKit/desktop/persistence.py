# -*- coding: utf-8 -*-
"""工作区布局的 JSON 持久化工具。

``LayoutPersistence`` 只读写 ``WorkspaceLayout`` 快照。文件中不包含业务
数据、插件权限或宿主服务状态，保存采用同目录临时文件替换以避免半写入。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .layout import WorkspaceLayout

__all__ = ["LayoutPersistence"]


class LayoutPersistence:
    """保存、读取和诊断工作区布局文件。"""

    @staticmethod
    def save(path: str | os.PathLike[str], layout: WorkspaceLayout) -> Path:
        """原子保存布局并返回规范化目标路径。"""
        if not isinstance(layout, WorkspaceLayout):
            raise TypeError("layout 必须是 WorkspaceLayout")
        target = Path(path)
        if target.exists() and target.is_dir():
            raise ValueError("布局路径不能是目录")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        payload = json.dumps(
            layout.to_dict(), ensure_ascii=False, indent=2, sort_keys=True
        )
        try:
            temporary.write_text(payload + "\n", encoding="utf-8")
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        return target

    @staticmethod
    def load(
        path: str | os.PathLike[str],
        *,
        workspace_id: str = "default",
    ) -> tuple[WorkspaceLayout | None, tuple[str, ...]]:
        """读取布局并返回 ``(layout, diagnostics)``。"""
        target = Path(path)
        if not target.exists():
            return None, (f"布局文件不存在: {target}",)
        try:
            payload: Any = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            return None, (f"布局文件读取失败: {exc}",)
        if not isinstance(payload, dict):
            return None, ("布局文件顶层必须是对象",)
        if "workspace_id" not in payload:
            payload = dict(payload)
            payload["workspace_id"] = str(workspace_id)
        try:
            layout = WorkspaceLayout.from_dict(payload)
        except (TypeError, ValueError) as exc:
            return None, (f"布局文件校验失败: {exc}",)
        return layout, layout.diagnostics
