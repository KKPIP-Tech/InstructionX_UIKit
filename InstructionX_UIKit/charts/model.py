# -*- coding: utf-8 -*-
"""独立于 QWidget 的图表 option 模型。"""

from __future__ import annotations

import copy
import weakref
from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import QObject, Signal

from .schema import CHART_OPTION_SCHEMA_VERSION, validate_option_schema

__all__ = ["ChartOptionModel"]


def _deep_merge(destination: dict[str, Any], source: Mapping[str, Any]) -> None:
    """递归合并对象，列表和标量整体替换。"""
    for key, value in source.items():
        if (
            isinstance(value, Mapping)
            and isinstance(destination.get(key), dict)
        ):
            _deep_merge(destination[key], value)
        else:
            destination[key] = copy.deepcopy(value)


def series_change(option, index, patch):
    """复制目标配置，独立保留其余系列和未改数据的只读引用。"""
    from .extensions import validate
    series = list(option["series"])
    target = series[index]
    for key, default in (("name", ""), ("type", "line"), ("coordinateSystem", None),
                         ("xAxisIndex", 0), ("yAxisIndex", 0), ("gridIndex", 0)):
        if key in patch and patch[key] != target.get(key, default):
            raise ValueError(f"series[{index}].{key} 变更需要完整配置")
    item = {k: copy.deepcopy(v) for k, v in target.items() if k != "data"}
    _deep_merge(item, patch)
    if "data" in target and "data" not in patch:
        item["data"] = target["data"]
    series[index] = item
    updated = dict(option, series=series)
    validate(updated)
    return updated


class ChartOptionModel(QObject):
    """可脱离 QWidget 使用的图表 option 模型。

    模型只保存调用方提供的配置快照，不创建图表控件，也不解释业务数据。
    ``set_option`` 全量替换，``update_option`` 递归合并对象并整体替换列表，
    与 ``ChartWidget`` 的 option 语义保持一致。每次成功变更都会发出一份
    独立的 ``option_changed`` 快照，接收方修改该字典不会影响模型内部状态。
    """

    option_changed = Signal(object)

    def __init__(
        self,
        option: Mapping[str, Any] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._option: dict[str, Any] = {}
        self._revision = 0
        self._views = weakref.WeakSet()
        self._patch_context = None
        if option is not None:
            self.set_option(option)

    @property
    def revision(self) -> int:
        """返回成功变更次数。"""
        return self._revision

    @property
    def schema_version(self) -> int:
        """返回当前 option 的有效 schema 版本。"""
        return int(self._option.get("schema_version", CHART_OPTION_SCHEMA_VERSION))

    def option(self) -> dict[str, Any]:
        """返回独立的 option 深拷贝。"""
        return copy.deepcopy(self._option)

    def set_option(self, option: Mapping[str, Any]) -> None:
        """全量替换 option，非法输入不会改变当前状态。"""
        if not isinstance(option, Mapping):
            raise TypeError("图表 option 必须是 Mapping")
        validate_option_schema(option)
        self._replace(copy.deepcopy(dict(option)))

    def update_option(self, option: Mapping[str, Any]) -> None:
        """合并 option，对象递归合并，列表和标量整体替换。"""
        if not isinstance(option, Mapping):
            raise TypeError("图表 option 必须是 Mapping")
        validate_option_schema(option)
        updated = copy.deepcopy(self._option)
        _deep_merge(updated, option)
        self._replace(updated)

    def clear(self) -> None:
        """清空 option 并发出一次变更通知。"""
        self._replace({})

    def _patch_series(self, index, patch):
        updated = series_change(self._option, index, patch)
        # 多个视图可各自持有不同的窗口。全部预检后再发出唯一的模型通知。
        from shiboken6 import isValid
        for view in tuple(self._views):
            if isValid(view):
                series_change(view._input_option(), index, patch)
        self._replace(updated, (index, copy.deepcopy(dict(patch))))

    def _replace(self, option: dict[str, Any], context=None) -> None:
        # 独立模型仍可传递尚未注册或尚未填充的数据。绑定视图时才检查渲染契约。
        if self._views:
            from shiboken6 import isValid
            if any(isValid(view) for view in self._views):
                from .extensions import validate
                validate(option)
        self._option = option
        self._revision += 1
        previous = self._patch_context
        self._patch_context = context
        try:
            self.option_changed.emit(self.option())
        finally:
            self._patch_context = previous
