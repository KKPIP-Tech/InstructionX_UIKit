# -*- coding: utf-8 -*-
"""有向流量弦图。入站和出站独立分配端口，重复边先按方向汇总。"""

from collections import defaultdict
from math import cos, isfinite, radians, sin

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QFontMetricsF, QPainterPath, QPainterPathStroker
from PySide6.QtCore import Qt

from .._draw import arc_points, annular_sector
from ..theme import T
from .axes import chart_font
from .extensions import Layer, builtin
from .primitives import ink, path_of


def chord_data(opt):
    src = opt.get("data", [])
    if isinstance(src, dict):
        nodes, edges = src.get("nodes", []), src.get("links", [])
    else:
        nodes = opt.get("nodes", src)
        edges = opt.get("links", [])
    mapping = {}
    for i, item in enumerate(nodes):
        node = item if isinstance(item, dict) else dict(name=item)
        key = node.get("id", node.get("name"))
        if key is None or key in mapping:
            raise ValueError("弦图节点标识需要唯一")
        mapping[key] = (i, node)
    ids = list(mapping)
    flows = defaultdict(list)
    for i, row in enumerate(edges):
        if not isinstance(row, dict):
            raise ValueError(f"links[{i}] 需要有向关系")
        a, b, value = (row.get(k) for k in ("source", "target", "value"))
        if a not in mapping and isinstance(a, int) and 0 <= a < len(ids):
            a = ids[a]
        if b not in mapping and isinstance(b, int) and 0 <= b < len(ids):
            b = ids[b]
        if a not in mapping or b not in mapping or not isfinite(value) or value < 0:
            raise ValueError(f"links[{i}] 的端点或权重无效")
        flows[a, b].append((i, value))
    return mapping, {key: (sum(n for _, n in rows), [i for i, _ in rows]) for key, rows in flows.items()}


@builtin("chord")
class Chord(Layer):
    grid = False

    @staticmethod
    def validate(opt, option):
        nodes, _ = chord_data(opt)
        if not 0 <= opt.get("gap", min(3., 60/max(1, len(nodes))))*max(1, len(nodes)) < 360:
            raise ValueError("扇区间距超出一圈")
        if not 0 <= opt.get("ribbonOpacity", .48) <= 1:
            raise ValueError("弦透明度超出范围")

    def hover_item(self, pos):
        info = None if pos is None else self.hit_test(pos)
        key = (info.get("node", info.get("source")) if info else None)
        if getattr(self, "_hover", None) != key:
            self._hover = key
            return True
        return False

    def build(self, geom):
        nodes, self.flows = chord_data(self.opt)
        incoming = {k: 0. for k in nodes}
        outgoing = incoming.copy()
        for (a, b), (weight, _) in self.flows.items():
            outgoing[a] += weight
            incoming[b] += weight
        if not nodes:
            return
        self.incoming, self.outgoing = incoming, outgoing
        total = sum(outgoing.values())*2
        focus = getattr(self, "_hover", None)
        if focus not in nodes:
            focus = self.opt.get("focusNode")
        n = len(nodes)
        gap = self.opt.get("gap", min(3., 60/n))
        weights = {k: incoming[k]+outgoing[k] or (total*.01/n or 1.) for k in nodes}
        step = (360.-gap*n)/sum(weights.values())
        p = geom.plot
        center = p.center()
        outer = max(4., min(p.width()*.4, p.height()*.5-30))
        radius = max(2., outer-self.opt.get("ringWidth", 14.))

        def circle(r):
            return QRectF(center.x()-r, center.y()-r, 2*r, 2*r)

        def point(angle, r):
            return center+QPointF(r*cos(radians(angle)), -r*sin(radians(angle)))

        colors = self.chart.palette()
        current = self.opt.get("startAngle", 90.)
        ports, sectors = {}, {}
        for k, (index, item) in nodes.items():
            span = weights[k]*step
            ports[k] = current
            color = ink(item.get("color"), colors[index % len(colors)])
            sectors[k] = current, span, color
            current -= span+gap
        for (a, b), (weight, source) in sorted(self.flows.items(),
                key=lambda pair: tuple(nodes[x][0] for x in pair[0])):
            if not weight:
                continue
            span = weight*step
            left = ports[a]
            ports[a] -= span
            right = ports[b]
            ports[b] -= span
            opacity = self.opt.get("ribbonOpacity", .48) if focus in (None, a, b) else .06
            color = ink(sectors[a][2], opacity=opacity)
            path = QPainterPath(point(left, radius))
            for x, y in arc_points(circle(radius), left, -span)[1:]:
                path.lineTo(x, y)
            path.cubicTo(center, center, point(right, radius))
            for x, y in arc_points(circle(radius), right, -span)[1:]:
                path.lineTo(x, y)
            path.cubicTo(center, center, point(left, radius))
            path.closeSubpath()
            geom.shape(path, color, color, .65)
            tip = right-span*.5
            if self.opt.get("directed", True):
                a0 = min(span*.45, 3.5)
                geom.shape(path_of([point(tip-a0, radius-9), point(tip, radius-1),
                                    point(tip+a0, radius-9)], True), ink(sectors[a][2], opacity=min(1., opacity*2)))
            stroker = QPainterPathStroker()
            stroker.setWidth(5.)
            self.hit(path.united(stroker.createStroke(path)), source[0], weight, point(tip, radius-3),
                     source=a, target=b, color=sectors[a][2], sourceIndices=source, rawValue=weight, kind="link")
        fm = QFontMetricsF(chart_font(T("font.xs")))
        labels = []
        for k, (index, node) in nodes.items():
            angle, span, color = sectors[k]
            coord = angle-span*.5
            path = annular_sector(circle(outer), circle(radius), angle, -span)
            geom.shape(path, ink(color, opacity=1. if focus in (None, k) else .45))
            self.hit(path, index, outgoing[k]+incoming[k], point(coord, (radius+outer)*.5),
                     kind="node", node=k, color=color, incoming=incoming[k], outgoing=outgoing[k], rawValue=node)
            name = str(node.get("name", k))
            anchor = point(coord, outer+16)
            w = min(100., fm.horizontalAdvance(name)+8, p.width())
            x = anchor.x()-w*.5
            if abs(cos(radians(coord))) > .45:
                x = anchor.x()-(w if anchor.x() < center.x() else 0)
            box = QRectF(max(p.left(), min(p.right()-w, x)), anchor.y()-10, w, 20)
            if self.opt.get("showLabels", True) and not any(box.intersects(r) for r in labels):
                geom.label(box, fm.elidedText(name, Qt.ElideRight, w))
                labels.append(box)

    @staticmethod
    def tooltip_value(hit):
        if hit["kind"] == "node":
            return f"{hit['node']}   ↙ {hit['incoming']:g}   ↗ {hit['outgoing']:g}"
        return f"{hit['source']} → {hit['target']}   {hit['value']:g}"
