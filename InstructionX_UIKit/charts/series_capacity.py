# -*- coding: utf-8 -*-
"""层级容量的矩形分配和路径导航。叶子、累计值和自身占比分开记录。"""

from math import isfinite

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QFontMetricsF

from ..theme import T
from .axes import chart_font
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, rectangle


def _tree(nodes, prefix=(), ancestors=()):
    if isinstance(nodes, dict):
        nodes = [nodes]
    result, seen = [], set()
    for i, node in enumerate(rows(nodes)):
        if not isinstance(node, dict) or id(node) in ancestors or len(prefix) > 128:
            raise ValueError("节点需要无循环的有限层级")
        key = node.get("id", node.get("name", i))
        if key in seen:
            raise ValueError("同一层节点标识重复，请提供不同 id")
        seen.add(key)
        path = prefix+(key,)
        children = _tree(node.get("children", []), path, ancestors+(id(node),))
        total = sum(item["value"] for item in children)
        value = node.get("value", total)
        if not isfinite(value) or value < 0 or value+abs(value)*1.e-12 < total:
            raise ValueError("节点容量须为非负数且不小于子项之和")
        result.append(dict(path=path, name=str(node.get("name", key)), value=value, children=children,
                           selfValue=max(0, value-total), color=node.get("color"), id=key, index=i,
                           sources=node.get("sources")))
    return result


def _depth(items):
    return max((1+_depth(item["children"]) for item in items), default=0)


def _branch(roots, path):
    children = roots
    for key in path:
        target = next((item for item in children if item["id"] == key), None)
        if target is None:
            return None
        children = target["children"]
    return target if path else None


@builtin("icicle")
class Icicle(Layer):
    grid = False
    view_state = (("current_path","rootPath"),)
    reverse = False

    @classmethod
    def tree(cls, opt):
        return _tree(opt.get("data", []))

    @classmethod
    def validate(cls, opt, option):
        cls.tree(opt)
        if opt.get("orient", "horizontal") not in ("horizontal", "vertical"):
            raise ValueError("orient 需要 horizontal 或 vertical")
        for k in ("levelHeight", "minLabelWidth"):
            if k in opt and (not isfinite(opt[k]) or opt[k] <= 0):
                raise ValueError(f"{k} 需要正数")

    def drill(self, path):
        if path and _branch(self.tree(self.opt), path) is None:
            return False
        self.current_path = tuple(path)
        self.chart.invalidate_layout()
        self.chart.invalidate_series_layer()
        self.chart.update()
        return True

    def activate_item(self, item):
        if self.opt.get("drillDown", True):
            path = tuple(item["path"])
            if path == self.current_path:
                path = path[:-1]
            self.drill(path)

    def build(self, geom):
        self.roots = self.tree(self.opt)
        path = tuple(getattr(self, "current_path", self.opt.get("rootPath", ())))
        while path and not _branch(self.roots, path):
            path = path[:-1]
        self.current_path = path
        roots = [_branch(self.roots, path)] if path else self.roots
        total = sum(x["value"] for x in roots)
        if not total:
            return
        p = QRectF(geom.plot)
        fm = QFontMetricsF(chart_font(T("font.xs")))
        if path:
            x = p.left()
            crumb = self.opt.get("breadcrumb") or {}
            trail = [((), str(crumb.get("rootLabel", "⌂")))]
            for i in range(len(path)):
                target = path[:i+1]
                trail.append((target, _branch(self.roots, target)["name"]))
            width = max(20., min(128., p.width()/len(trail)))
            for target, name in trail:
                area = QRectF(x, p.top(), min(width, fm.horizontalAdvance(name)+22), 23)
                geom.box(area, ink(T("color.primary"), opacity=.12), radius=4)
                geom.label(area, fm.elidedText(name, Qt.ElideRight, max(0., area.width()-6)))
                self.hit(rectangle(area), -1, None, area.center(), path=target, kind="breadcrumb",
                         rawValue=None, label=name)
                x = area.right()+3
            p.adjust(0, 28, 0, 0)
        self.vertical = self.opt.get("orient") == "vertical"
        span = p.height() if self.vertical else p.width()
        depth = _depth(roots)
        space = (p.width() if self.vertical else p.height())/depth
        step = min(self.opt.get("levelHeight", space), space)
        palette = self.chart.palette()
        threshold = self.opt.get("minLabelWidth", 24)
        count = 0

        def allocate(items, start, level, branch):
            nonlocal count
            for index, node in enumerate(items):
                if not node["value"]:
                    continue
                size = span*node["value"]/total
                color_index = index if level == 0 else branch
                color = ink(node["color"], palette[color_index % len(palette)], opacity=max(.28, .82-level*.1))
                if self.vertical:
                    area = QRectF(p.left()+level*step, p.top()+start, step, size)
                else:
                    y = p.bottom()-(level+1)*step if self.reverse else p.top()+level*step
                    area = QRectF(p.left()+start, y, size, step)
                geom.box(area, color, ink(T("color.bg.elevated")), 1)
                if area.width() >= threshold and area.height() > fm.height()+2:
                    text = fm.elidedText(node["name"], Qt.ElideRight, area.width()-6)
                    geom.label(area, text, ink(T("color.text.primary")))
                self.hit(rectangle(area), count, node["value"], area.center(), id=node["id"],
                         path=node["path"], color=color, selfValue=node["selfValue"], label=node["name"],
                         kind="node", rawValue=node["value"], share=node["value"]/total,
                         sourceIndices=node["sources"])
                count += 1
                allocate(node["children"], start, level+1, color_index)
                start += size
        allocate(roots, 0, 0, 0)

    @staticmethod
    def tooltip_value(hit):
        if hit["kind"] == "breadcrumb":
            return hit["label"]
        return f"{hit['label']}   {hit['value']:g}   {hit['share']:.1%}   Δ {hit['selfValue']:g}"


@builtin("flame")
class Flame(Icicle):
    """按调用路径前缀汇总，父级采样数包含子级，空路径显式表示丢失样本。"""

    reverse = True

    @classmethod
    def tree(cls, opt):
        roots = {}
        for i, item in enumerate(rows(opt.get("data", []))):
            if isinstance(item, dict):
                stack, count = item.get("stack"), item.get("count")
            else:
                stack, count = item
            if not isfinite(count) or count < 0:
                raise ValueError(f"data[{i}] 样本数不能为负")
            if stack is None or not len(stack):
                stack = [opt.get("missingLabel", "∅")]
            if not isinstance(stack, (list, tuple)) or len(stack) > 128:
                raise ValueError("调用路径需要有限的帧列表")
            branch = roots
            for name in stack:
                node = branch.setdefault(name, dict(name=name, value=0., children={}, sources=[]))
                node["value"] += count
                node["sources"].append(i)
                branch = node["children"]

        def expand(branch):
            result = [dict(node, children=expand(node["children"])) for node in branch.values()]
            if opt.get("sort") == "value":
                result.sort(key=lambda item: -item["value"])
            return result

        return _tree(expand(roots))
