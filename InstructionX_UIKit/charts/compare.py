# -*- coding: utf-8 -*-
"""雷达图的量纲检查、按轴比较和缺项断线。"""

from math import atan2, degrees, isfinite, isnan

from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .axes import format_value
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink, path_of, ellipse
from .shares import _font, _radial, _text
from .styles import _number, _check
from .template_layers import marker, check_symbol


def _groups(opt):
    axes = opt.get("indicator",[])
    if len(axes)<3:
        raise ValueError("雷达图至少需要三条有明确量程的轴")
    dimensions = [str(a.get("unit",opt.get("unit",""))) for a in axes]
    for i,a in enumerate(axes):
        lo,hi = a.get("min",0.),a.get("max")
        if hi is None or not lo<hi or not isfinite(hi-lo):
            raise ValueError(f"indicator[{i}] 需要有限的递增量程")
        if "reference" in a:
            first,last = a["reference"]
            if not lo<=first<=last<=hi:
                raise ValueError(f"indicator[{i}].reference 超出量程")
    reference = [a.get("reference") for a in axes]
    if any(v is not None for v in reference) and any(v is None for v in reference):
        raise ValueError("绘制参考带时请给出每一维的上下界")
    groups = []
    for k,row in enumerate(rows(opt.get("data",[]))):
        if not isinstance(row,dict):
            row = dict(value=row)
        if "units" in row and list(row["units"])!=dimensions:
            raise ValueError(f"data[{k}].units 与指标量纲不符")
        if "unit" in row and any(u!=row["unit"] for u in dimensions):
            raise ValueError(f"data[{k}].unit 与指标量纲不符")
        values = rows(row.get("value",[]))
        if len(values)!=len(axes):
            raise ValueError(f"data[{k}] 需要对应所有轴，缺项传 None")
        finite = []
        for v in values:
            if v is None or isnan(v):
                finite.append(None)
            elif not isfinite(v):
                raise ValueError(f"data[{k}] 数值不应为无穷大")
            else:
                finite.append(v)
        for name in ("lineStyle","areaStyle"):
            if name in row:
                _check(row[name],f"data[{k}].{name}","radar")
        check_symbol(row.get("symbol",opt.get("symbol","circle")))
        _number(row.get("symbolSize",opt.get("symbolSize",7.)),f"data[{k}].symbolSize")
        groups.append(dict(row,value=finite))
    return axes,dimensions,groups


