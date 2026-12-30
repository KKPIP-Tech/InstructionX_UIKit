# -*- coding: utf-8 -*-
"""将宿主表格的指定列映射为只读系列输入，保留原始配置与数据行顺序。"""

from collections.abc import Mapping
from numbers import Integral

import numpy as np


def _sequence(value):
    return isinstance(value, (list, tuple, np.ndarray)) and getattr(value, "ndim", 1) > 0


def _index(value, count, path):
    if isinstance(value, bool) or not isinstance(value, Integral) or not 0 <= value < count:
        raise ValueError(f"{path} 索引 {value!r} 越界")
    return int(value)


class _Table:
    def __init__(self, schema, path):
        if not isinstance(schema, Mapping) or "source" not in schema:
            raise ValueError(f"{path}.source 缺失")
        raw = schema["source"]
        names = schema.get("dimensions")
        if names is not None:
            if not _sequence(names) or any(not isinstance(s, str) or not s for s in names):
                raise ValueError(f"{path}.dimensions 需要非空列名")
            if len(set(names)) != len(names):
                raise ValueError(f"{path}.dimensions 列名重复")
        if isinstance(raw, Mapping):
            names = list(raw) if names is None else names
            if any(name not in raw or not _sequence(raw[name]) for name in names):
                raise ValueError(f"{path}.source 缺少列或列类型无效")
            if len({len(raw[key]) for key in names}) > 1:
                raise ValueError(f"{path}.source 各列长度必须相同")
            raw = list(zip(*(raw[n] for n in names)))
        if not _sequence(raw):
            raise ValueError(f"{path}.source 需要行表或列字典")
        if not isinstance(raw, np.ndarray) and len(raw) and isinstance(raw[0], Mapping):
            names = list(raw[0]) if names is None else names
            rows = []
            for i, row in enumerate(raw):
                if not isinstance(row, Mapping) or any(k not in row for k in names):
                    raise ValueError(f"{path}.source[{i}] 缺少列")
                rows.append([row[k] for k in names])
            raw = rows
        if not len(raw) and not isinstance(raw, np.ndarray):
            raw = np.empty((0, len(names) if names is not None else 0))
        try:
            values = np.asarray(raw)
            if values.dtype.kind in "US" and not isinstance(raw, np.ndarray):
                # 混合类目与数值的输入不允许整列被字符串化。
                values = np.asarray(raw, dtype=object)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"{path}.source 行的列数不一致") from exc
        if values.ndim != 2:
            raise ValueError(f"{path}.source 需要二维数据")
        if names is not None and len(names) != values.shape[1]:
            raise ValueError(f"{path}.dimensions 与实际列数不符")
        self.values = values.view()
        self.values.flags.writeable = False
        self.lookup = {} if names is None else {s: i for i, s in enumerate(names)}
        self.cache = {}

    def column(self, identifier, path):
        if isinstance(identifier, str):
            if identifier not in self.lookup:
                raise ValueError(f"{path} 未知列 {identifier!r}")
            return self.lookup[identifier]
        return _index(identifier, self.values.shape[1], path)

    def select(self, keys, path):
        indices = tuple(self.column(key, path) for key in keys)
        if not indices:
            raise ValueError(f"{path} 不能是空映射")
        if indices not in self.cache:
            if len(indices) == 1:
                out = self.values[:, indices[0]]
            else:
                # 等步长列完全共享快照，不连续的任意重排只按组合收集一次。
                step = indices[1] - indices[0]
                if step and all(k == indices[0] + i*step for i, k in enumerate(indices)):
                    out = self.values[:, indices[0]::step][:, :len(indices)]
                else:
                    out = self.values[:, indices]
            out.flags.writeable = False
            self.cache[indices] = out
        return self.cache[indices]


def _columns(encode, path):
    if _sequence(encode):
        return encode
    if not isinstance(encode, Mapping):
        raise ValueError(f"{path} 需要映射或有序列列表")
    if "columns" in encode:
        if len(encode) != 1 or not _sequence(encode["columns"]):
            raise ValueError(f"{path}.columns 需要独立的有序列列表")
        return encode["columns"]
    known = ("x", "y", "value", "size")
    if any(name not in known for name in encode):
        raise ValueError(f"{path} 不支持该通道，请使用 columns 指定列顺序")
    out = []
    for name in known:
        if name in encode:
            value = encode[name]
            out.extend(value if _sequence(value) else [value])
    return out


def bind(option):
    """映射在明确提供 dataset 与 encode 时生效，显式 data 优先，包括空数组。"""
    if "dataset" not in option or not isinstance(option.get("series"), (list, tuple)):
        return option, frozenset()
    from .extensions import native, adapter
    tables = option["dataset"]
    tables = tables if isinstance(tables, (list, tuple)) else [tables]
    built, mapped = {}, set()
    series = list(option["series"])
    for index, item in enumerate(series):
        if not isinstance(item, dict) or "data" in item or "encode" not in item:
            continue
        if not (native(item.get("type", "line")) or adapter(item)):
            continue
        pos = _index(item.get("datasetIndex", 0), len(tables), f"series[{index}].datasetIndex")
        if pos not in built:
            built[pos] = _Table(tables[pos], f"dataset[{pos}]")
        path = f"series[{index}].encode"
        data = built[pos].select(_columns(item["encode"], path), path)
        series[index] = dict(item, data=data)
        mapped.add(index)
    return (dict(option, series=series) if mapped else option), frozenset(mapped)


def original(option, mapped):
    """配置回读与再次合并时去掉内部列视图，避免旧列遮挡新的表格数据。"""
    if not mapped:
        return option
    series = list(option["series"])
    for index in mapped:
        item = series[index].copy()
        item.pop("data", None)
        series[index] = item
    return dict(option, series=series)
