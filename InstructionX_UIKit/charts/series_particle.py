# -*- coding: utf-8 -*-
"""按物理时间重排并切分粒子轨迹。窗口、单粒子点数和允许迟到量均有边界。"""

from math import hypot, isfinite
from numbers import Integral

import numpy as np
from PySide6.QtGui import QPainterPathStroker

from ..theme import T
from .extensions import Layer, builtin
from .frames import rows
from .primitives import ink, path_of, ellipse
from .series_field import arrow


def trails(opt):
    data = rows(opt.get("data", []))
    late = opt.get("lateness", 0.)
    gap, jump = opt.get("maxGap", float("inf")), opt.get("maxJump", float("inf"))
    high, now = {}, -float("inf")
    samples, dropped = {}, []
    for i, row in enumerate(data):
        meta = row if isinstance(row, dict) else {}
        if isinstance(row, dict):
            row = row.get("value", [row.get(k) for k in ("id", "t", "x", "y")])
        if not isinstance(row, (list, tuple, np.ndarray)) or len(row) != 4:
            raise ValueError(f"data[{i}] 需要 [id,t,x,y]")
        identity,t,x,y = row
        if identity is None or not isfinite(t):
            raise ValueError(f"data[{i}] 粒子标识或时间无效")
        epoch = meta.get("generation", 0)
        if meta.get("reborn"):
            high.pop(identity, None)
            samples.pop(identity, None)
        if t < high.get(identity, t)-late:
            dropped.append(i)
            continue
        high[identity] = max(t, high.get(identity,t))
        now = max(t, now)
        points = samples.setdefault(identity, {})
        ok = x is not None and y is not None and isfinite(x) and isfinite(y)
        points[t] = (i, t, x, y, epoch, ok, bool(meta.get("breakBefore")))
    now = opt.get("now", now)
    low = now-opt.get("lifetime", float("inf"))
    paths = {}
    for identity, times in samples.items():
        current, parts = [], []
        keys = sorted(t for t in times if low <= t <= now)[-int(opt.get("tailLength", 256)):]
        for t in keys:
            item = times[t]
            idx, _, x, y, epoch, ok, disconnect = item
            if current and (disconnect or not ok or epoch != current[-1][4] or t-current[-1][1] > gap or
                            hypot(x-current[-1][2], y-current[-1][3]) > jump):
                parts.append(current)
                current = []
            if ok:
                current.append(item)
        if current:
            parts.append(current)
        if parts:
            paths[identity] = parts
    return paths, now, dropped


@builtin("particleTrace")
class ParticleTrace(Layer):
    fresh_window = True

    @staticmethod
    def validate(opt, option):
        for k in ("maxGap", "maxJump", "lifetime", "headSize", "arrowSize"):
            if k in opt and (not isfinite(opt[k]) or opt[k] <= 0):
                raise ValueError(f"{k} 需要正数")
        if "now" in opt and not isfinite(opt["now"]):
            raise ValueError("now 需要有效时间")
        if not isfinite(opt.get("lateness", 0)) or opt.get("lateness", 0) < 0:
            raise ValueError("lateness 为非负时长")
        if not isinstance(opt.get("tailLength", 256), Integral) or opt.get("tailLength", 256) < 1:
            raise ValueError("tailLength 必须为正整数")
        trails(opt)

    @staticmethod
    def bounds(opt):
        paths, _, _ = trails(opt)
        xy = [r[2:4] for parts in paths.values() for run in parts for r in run]
        if not xy:
            return []
        coords = np.asarray(xy)
        return [coords.min(axis=0).tolist(), coords.max(axis=0).tolist()]

    def build(self, geom):
        self.paths, self.now, self.dropped = trails(self.opt)
        if (len(self.opt.get("data",[]))>=64 and (self.opt.get("lineStyle") or {}).get("width",2.)>0
                and getattr(getattr(self.chart,"_viewport",None),"field_passes",None) is not None):
            from .particle_segments import draw
            draw(self,geom)
            return
        stroke = QPainterPathStroker()
        stroke.setWidth(8.)
        style = self.opt.get("lineStyle") or {}
        palette = self.chart.palette()
        size = self.opt.get("headSize", 7.)*.5
        for k, (identity, parts) in enumerate(self.paths.items()):
            base = ink(style.get("color"), palette[k % len(palette)], style.get("opacity", 1.))
            span = self.opt.get("lifetime", max(1.e-12, self.now-parts[0][0][1]))
            for part in parts:
                prev = None
                for idx, t, x, y, generation, *_ in part:
                    p = self._coord.map_point(x,y)
                    level = min(1., max(0., (self.now-t)/span))
                    color = ink(base, opacity=.12+.88*(1-level))
                    if self.opt.get("ageColor"):
                        from PySide6.QtGui import QColor
                        color = QColor.fromRgbF(*((1-level)*np.array(base.getRgbF())+
                                                level*np.array(ink(self.opt["ageColor"]).getRgbF())))
                    head = t == parts[-1][-1][1]
                    raw = [identity, t, x, y]
                    if prev is not None:
                        geom.line([prev,p], color, style.get("width", 2.))
                        shape = stroke.createStroke(path_of([prev,p]))
                        if head and self.opt.get("showDirection", True):
                            arrow(geom, prev, p, color, style.get("width", 2.), self.opt.get("arrowSize", 7.))
                    else:
                        shape = ellipse(p, max(4.,size))
                    if head:
                        geom.dot(p, size, base, ink(T("color.bg.elevated")), 1.)
                    elif len(part) == 1:
                        geom.dot(p, size*.7, color)
                    self.hit(shape.united(ellipse(p, max(4.,size))), idx, [x,y], p, color=base if head else color, particleId=identity,
                             generation=generation, time=t, age=self.now-t, head=head, rawValue=raw)
                    prev = p

    def hit_test(self,pos):
        if hasattr(self._hits,"at") and self._geometry.plot.contains(pos):
            return self._hits.at(pos)
        return super().hit_test(pos)

    @staticmethod
    def tooltip_value(info):
        return f"{info['particleId']}   {info['time']:g}   ({info['value'][0]:g}, {info['value'][1]:g})"
