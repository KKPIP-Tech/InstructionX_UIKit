# -*- coding: utf-8 -*-
"""只读层次聚类合并表。按阈值切割和重排叶节点，不在界面线程聚类。"""

from math import isfinite

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QFontMetricsF, QPainterPathStroker

from ..theme import T
from .axes import chart_font
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, path_of, rectangle


def tree(opt):
    items = rows(opt.get("data", []))
    count = len(items)+1 if len(items) else min(1, len(opt.get("labels", ())))
    labels = list(opt.get("labels", range(count)))
    if len(labels) != count:
        raise ValueError("labels 数量应等于叶节点数")
    order = opt.get("leafOrder")
    if order is not None and (len(order) != count or sorted(order) != list(range(count))):
        raise ValueError("leafOrder 应为叶节点编号的排列")
    positions = {int(k): i for i, k in enumerate(order if order is not None else range(count))}
    height = [0.]*count
    first, last = dict(positions), dict(positions)
    pairs, available = [], set(range(count))
    for i, item in enumerate(items):
        a, b, distance = item
        key = count+i
        if (a == b or not all(isfinite(n) and int(n) == n and n in available for n in [a,b])):
            raise ValueError(f"data[{i}] 合并节点需要两个尚未合并的已有子树")
        a, b = int(a), int(b)
        if not isfinite(distance) or distance < max(height[a], height[b]):
            raise ValueError(f"data[{i}] 合并距离不能为负或小于子树距离")
        if order is not None:
            if first[a] > first[b]:
                a, b = b, a
            if last[a]+1 != first[b]:
                raise ValueError(f"leafOrder 在 data[{i}] 拆散了同一分支")
            first[key], last[key] = first[a], last[b]
        available.difference_update((a, b))
        available.add(key)
        height.append(float(distance))
        pairs.append((a,b))
    root = len(height)-1
    leaf_order, stack = [], [root] if count else []
    while stack:
        key = stack.pop()
        if key < count:
            leaf_order.append(key)
        else:
            stack.extend(reversed(pairs[key-count]))
    return labels, leaf_order, height, pairs


def clusters(count, heights, pairs, cut):
    """以连续子树切割，分组标识取子树根编号。"""
    roots = {}
    stack = [(len(heights)-1, None)] if count else []
    while stack:
        key, ancestor = stack.pop()
        if ancestor is None and heights[key] <= cut:
            ancestor = key
        roots[key] = ancestor
        if key >= count:
            stack.extend((n, ancestor) for n in pairs[key-count])
    return roots


@builtin("dendrogram")
class Dendrogram(Layer):
    grid = False

    @staticmethod
    def validate(opt, option):
        tree(opt)
        if "threshold" in opt and (not isfinite(opt["threshold"]) or opt["threshold"] < 0):
            raise ValueError("threshold 不能为负")
        if "lineWidth" in opt and (not isfinite(opt["lineWidth"]) or opt["lineWidth"] <= 0):
            raise ValueError("lineWidth 需要正数")

    def build(self, geom):
        labels, order, heights, pairs = tree(self.opt)
        self.groups, self.branches = {}, {}
        self._plot = None
        n = len(labels)
        if not n:
            return
        fm = QFontMetricsF(chart_font(T("font.xs")))
        margin = min(geom.plot.width()*.34, max(fm.horizontalAdvance(str(x)) for x in labels)+16)
        p = geom.plot.adjusted(18., 20., -margin, -4.)
        if p.isEmpty():
            return
        self._plot, self._maximum = p, heights[-1] or 1.
        self.threshold = getattr(self, "threshold", self.opt.get("threshold", self._maximum*.5))
        roots = clusters(n, heights, pairs, self.threshold)
        for leaf in order:
            self.groups.setdefault(roots[leaf], []).append(leaf)
        palette = self.opt.get("branchColors") or self.chart.palette()
        colors = {key: ink(palette[i % len(palette)]) for i, key in enumerate(self.groups)}
        neutral = ink(self.opt.get("trunkColor"), T("color.text.secondary"))
        width = self.opt.get("lineWidth", 1.6)
        x = lambda value: p.right()-value/self._maximum*p.width()
        step = p.height()/n
        pos = {leaf: QPointF(p.right(), p.top()+(i+.5)*step) for i, leaf in enumerate(order)}
        stroke = QPainterPathStroker()
        stroke.setWidth(max(width, 6.))
        for i, (a, b) in enumerate(pairs):
            key = n+i
            at = x(heights[key])
            pos[key] = QPointF(at, (pos[a].y()+pos[b].y())*.5)
            color = colors.get(roots[key], neutral)
            points = [pos[a], QPointF(at, pos[a].y()), QPointF(at, pos[b].y()), pos[b]]
            geom.line(points, color, width)
            self.hit(stroke.createStroke(path_of(points)), i, heights[key], pos[key],
                     nodes=[a,b], nodeId=key, group=roots[key], rawValue=[a,b,heights[key]])
            self.branches[key] = (a,b)
        for i, leaf in enumerate(order):
            at = pos[leaf]
            area = QRectF(at.x()-3, at.y()-step*.5, margin+2, step)
            color = colors[roots[leaf]]
            geom.dot(at, min(3., step*.3), color)
            if i % max(1, int((fm.height()+step-1)/step)) == 0:
                geom.label(QRectF(at.x()+5, at.y()-10, margin-6, 20),
                           fm.elidedText(str(labels[leaf]), Qt.ElideRight, max(1.,margin-8)), color)
            self.hit(rectangle(area), None, labels[leaf], at, leafIndex=leaf,
                     group=roots[leaf], members=self.groups[roots[leaf]], rawValue=labels[leaf])
        self._cut_x = x(min(self.threshold, self._maximum))
        cut = ink(self.opt.get("cutColor"), T("color.warning"))
        geom.polyline([QPointF(self._cut_x, p.top()), QPointF(self._cut_x, p.bottom())],
                      {"type": "dashed", "width": 1.5}, cut)
        geom.label(QRectF(self._cut_x-27, p.top()-20, 54, 18), f"{self.threshold:.4g}", cut)

    def begin_drag(self, pos):
        return bool(self.opt.get("draggable", True) and getattr(self, "_plot", None)
                    and self._plot.adjusted(-8,-20,8,0).contains(pos) and abs(pos.x()-self._cut_x) <= 8)

    def drag_item(self, pos):
        if not self._plot:
            return
        value = min(1., max(0., (self._plot.right()-pos.x())/self._plot.width()))*self._maximum
        if value == self.threshold:
            return
        self.threshold = value
        self.chart.invalidate_layout()
        self.chart.invalidate_series_layer()
        self.chart._layout_all()
        self.chart.update()
        self.chart.threshold_changed.emit({"seriesIndex": self._series_index, "threshold": value,
                                           "groups": [list(g) for g in self.groups.values()]})
