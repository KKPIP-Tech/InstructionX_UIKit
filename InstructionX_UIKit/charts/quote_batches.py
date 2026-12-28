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
    starts: list
    scene: object = None

    def commands(self):
        if self.scene is None:
            self.scene = _coalesce(self).canvas()
        return self.scene.commands[1:]


def _coalesce(batch):
    """同批同层互不重叠的列共用路径。保留上下影线、十字线、实体与边框的绘制顺序。"""
    from PySide6.QtGui import QPainterPath

    items = batch.geometry.items
    # 过粗的笔触和停盘边缘可能与隔壁列相叠，保留原来的绘制次序。
    if not items or any(item.stroke is not None and item.width > 1.5 for item in items):
        return batch.geometry
    result = Geometry(batch.geometry.plot)
    # 短交易列只隔开前后两段，避免一个停牌日使整批长列退出合批。
    narrow = [i for i,row in enumerate(batch.rows) if row["band"] < 2.8]
    if narrow:
        bounds = [*batch.starts,len(items)]
        begin = 0
        for end in [*narrow,len(batch.rows)]:
            if begin < end:
                piece = Geometry(batch.geometry.plot)
                piece.items = items[bounds[begin]:bounds[end]]
                result.items.extend(_coalesce(_Batch(batch.rows[begin:end],piece,[],[])).items)
            if end < len(batch.rows):
                result.items.extend(items[bounds[end]:bounds[end+1]])
            begin = end+1
        return result
    paths = {}
    last = None
    for item in items:
        box = item.path.boundingRect()
        # 实体及十字线最后画，影线在底层。横向开收短线相接时按原顺序绘制。
        face = bool(box.width())
        if face:
            if last is not None and box.left()<=last+1.e-6:
                return batch.geometry
            last = box.right()
        key = (face, item.fill.rgba() if item.fill is not None else None,
               item.stroke.rgba() if item.stroke is not None else None,item.width)
        if key not in paths:
            paths[key] = QPainterPath(),item
        paths[key][0].addPath(item.path)
    for key,(path,item) in sorted(paths.items(),key=lambda entry:entry[0][0]):
        result.shape(path,item.fill,item.stroke,item.width)
    return result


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
            batch = _Batch(rows,Geometry(g.plot),[],[])
            build_rows(r,batch.geometry,rows,batch.hits,quantity,batch.starts)
        parts.append(batch)
        hits.extend(batch.hits)
    r._quote_batches = key,parts
    r._geometry = _PriceGeometry(g.plot,parts)
    r._hits = hits
