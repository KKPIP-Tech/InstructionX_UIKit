# -*- coding: utf-8 -*-
"""只读排程。任务键、比较基线、里程碑及直接前后依赖均保留源行信息。"""

from graphlib import CycleError, TopologicalSorter
from math import isfinite

from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, path_of, rectangle


def task_graph(opt):
    tasks, forward = {}, {}
    for i, row in enumerate(rows(opt.get("data", []))):
        if not isinstance(row, dict) or row.get("id") is None:
            raise ValueError(f"data[{i}] 需要任务 id")
        key = row["id"]
        if key in tasks:
            raise ValueError(f"data[{i}].id 与已有任务重复")
        start, end = row.get("start"), row.get("end")
        if start is None or end is None or not isfinite(start) or not isfinite(end) or start > end:
            raise ValueError(f"data[{i}] 起止值无效")
        if not 0 <= row.get("progress", 0) <= 1:
            raise ValueError(f"data[{i}].progress 超出 [0,1]")
        base = row.get("baseline")
        if base is not None and (len(base) != 2 or not all(map(isfinite, base)) or base[1] < base[0]):
            raise ValueError(f"data[{i}].baseline 需要有序起止值")
        if "deadline" in row and not isfinite(row["deadline"]):
            raise ValueError(f"data[{i}].deadline 无效")
        before = row.get("dependencies", [])
        if not isinstance(before, (list, tuple)) or len(set(before)) != len(before):
            raise ValueError(f"data[{i}].dependencies 需要无重复的任务键列表")
        tasks[key] = row
        forward[key] = []
    links = {}
    for key, task in tasks.items():
        links[key] = task.get("dependencies", [])
        for other in links[key]:
            if other not in tasks:
                raise ValueError(f"任务 {key} 依赖不存在的任务 {other}")
            forward[other].append(key)
    try:
        TopologicalSorter(links).prepare()
    except CycleError as exc:
        raise ValueError(f"循环依赖 {exc.args[1]}") from exc
    return tasks, forward


def _route(x, y, xx, yy, h, direction=1):
    """逆向边借道任务行间隙，避免与自身条带重叠。"""
    if (xx-x)*direction >= 16:
        mid = (x+xx)/2
        return [QPointF(x, y), QPointF(mid, y), QPointF(mid, yy), QPointF(xx, yy)]
    gutter = y + (h if yy > y else -h)
    exit_x, entry_x = x+6*direction, xx-8*direction
    return [QPointF(x, y), QPointF(exit_x, y), QPointF(exit_x, gutter),
            QPointF(entry_x, gutter), QPointF(entry_x, yy), QPointF(xx, yy)]


