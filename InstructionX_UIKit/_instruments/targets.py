# -*- coding: utf-8 -*-
"""逐来源的独立目标快照。目标选择键保留来源，不按同名编号合并。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from types import MappingProxyType

from .model import Reading, SequenceGate, TargetBatch


class TargetStore:
    """每一来源至多持有一个批次，可选通道时效与整批时效共同约束显示。"""

    def __init__(self, field):
        self.field = field
        self.gate = SequenceGate()
        self.batches = {}
        self.selected = None

    def publish(self, data, now):
        if data is None:
            self.batches.clear()
            self.selected = None
            return True
        if not isinstance(data, Mapping) or data.keys() - {"source", self.field}:
            raise TypeError("未知目标批次字段")
        batch = data if isinstance(data, TargetBatch) else TargetBatch(data)
        source = batch.get("source")
        if not isinstance(source, str) or not source:
            raise ValueError("每个目标批次需要非空来源")
        if source not in self.batches and len(self.batches) >= 128:
            raise ValueError("单个视图最多接入 128 个来源")
        if batch.meta.source and batch.meta.source != source:
            raise ValueError("批次来源与元数据来源不一致")
        frame = replace(batch.meta, source=source).received(now)
        rows = batch.get(self.field)
        if isinstance(rows, Reading):
            rows = rows.received(now)
        value = rows.value if isinstance(rows, Reading) else rows
        if value is not None and not isinstance(value, tuple):
            raise TypeError("目标应为有序记录序列")
        seen = set()
        for row in value or ():
            key = row.get("id") if isinstance(row, Mapping) else None
            if not isinstance(key, str) or not key or key in seen:
                raise ValueError("同一来源下的目标必须具有不重复的字符串编号")
            seen.add(key)
        if not self.gate.accept(frame):
            return False
        self.batches[source] = TargetBatch({"source": source, self.field: rows}, meta=frame)
        if self.selected and self.selected[0] == source and self.selected[1] not in seen:
            self.selected = None
        return True

    def state(self, batch, now):
        state = batch.meta.status(now)
        value = batch[self.field]
        if state != "valid":
            return state
        if isinstance(value, Reading):
            return value.status(now)
        return "valid" if value is not None else "missing"

    def deadline(self, now):
        ends = []
        for b in self.batches.values():
            for mark in (b.meta, b[self.field]):
                if hasattr(mark, "deadline") and (end := mark.deadline()) is not None and end > now:
                    ends.append(end)
        return min(ends, default=None)

    def rows(self, now):
        result = {}
        for source, batch in self.batches.items():
            if self.state(batch, now) != "valid":
                continue
            rows = batch[self.field]
            if isinstance(rows, Reading):
                rows = rows.value
            result.update({(source, row["id"]): row for row in rows})
        if self.selected not in result:
            self.selected = None
        return result

    def snapshot(self):
        return MappingProxyType(self.batches.copy())
