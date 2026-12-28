# -*- coding: utf-8 -*-
"""按显示列分段的行情几何。只保留上一次布局，未改的块在软件和 Canvas 共用。"""

from dataclasses import dataclass

from PySide6.QtCore import QRectF

from ..theme import T
from .primitives import Geometry


@dataclass(slots=True)
class _Batch:
    rows: list
    geometry: Geometry
    hits: list
    scene: object = None

    def commands(self):
        if self.scene is None:
            self.scene = self.geometry.canvas()
        return self.scene.commands[1:]


class _PriceGeometry(Geometry):
    def __init__(self,plot,parts):
        super().__init__(plot)
        self.parts = parts
        for batch in parts:
            self.items.extend(batch.geometry.items)

    def canvas(self):
        from .canvas_static import CanvasStaticScene
        commands = [("clip_rect",QRectF(self.plot))]
        for batch in self.parts:
            commands.extend(batch.commands())
        return CanvasStaticScene(commands,None)


def assemble(r,g,quantity):
    from .financial import build_rows
    from .axes import AxisModel
    c = r._coord
    y, x = c.y_axis,c.x_axis
    # 每个批次只比较当前屏幕上的聚合值。汇总相等但内部行已变化时，轴提示仍从新数据反查。
    key = (g.plot.getRect(),type(y),y.vmin,y.vmax,x.window_offset(),r.chart._opt_version,
           T("color.danger"),T("color.success"),repr(r.opt.get("itemStyle")),
           repr(r.opt.get("colorUp")),repr(r.opt.get("colorDown")))
    previous = r._quote_batches if getattr(r,"_quote_batches",None) else (None,())
    old = previous[1] if type(y) is AxisModel and previous[0]==key else ()
    parts,hits = [],[]
    data = r._quote_groups
    if not quantity:
        width = r.opt.get("bodyWidth",20.)
        for part in data:
            part["w"] = min(width,part["band"]*.65)
    for start in range(0,len(data),32):
        rows = data[start:start+32]
        if len(parts)<len(old) and old[len(parts)].rows==rows:
            batch = old[len(parts)]
        else:
            batch = _Batch(rows,Geometry(g.plot),[])
            build_rows(r,batch.geometry,rows,batch.hits,quantity)
        parts.append(batch)
        hits.extend(batch.hits)
    r._quote_batches = key,parts
    r._geometry = _PriceGeometry(g.plot,parts)
    r._hits = hits
