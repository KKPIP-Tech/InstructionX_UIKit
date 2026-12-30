# -*- coding: utf-8 -*-
"""交集矩阵和按总量调节列宽的分区图。支持预先聚合和逐成员输入。"""

from collections import defaultdict
from math import isfinite
from itertools import chain

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QFontMetricsF

from ..theme import T
from .axes import chart_font
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, rectangle


def intersections(opt):
    names = list(opt.get("sets", []))
    if len(names) != len(set(names)):
        raise ValueError("集合名称不能重复")
    members, values = {}, defaultdict(list)
    mode = opt.get("mode", "exclusive")
    if mode not in ("exclusive", "inclusive"):
        raise ValueError("mode 需要 exclusive 或 inclusive")
    for i, row in enumerate(rows(opt.get("data", []))):
        if not isinstance(row, dict) or not isinstance(row.get("sets"), (list, tuple)):
            raise ValueError("交集记录需要 sets")
        sets, value = frozenset(row["sets"]), row.get("value", 1.)
        if len(sets) != len(row["sets"]) or not isfinite(value) or value < 0:
            raise ValueError("组合不能重复集合，数量必须非负")
        for k in row["sets"]:
            if k not in names:
                names.append(k)
        if "id" in row:
            members[row["id"]] = (sets, i, value)
        else:
            values[sets].append((i, value))
    for sets, i, count in members.values():
        values[sets].append((i, count))
    groups = []
    order = opt.get("combinations", [list(k) for k in values])
    if len(set(map(frozenset, order))) != len(order):
        raise ValueError("组合不能重复")
    for entry in order:
        key = frozenset(entry)
        if key.difference(names):
            raise ValueError("组合包含未知集合")
        source = (values.get(key, []) if mode == "exclusive" else
                  list(chain.from_iterable(rows for k, rows in values.items() if k >= key)))
        groups.append((key, sum(n for _, n in source), [i for i, _ in source]))
    if opt.get("sort", "value") == "value":
        groups.sort(key=lambda g: -g[1])
    elif opt.get("sort") == "degree":
        groups.sort(key=lambda g: -len(g[0]))
    totals = [sum(n for k, items in values.items() if name in k for _, n in items) for name in names]
    return names, groups, totals


@builtin("upset")
class Upset(Layer):
    grid = False

    @staticmethod
    def validate(opt, option):
        intersections(opt)
        if opt.get("sort", "value") not in ("value", "degree", "input"):
            raise ValueError("交集排序方式无效")

    def build(self, geom):
        self.names, self.groups, self.totals = intersections(self.opt)
        if not self.groups:
            return
        p = geom.plot.adjusted(6, 4, -6, -4)
        width = min(p.width()*.34, 190.)
        area = p.adjusted(width, 0, 0, 0)
        top = area.top()+area.height()*.56
        step = (area.bottom()-top)/max(len(self.names), 1)
        pitch = area.width()/len(self.groups)
        radius = min(self.opt.get("symbolSize", 10)*.5, step*.3, pitch*.3)
        maximum = max(self.totals, default=1.) or 1.
        fmt = QFontMetricsF(chart_font(T("font.xs")))
        for i, (name, value) in enumerate(zip(self.names, self.totals)):
            y = top+(i+.5)*step
            size = width*.36*value/maximum
            geom.box(QRectF(p.left(), y-step*.15, size, step*.3), ink(self.color(), opacity=.5))
            box = QRectF(p.left()+width*.38, y-10, width*.62, 20)
            geom.label(box, fmt.elidedText(f"{name}  {value:g}", Qt.ElideRight, box.width()))
            if i % 2 == 0:
                geom.box(QRectF(area.left(), y-step*.5, area.width(), step), ink(T("color.border"), opacity=.24))
        high = max(value for _, value, _ in self.groups) or 1.
        for i, (group, value, sources) in enumerate(self.groups):
            x = area.left()+(i+.5)*pitch
            h = max(1., (top-area.top()-24)*value/high)
            geom.box(QRectF(x-pitch*.32, top-h-2, pitch*.64, h), self.color(), radius=2.)
            if pitch > 24:
                geom.label(QRectF(x-pitch*.5, top-h-23, pitch, 20), f"{value:g}")
            active = []
            for j, name in enumerate(self.names):
                q = QPointF(x, top+(j+.5)*step)
                if name in group:
                    active.append(q)
                else:
                    geom.dot(q, radius*.72, ink(T("color.border")))
            if active:
                geom.line([active[0], active[-1]], self.color(), 2)
                for q in active:
                    geom.dot(q, radius, self.color())
            hit = QRectF(x-pitch*.5, top-h-2, pitch, area.bottom()-top+h+2)
            self.hit(rectangle(hit), sources[0] if sources else None, value, hit.center(),
                     included=[k for k in self.names if k in group],
                     excluded=[k for k in self.names if k not in group],
                     mode=self.opt.get("mode", "exclusive"), sourceIndices=sources, rawValue=value)

    @staticmethod
    def tooltip_value(hit):
        return f"{' ∩ '.join(map(str, hit['included'])) or '∅'}   {hit['value']:g}"


