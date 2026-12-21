# -*- coding: utf-8 -*-
"""调用区间的不可变输入、树索引和指定回放时刻的显示统计。"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isfinite


def finite(value, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label}必须是有限数")
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{label}必须是有限数") from exc
    if not isfinite(number):
        raise ValueError(f"{label}必须是有限数")
    return number


@dataclass(frozen=True, slots=True)
class TraceSpan:
    """一次调用。start、end 为相对秒数，parent_id 为空表示根节点。"""

    span_id: str
    name: str
    start: float
    end: float
    parent_id: str = ""
    group: str = ""
    kind: str = "step"
    subtitle: str = ""
    icon: str = ""
    status: str = "done"
    cost: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    input_text: str = ""
    output_text: str = ""
    note: str = ""

    def __post_init__(self):
        for field in ("span_id", "name", "parent_id", "group", "kind", "subtitle", "icon",
                      "status", "input_text", "output_text", "note"):
            if not isinstance(getattr(self, field), str):
                raise TypeError(f"{field} 必须是字符串")
        if not self.span_id.strip() or not self.name.strip():
            raise ValueError("调用标识或名称不能为空")
        if self.kind not in ("agent", "model", "tool", "step"):
            raise ValueError("调用类型应为 agent、model、tool 或 step")
        if self.status not in ("done", "failed", "retry"):
            raise ValueError("调用状态应为 done、failed 或 retry")
        for field in ("start", "end", "cost"):
            value = finite(getattr(self, field), field)
            if value < 0:
                raise ValueError(f"{field} 不能为负")
            object.__setattr__(self, field, value)
        if self.start > self.end:
            raise ValueError("结束时间不能早于开始时间")
        for field in ("tokens_in", "tokens_out"):
            count = getattr(self, field)
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise ValueError(f"{field} 必须是非负整数")

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class TraceStats:
    """当前回放位置的统计。耗时单位为秒，费用单位由调用方指定。"""

    duration: float
    cost: float
    tokens: int
    model_calls: int
    tool_calls: int
    errors: int
    slowest_id: str


class TraceModel:
    """保留同级输入顺序。用迭代遍历构造索引，支持多根树、乱序输入和并行区间。"""

    def __init__(self, spans: Iterable[TraceSpan | Mapping]):
        self.by_id = {}
        children = {"": []}
        for source in spans:
            span = TraceSpan(**source) if isinstance(source, Mapping) else source
            if not isinstance(span, TraceSpan):
                raise TypeError("调用区间必须是 TraceSpan 或字段映射")
            if span.span_id in self.by_id:
                raise ValueError(f"调用标识重复 {span.span_id!r}")
            self.by_id[span.span_id] = span
            children[span.span_id] = []
        for span in self.by_id.values():
            if span.parent_id:
                parent = self.by_id.get(span.parent_id)
                if parent is None:
                    raise ValueError(f"父区间不存在 {span.parent_id!r}")
                if span.start < parent.start or span.end > parent.end:
                    raise ValueError(f"子区间超出父区间 {span.span_id!r}")
            children[span.parent_id].append(span)
        self.children = {key: tuple(items) for key, items in children.items()}
        self.depth = {}
        ordered = []
        pending = list(reversed(self.children[""]))
        while pending:
            span = pending.pop()
            ordered.append(span)
            self.depth[span.span_id] = self.depth.get(span.parent_id, -1) + 1
            pending.extend(reversed(self.children[span.span_id]))
        if len(ordered) != len(self.by_id):
            raise ValueError("调用树不能成环")
        self.spans = tuple(ordered)
        self.groups = tuple(dict.fromkeys(s.group for s in ordered if s.group))
        self.end = max((s.end for s in ordered), default=0.0)

    def visible(self, position: float, collapsed: set[str]):
        """父节点折叠时一次跳过整棵子树。"""
        pending = list(reversed(self.children[""]))
        while pending:
            span = pending.pop()
            if span.start <= position:
                yield span
                if span.span_id not in collapsed:
                    pending.extend(reversed(self.children[span.span_id]))

    def stats_at(self, position: float) -> tuple[TraceStats, dict[str, float]]:
        # 只累加叶子，容器区间只做展示汇总。瞬时事件在抵达起点时一次结算。
        models = tools = errors = 0
        costs = {}
        tokens = 0.0
        slowest = None
        for span in self.spans:
            if position < span.start or self.children[span.span_id]:
                continue
            ratio = 1.0 if position >= span.end else (position - span.start) / span.duration
            costs[span.span_id] = span.cost * ratio
            tokens += (span.tokens_in + span.tokens_out) * ratio
            models += span.kind == "model"
            tools += span.kind == "tool"
            if position >= span.end:
                errors += span.status == "failed"
                if slowest is None or span.duration > slowest.duration:
                    slowest = span
        for span in reversed(self.spans):
            if span.parent_id and span.span_id in costs:
                costs[span.parent_id] = costs.get(span.parent_id, 0.0) + costs[span.span_id]
        cost = sum(costs.get(s.span_id, 0.0) for s in self.children[""])
        stats = TraceStats(position, cost, round(tokens), models, tools, errors,
                           slowest.span_id if slowest else "")
        return stats, costs
