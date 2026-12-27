# -*- coding: utf-8 -*-
"""可供宿主构造的测量树。原始编码、数值文本与外部对象范围彼此独立。"""

from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType

from .models import DocumentRef
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class ReportCode:
    """保留原始编码、编码系统、可读名称和版本。"""

    value: str = ""
    scheme: str = ""
    meaning: str = ""
    version: str = ""

    @property
    def label(self):
        """优先显示可读名，缺失时回退原始编码。"""
        return self.meaning or self.value


@dataclass(frozen=True, slots=True)
class ReportTarget:
    """目标实例与限定范围。帧号从 1 开始，空范围代表整个实例。"""

    key: str
    storage: str = ""
    frames: tuple = ()
    segments: tuple = ()

    def __post_init__(self):
        if not isinstance(self.key, str) or not self.key or not isinstance(self.storage, str):
            raise MedicalError("report.target")
        for name in ("frames", "segments"):
            ids = tuple(getattr(self, name))
            if any(type(n) is not int or n < 1 for n in ids) or len(set(ids)) != len(ids):
                raise MedicalError("report.range")
            object.__setattr__(self, name, ids)


@dataclass(frozen=True, slots=True)
class ReportItem:
    """一条内容项。路径为从根起算的一基正整数元组，保留未知扩展和引用。"""

    path: tuple
    kind: str
    name: ReportCode = ReportCode()
    value: str = ""
    unit: ReportCode = ReportCode()
    code: ReportCode = ReportCode()
    relation: str = ""
    template: str = ""
    targets: tuple = ()
    link: tuple = ()
    graphic: str = ""
    points: tuple = ()
    space: str = ""
    issue: str = ""
    original: object = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        for key in ("path", "link", "targets"):
            object.__setattr__(self, key, tuple(getattr(self, key)))
        if (not self.path or self.path[0] != 1 or len(self.path) > 96 or not self.kind
                or any(type(n) is not int or n < 1 for n in self.path+self.link)
                or any(not isinstance(t, ReportTarget) for t in self.targets)):
            raise MedicalError("report.item")
        object.__setattr__(self, "points", tuple(tuple(p) for p in self.points))
        if self.points and (self.kind not in ("SCOORD", "SCOORD3D")
                            or any(len(pt) != (2 if self.kind == "SCOORD" else 3)
                                   or not all(isfinite(x) for x in pt) for pt in self.points)):
            raise MedicalError("report.graphic")

    @property
    def group(self):
        """测量组按模板或编码识别，绝不按翻译后的显示名匹配。"""
        return self.kind == "CONTAINER" and (
            (self.name.value, self.name.scheme) == ("125007", "DCM")
            or self.template in ("1410", "1411", "1501"))

    @property
    def display(self):
        """保留数值原文及单位，不从图形反推数值。"""
        if self.value:
            return (self.value+" "+(self.unit.value or self.unit.meaning)).rstrip()
        return self.code.label or self.graphic or self.kind


class MeasurementReport:
    """按文档顺序建立只读索引。无外部对象时仍可访问节点的原值和原始来源。"""

    def __init__(self, ref, items, *, capacity=100_000):
        if not isinstance(ref, DocumentRef) or type(capacity) is not int or not 0 < capacity <= 1_000_000:
            raise MedicalError("report.limit")
        table, children, groups, tracking, ancestors = {}, {}, [], {}, {}
        for item in items:
            if len(table) >= capacity:
                raise MedicalError("report.limit")
            if not isinstance(item, ReportItem) or item.path in table:
                raise MedicalError("report.item")
            p = item.path
            if p != (1,) and p[:-1] not in table:
                raise MedicalError("report.parent")
            table[p] = item
            children.setdefault(p[:-1], []).append(p)
            group = ancestors.get(p[:-1])
            if item.group:
                groups.append(p)
                group = p
            if group:
                ancestors[p] = group
                if item.name.scheme == "DCM" and item.name.value in ("112039", "112040"):
                    tracking.setdefault(group, {})[item.name.value] = item.value
        if (1,) not in table:
            raise MedicalError("report.root")
        self.ref = ref
        self.items = MappingProxyType(table)
        self.groups = tuple(groups)
        self.unmapped = tuple(p for p, v in table.items() if v.issue)
        self._children = {k: tuple(v) for k, v in children.items()}
        self._group = ancestors
        self._tracking = tracking

    def children(self, path=()):
        """返回指定节点的直接子路径，默认返回根路径。"""
        return self._children.get(tuple(path), ())

    def group_of(self, path):
        """返回最近的测量组路径。"""
        return self._group.get(tuple(path))

    def tracking(self, path):
        """保留原始跟踪标识与跟踪唯一标识。"""
        values = self._tracking.get(self.group_of(path), {})
        return values.get("112039", ""), values.get("112040", "")

    def resolve(self, path):
        """跟随文档内显式引用。悬空、循环和过长链统一拒绝。"""
        p, seen = tuple(path), set()
        while p in self.items and p not in seen and len(seen) < 96:
            item = self.items[p]
            if not item.link:
                return item
            seen.add(p)
            p = item.link
        raise MedicalError("report.dangling")