def blocks(opt):
    cols, categories = {}, {}
    for i, item in enumerate(rows(opt.get("data", []))):
        if isinstance(item, dict):
            item = item.get("value")
        x, y, weight = item
        if not isfinite(weight) or weight < 0:
            raise ValueError(f"data[{i}] 列数量必须为非负数")
        categories.setdefault(y, len(categories))
        cols.setdefault(x, defaultdict(list))[y].append((i, weight))
    return cols, categories


@builtin("marimekko")
class Marimekko(Layer):
    grid = False

    @staticmethod
    def validate(opt, option):
        blocks(opt)
        for key in ("gap", "minLabelWidth"):
            if key in opt and (not isfinite(opt[key]) or opt[key] < 0):
                raise ValueError(f"{key} 需为非负数")

    def build(self, geom):
        columns, labels = blocks(self.opt)
        p = geom.plot.adjusted(4., 2., -4., -24.)
        self.totals = {k: sum(w for items in col.values() for _, w in items) for k, col in columns.items()}
        self.total = sum(self.totals.values())
        if not self.total:
            return
        palette = self.chart.palette()
        positive = sum(v > 0 for v in self.totals.values())
        gap = min(self.opt.get("gap", 3.), p.width()/(positive*2))
        width = p.width()-(positive-1)*gap
        left = p.left()
        fmt = QFontMetricsF(chart_font(T("font.xs")))
        for x, values in columns.items():
            total = self.totals[x]
            if not total:
                continue
            w = width*total/self.total
            bottom = p.bottom()
            for y, idx in labels.items():
                entries = values.get(y, ())
                n = sum(v for _, v in entries)
                if not n:
                    continue
                h = p.height()*n/total
                area = QRectF(left, bottom-h, w, h)
                color = ink((self.opt.get("colors") or {}).get(y), palette[idx % len(palette)], .8)
                geom.box(area, color, ink(T("color.bg.elevated")), .85)
                if h > 21 and w > self.opt.get("minLabelWidth", 42):
                    geom.label(area, fmt.elidedText(f"{y}  {n/total:.0%}", Qt.ElideRight, w-6))
                self.hit(rectangle(area), entries[0][0], n, area.center(), column=x, category=y, color=color, total=total,
                         columnShare=n/total, share=n/self.total, sourceIndices=[i for i, _ in entries],
                         rawValue=n)
                bottom -= h
            if w >= 18.:
                geom.label(QRectF(left, p.bottom()+2, w, 20), fmt.elidedText(str(x), Qt.ElideRight, w))
            left += w+gap

    @staticmethod
    def tooltip_value(hit):
        return (f"{hit['column']} / {hit['category']}   {hit['value']:g}"
                f"   {hit['columnShare']:.1%}   Σ {hit['share']:.1%}")