@builtin("gantt")
class Gantt(Layer):
    horizontal = True

    @staticmethod
    def validate(opt, option):
        task_graph(opt)
        if (option.get("yAxis") or {}).get("type", "category") != "category":
            raise ValueError("甘特图纵轴需要 category")
        for key in ("rowHeight", "milestoneSize", "dependencyWidth"):
            if key in opt and (not isfinite(opt[key]) or opt[key] <= 0):
                raise ValueError(f"{key} 需要正数")
        if "now" in opt and not isfinite(opt["now"]):
            raise ValueError("now 无效")

    @staticmethod
    def category_labels(opt):
        return [str(row.get("name", row["id"])) for row in rows(opt.get("data", []))]

    @staticmethod
    def category_count(opt):
        return len(rows(opt.get("data", [])))

    @staticmethod
    def bounds(opt):
        data = rows(opt.get("data", []))
        times = [v for task in data for v in (task["start"], task["end"], *(task.get("baseline") or []))]
        if not times:
            return []
        return [[0, min(times)], [len(data), max(times)]]

    def activate_item(self, item):
        key = item["taskId"]
        self.active = None if self.active == key else key
        self.chart.invalidate_layout()
        self.chart.invalidate_series_layer()
        self.chart.update()

    def build(self, geom):
        tasks, after = task_graph(self.opt)
        self.active = getattr(self, "active", self.opt.get("activeId"))
        if self.active not in tasks:
            self.active = None
        active, adjacent = self.active, set()
        if active is not None:
            adjacent.update((active, *after[active], *tasks[active].get("dependencies", [])))
        p, coord = geom.plot, self._coord
        band = coord.y_axis.band_width(p.top(), p.bottom()) or p.height()/max(1, len(tasks))
        h = min(.64*band, self.opt.get("rowHeight", 24.))
        size = min(band*.36, self.opt.get("milestoneSize", h)*.5)
        now = self.opt.get("now")
        x = lambda value: coord.x_axis.map(value, p.left(), p.right())
        direction = -1 if coord.x_axis.vmax < coord.x_axis.vmin else 1
        loc = {key: (x(row["start"]), x(row["end"]), coord.y_axis.map(i, p.top(), p.bottom()))
               for i, (key, row) in enumerate(tasks.items())}
        old = getattr(self, "routes", {})
        self.routes = {}
        for key, task in tasks.items():
            start, _, y = loc[key]
            for prev in task.get("dependencies", []):
                _, end, yy = loc[prev]
                emph = active in (key, prev)
                token = (prev, key, end, yy, start, y, band, direction)
                points = self.routes[token] = old.get(token) or _route(end, yy, start, y, band*.5, direction)
                color = ink(self.opt.get("dependencyColor"), self.color() if emph else T("color.text.secondary"),
                            1. if active is None or emph else .22)
                geom.line(points, color, self.opt.get("dependencyWidth", 1.2))
                r = min(4., h*.35)
                tip = start-direction
                geom.shape(path_of([QPointF(tip, y), QPointF(tip-r*direction, y-r),
                                    QPointF(tip-r*direction, y+r)], True), color)
        if now is not None:
            geom.polyline([QPointF(x(now), p.top()), QPointF(x(now), p.bottom())],
                          {"type": "dashed"}, ink(T("color.warning")))
        for index, (key, row) in enumerate(tasks.items()):
            a, b, y = loc[key]
            k = row.get("progress", 0.)
            delayed = now is not None and row.get("deadline", row["end"]) < now and k < 1
            milestone = bool(row.get("milestone", a == b))
            opacity = .24 if adjacent and key not in adjacent else 1.
            color = ink(row.get("color"), self.opt.get("overdueColor", T("color.danger"))
                        if delayed else self.color(), opacity)
            if row.get("baseline") is not None:
                aa, bb = map(x, row["baseline"])
                geom.line([QPointF(aa, y+.62*h), QPointF(bb, y+.62*h)],
                          ink(self.opt.get("baselineColor"), T("color.text.secondary"), opacity), min(h*.14, 3.))
            if milestone:
                area = path_of([QPointF(a-size,y), QPointF(a,y-size),
                                QPointF(a+size,y), QPointF(a,y+size)], True)
                geom.shape(area, color, ink(T("color.text.primary")) if active == key else None)
            else:
                width = max(1., abs(b-a))
                box = QRectF(a if direction > 0 else a-width, y-h*.5, width, h)
                area = rectangle(box, min(3, h*.2))
                geom.shape(area, ink(color, opacity=.22), color, 2. if key == active else 1.)
                if k:
                    progress = width*k
                    geom.box(QRectF(a if direction > 0 else a-progress, box.top(), progress, h),
                             ink(self.opt.get("progressColor"), color), radius=min(3, h*.2))
            self.hit(area, index, [row["start"], row["end"], k], area.boundingRect().center(),
                     color=color, taskId=key, taskName=row.get("name", str(key)), milestone=milestone,
                     predecessors=list(row.get("dependencies", [])), successors=after[key],
                     overdue=delayed, progress=k, rawValue=dict(row))

    @staticmethod
    def tooltip_value(info):
        start, end, progress = info["value"]
        return f"{info['taskName']}   {start:g} – {end:g}   {progress:.0%}"
