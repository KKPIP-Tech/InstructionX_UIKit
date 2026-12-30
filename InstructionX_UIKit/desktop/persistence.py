# -*- coding: utf-8 -*-
"""工作区布局的 JSON 持久化工具。

``LayoutPersistence`` 只读写 ``WorkspaceLayout`` 快照。文件中不包含业务
数据、插件权限或宿主服务状态，保存采用同目录临时文件替换以避免半写入。
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from ..i18n import tr
from .layout import WorkspaceLayout, _layout_version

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
        payload = json.dumps(
            layout.to_dict(), ensure_ascii=False, indent=2, sort_keys=True
        )
        # 同一目标可能同时被多个窗口保存。每次独占同目录的新文件，
        # 关闭句柄后再替换，成功后不再访问已经让出的文件名。
        stream = NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent,
            prefix=".uik-layout-", suffix=".tmp", delete=False,
        )
        temporary = Path(stream.name)
        try:
            with stream:
                stream.write(payload + "\n")
            # Windows 短时读锁可能在句柄关闭后才释放。只重试系统明确
            # 返回的拒绝访问或共享冲突，不删除原件，也不重复序列化。
            for delay in (0.001, 0.003, 0.008, None):
                try:
                    os.replace(temporary, target)
                    break
                except PermissionError as exc:
                    if delay is None or getattr(exc, "winerror", None) not in (5, 32, 33):
                        raise
                    time.sleep(delay)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return target

    @staticmethod
    def load(
        path: str | os.PathLike[str],
        *,
        workspace_id: str = "default",
        migrations: Mapping[int, Callable[[Mapping[str, Any]], Mapping[str, Any]]]
        | None = None,
    ) -> tuple[WorkspaceLayout | None, tuple[str, ...]]:
        """读取布局并返回 ``(layout, diagnostics)``。

        ``migrations`` 按旧版本号注册调用方提供的纯布局转换函数。每个
        函数接收一个布局对象并返回下一版本对象，未指定版本号时自动递增。
        """
        target = Path(path)
        if not target.exists():
            return None, (tr(None, "layout.file_missing", path=target),)
        try:
            payload: Any = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            return None, (tr(None, "layout.read_failed", error=exc),)
        if not isinstance(payload, dict):
            return None, (tr(None, "layout.file_object"),)
        if "workspace_id" not in payload:
            payload = dict(payload)
            payload["workspace_id"] = str(workspace_id)
        try:
            payload = LayoutPersistence._migrate_payload(payload, migrations)
        except (TypeError, ValueError) as exc:
            return None, (tr(None, "layout.migration_error", error=exc),)
        try:
            layout = WorkspaceLayout.from_dict(payload)
        except (TypeError, ValueError) as exc:
            return None, (tr(None, "layout.validation_error", error=exc),)
        return layout, layout.diagnostics

    @staticmethod
    def _migrate_payload(
        payload: Mapping[str, Any],
        migrations: Mapping[int, Callable[[Mapping[str, Any]], Mapping[str, Any]]]
        | None,
    ) -> dict[str, Any]:
        version_value = payload.get(
            "layout_version", payload.get("version", WorkspaceLayout.CURRENT_VERSION)
        )
        version = _layout_version(version_value)
        if version >= WorkspaceLayout.CURRENT_VERSION:
            return dict(payload)
        if migrations is None:
            raise ValueError(
                tr(None, "layout.missing_migration", version=version, target=WorkspaceLayout.CURRENT_VERSION)
            )
        if not isinstance(migrations, Mapping):
            raise TypeError(tr(None, "layout.migration_map"))

        migrated = dict(payload)
        while version < WorkspaceLayout.CURRENT_VERSION:
            callback = migrations.get(version)
            if not callable(callback):
                raise ValueError(tr(None, "layout.missing_migration", version=version, target=version + 1))
            try:
                result = callback(dict(migrated))
            except Exception as exc:
                raise ValueError(tr(None, "layout.migration_failed", version=version, exc=exc)) from exc
            if not isinstance(result, Mapping):
                raise ValueError(tr(None, "layout.migration_object", version=version))
            migrated = dict(result)
            next_version_value = migrated.get(
                "layout_version", migrated.get("version", version + 1)
            )
            try:
                next_version = _layout_version(next_version_value)
            except ValueError as exc:
                raise ValueError(tr(None, "layout.next_int")) from exc
            if next_version <= version:
                raise ValueError(
                    tr(None, "layout.next_version", version=version, next_version=next_version)
                )
            if next_version > WorkspaceLayout.CURRENT_VERSION:
                raise ValueError(tr(None, "layout.version", version=next_version))
            version = next_version
        migrated["layout_version"] = WorkspaceLayout.CURRENT_VERSION
        return migrated
