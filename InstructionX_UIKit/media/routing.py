# -*- coding: utf-8 -*-
"""通用稀疏路由表。稳定端口 ID 决定连接，排列顺序只影响可见行列。"""

from dataclasses import dataclass
from math import isclose, isfinite, log10
from types import MappingProxyType

from .sequence import EditConflict


@dataclass(frozen=True, slots=True)
class GainRange:
    minimum: float
    maximum: float
    step: float

    def __post_init__(self):
        if (not all(map(isfinite, (self.minimum, self.maximum, self.step))) or self.minimum >= self.maximum
                or self.step <= 0 or (self.maximum-self.minimum)/self.step > 2147483647):
            raise EditConflict("range")

    def valid(self, db):
        if type(db) not in (int, float) or not isfinite(db) or not self.minimum <= db <= self.maximum:
            return False
        n = (db-self.minimum)/self.step
        return isclose(round(n), n, abs_tol=1e-6, rel_tol=0.)


@dataclass(frozen=True, slots=True)
class RoutePorts:
    version: int
    inputs: tuple
    outputs: tuple
    gain: GainRange | None = None
    allowed_pairs: object = None
    offline_inputs: tuple = ()
    offline_outputs: tuple = ()

    def __post_init__(self):
        if type(self.version) is not int or self.version < 0:
            raise EditConflict("layout")
        for key in ("inputs", "outputs"):
            ports = tuple(getattr(self, key))
            ids = {p.id for p in ports}
            missing = tuple(getattr(self, "offline_"+key))
            if len(ids) != len(ports) or not set(missing) <= ids:
                raise EditConflict("duplicate")
            object.__setattr__(self, key, ports)
            object.__setattr__(self, "offline_"+key, missing)
        pairs = self.allowed_pairs
        if pairs is not None:
            inputs, outputs = {p.id for p in self.inputs}, {p.id for p in self.outputs}
            allowed = dict(pairs) if hasattr(pairs, "items") else dict.fromkeys(pairs, "")
            for (i, j), reason in allowed.items():
                if i not in inputs or j not in outputs or not isinstance(reason, str):
                    raise EditConflict("port", (i, j))
            object.__setattr__(self, "allowed_pairs", MappingProxyType(allowed))


@dataclass(frozen=True, slots=True)
class RouteChange:
    pair: tuple
    before: float | None
    after: float | None


@dataclass(frozen=True, slots=True)
class OutputSummary:
    id: int
    sources: tuple
    factor: float
    upper_db: float | None


class RouteMap:
    """actual 为宿主已确认值，diff 为尚未应用的差量。每次预览只修订受影响端口。"""

    def __init__(self):
        self.ports = RoutePorts(0, (), ())
        self.inputs, self.outputs = {}, {}
        self.actual, self.diff, self.errors = {}, {}, {}
        self.by_input, self.by_output = {}, {}

    def set_ports(self, ports):
        if not isinstance(ports, RoutePorts):
            raise TypeError("请传入 RoutePorts")
        self.ports = ports
        self.inputs = {c.id: c for c in ports.inputs}
        self.outputs = {c.id: c for c in ports.outputs}

    def reason(self, pair):
        i, j = pair
        p = self.ports
        if i not in self.inputs or j not in self.outputs:
            return "missing"
        if i in p.offline_inputs or j in p.offline_outputs:
            return "offline"
        if p.gain is None or p.allowed_pairs is None or pair not in p.allowed_pairs:
            return "disabled"
        return p.allowed_pairs[pair]

    def _index(self, pair, db):
        a, b = pair
        for items, i, j in ((self.by_input, a, b), (self.by_output, b, a)):
            if db is not None:
                items.setdefault(i, {})[j] = db
            elif i in items:
                items[i].pop(j, None)
                if not items[i]:
                    del items[i]

    def replace(self, routes, *, clear=False):
        pairs = list(routes.items()) if hasattr(routes, "items") else list(routes)
        values = dict(pairs)
        if len(values) != len(pairs):
            raise EditConflict("duplicate")
        for (i, j), db in values.items():
            if type(i) is not int or type(j) is not int or type(db) not in (int, float) or not isfinite(db):
                raise EditConflict("route", (i, j))
        self.actual = values
        self.diff = {} if clear else {p: x for p, x in self.diff.items() if x != values.get(p)}
        self.by_input.clear()
        self.by_output.clear()
        self.errors.clear()
        for pair, db in self.actual.items():
            self._index(pair, db)
        for pair, db in self.diff.items():
            self._index(pair, db)

    def value(self, pair):
        return self.diff.get(pair, self.actual.get(pair))

    def update(self, pairs, db):
        unique = tuple(dict.fromkeys(pairs))
        for pair in unique:
            if reason := self.reason(pair):
                raise EditConflict(reason, pair)
            if db is not None and not self.ports.gain.valid(db):
                raise EditConflict("gain", pair)
        for pair in unique:
            if self.actual.get(pair) == db:
                self.diff.pop(pair, None)
            else:
                self.diff[pair] = db
            self.errors.pop(pair, None)
            self._index(pair, db)

    def discard(self, pair):
        self.diff.pop(pair, None)
        self.errors.pop(pair, None)
        self._index(pair, self.actual.get(pair))

    def reassign(self, pair, new_pair):
        if pair not in self.diff or pair == new_pair or new_pair in self.diff:
            raise EditConflict("target", new_pair)
        self.update((new_pair,), self.diff[pair])
        self.discard(pair)

    def conflicts(self):
        problems = dict(self.errors)
        for pair, db in self.diff.items():
            if reason := self.reason(pair):
                problems[pair] = reason
            elif db is not None and not self.ports.gain.valid(db):
                problems[pair] = "gain"
        return problems

    def changes(self):
        return tuple(RouteChange(k, self.actual.get(k), value) for k, value in self.diff.items())

    def summary(self, output_id):
        """只显示同相相加上界，不改增益。采用相对峰值求和避免极端输入溢出。"""
        src = self.by_output.get(output_id, {})
        if not src:
            return OutputSummary(output_id, (), 0, None)
        high = max(src.values())
        upper = high+20*log10(sum(10.**((v-high)/20) for v in src.values()))
        try:
            factor = 10.**(upper/20)
        except OverflowError:
            factor = float("inf")
        return OutputSummary(output_id, tuple(src.items()), factor, upper)
