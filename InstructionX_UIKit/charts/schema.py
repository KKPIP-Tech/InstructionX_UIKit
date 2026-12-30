# -*- coding: utf-8 -*-
"""图表 option 的版本契约。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = ["CHART_OPTION_SCHEMA_VERSION", "validate_option_schema"]

CHART_OPTION_SCHEMA_VERSION = 1


def validate_option_schema(option: Mapping[str, Any]) -> None:
    """校验图表 option 的显式版本，缺省时保持当前版本语义。"""
    raw_version = option.get("schema_version", CHART_OPTION_SCHEMA_VERSION)
    if isinstance(raw_version, bool) or not isinstance(raw_version, int):
        raise ValueError("图表 option schema_version 必须是整数")
    if raw_version != CHART_OPTION_SCHEMA_VERSION:
        raise ValueError(
            "不支持的图表 option schema 版本: "
            f"{raw_version}，当前版本为 {CHART_OPTION_SCHEMA_VERSION}"
        )


def preflight(option: Mapping[str, Any]) -> None:
    """独立的扩展配置预检，不改变已有模型的版本校验职责。"""
    if not isinstance(option, Mapping):
        raise TypeError("图表 option 必须是 Mapping")
    validate_option_schema(option)
    from .extensions import validate
    validate(option)