@mode("radar","compare")
class Comparison(Layer):
    grid = False

    @staticmethod
    def validate(opt,option):
        _groups(opt)
        if opt.get("shape","polygon") not in ("circle","polygon"):
            raise ValueError("雷达网格需要 circle 或 polygon")
        if "referenceStyle" in opt:
            _check(opt["referenceStyle"],"referenceStyle","radar")
        n = opt.get("splitNumber",5)
        if not isinstance(n,int) or not 1<=n<=60:
            raise ValueError("splitNumber 需要 1 到 60 的整数")

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        self._axis = None

    def build(self,g):
        axes,units,groups = _groups(self.opt)
        n = len(axes)
        fm = _font()
        h = fm.height()+8
        p = g.plot.adjusted(6,6,-6,-6)
        legend = None
        self._targets = []
        longest = max((fm.horizontalAdvance(str(v.get("name",""))) for v in groups),default=0.)
        if longest and self.opt.get("showGroups",True):
            width = min(longest+48,p.width()*.28)
            if p.width()>=fm.height()*24 and p.height()>=len(groups)*h:
                legend = QRectF(p.right()-width,p.center().y()-len(groups)*h*.5,width,h)
                p.setRight(legend.left()-12)
        marker_gap = min(max(fm.horizontalAdvance(str(a.get("name",""))) for a in axes)+8,p.width()*.24)
        radius = min(p.height()*.5-h-3,p.width()*.5-marker_gap)
        if radius<8:
            return
        center = p.center()
        angles = [90.-360.*i/n for i in range(n)]
        def pos(i,v):
            axis = axes[i]
            lo = axis.get("min",0.)
            frac = (v-lo)/(axis["max"]-lo)
            return _radial(center,radius*max(0.,min(1.,frac)),angles[i])
        def outline(points):
            return path_of(points,True)
        ends = [_radial(center,radius,t) for t in angles]
        grid = ink(T("color.text.secondary"),opacity=.27)
        fg = ink(T("color.text.secondary"))
        palette = self.chart.palette()
        count = self.opt.get("splitNumber",5)
        for j in range(1,count+1):
            d = radius*j/count
            shape = (ellipse(center,d) if self.opt.get("shape")=="circle" else
                     outline([_radial(center,d,angle) for angle in angles]))
            g.shape(shape,stroke=grid)
        if "reference" in axes[0]:
            ring = outline([pos(i,a["reference"][1]) for i,a in enumerate(axes)])
            ring.addPath(outline([pos(i,a["reference"][0]) for i,a in enumerate(axes)]))
            style = self.opt.get("referenceStyle",{})
            g.shape(ring,ink(style.get("color"),fg,style.get("opacity",.13)))
        occupied = []
        labels = []
        for i,pt in enumerate(ends):
            active = self._axis==i
            c = ink(palette[0]) if active else grid
            g.line([center,pt],c,2. if active else 1.)
            caption = str(axes[i].get("name",""))
            anchor = _radial(center,radius+h*.5+3,angles[i])
            w = min(marker_gap,fm.horizontalAdvance(caption)+8)
            x = max(p.left(),min(p.right()-w,anchor.x()-w*.5))
            if abs(anchor.x()-center.x())>radius*.22:
                x = min(p.right()-w,anchor.x()) if anchor.x()>center.x() else max(p.left(),anchor.x()-w)
            box = QRectF(x,anchor.y()-h*.5,w,h)
            if any(box.intersects(old) for old in occupied):
                continue
            occupied.append(box)
            self._targets.append((i,box))
            labels.append((box,caption,c if active else None))
        self._group_colors = []
        for k,group in enumerate(groups):
            values = group["value"]
            points = [pos(i,v) if v is not None else None for i,v in enumerate(values)]
            line = {**self.opt.get("lineStyle",{}),**group.get("lineStyle",{})}
            fill = {**self.opt.get("areaStyle",{}),**group.get("areaStyle",{})}
            stroke = ink(line.get("color"),palette[k%len(palette)],line.get("opacity",1.))
            self._group_colors.append(stroke)
            width = line.get("width",2.)
            symbol = group.get("symbol",self.opt.get("symbol","circle"))
            size = group.get("symbolSize",self.opt.get("symbolSize",7.))
            name = str(group.get("name",""))
            if legend is not None:
                box = legend.translated(0,k*h)
                pt = QPointF(box.left()+13,box.center().y())
                g.line([pt-QPointF(12,0),pt+QPointF(12,0)],stroke,width)
                g.shape(marker(pt,8.,symbol),ink(T("color.bg.base")),stroke,width)
                _text(g,box.adjusted(28,0,0,0),name)
            if all(v is not None for v in points):
                g.shape(outline(points),ink(fill.get("color"),stroke,fill.get("opacity",.14)),stroke,width)
            else:
                for a,b in zip(points,points[1:]+points[:1]):
                    if a is not None and b is not None:
                        g.line([a,b],stroke,width)
            for i,point in enumerate(points):
                if point is not None and size:
                    g.shape(marker(point,size,symbol),ink(T("color.bg.base")),stroke,min(2.,width))
        for box,caption,c in labels:
            _text(g,box,caption,color=c)
        for i,a in enumerate(axes):
            value = [group["value"][i] for group in groups]
            if not groups:
                continue
            unit = units[i]
            samples = [(str(v.get("name","")),v["value"][i]) for v in groups]
            # 整个扇区用于跨组对比。键盘焦点以指标 ID 标识，不随分组变动跳转。
            self.hit(ellipse(ends[i],6.),i,value,ends[i],id=a.get("id",i),name=str(a.get("name","")),
                     dimension=i,sourceIndices=list(range(len(groups))),rawValue=list(value),
                     comparisons=samples,reference=a.get("reference"),unit=unit)
        self._center = center
        self._radius = radius+h+6

    def hit_test(self,pos):
        if not self._hits or pos is None or not self._geometry.plot.contains(pos):
            return
        for i,box in self._targets:
            if box.contains(pos):
                return dict(self._hits[i][1])
        d = pos-self._center
        if 4<d.manhattanLength() and d.x()**2+d.y()**2<=self._radius**2:
            i = int((degrees(atan2(d.x(),-d.y()))%360)*len(self._hits)/360+.5)%len(self._hits)
            return dict(self._hits[i][1],pos=QPointF(pos))

    def hover_item(self,pos):
        info = self.hit_test(pos)
        axis = info["dimension"] if info else None
        changed = self._axis!=axis
        self._axis = axis
        return changed

    def tooltip_value(self,hit):
        def describe(name,v):
            return (name+" " if name else "")+(format_value(v)+hit["unit"] if v is not None else "—")
        return "   ·   ".join(describe(name,v) for name,v in hit["comparisons"])
