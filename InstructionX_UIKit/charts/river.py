# -*- coding: utf-8 -*-
"""按时间切片比较分项与合计。相邻色带共用同一插值方式，防止边界交叉。"""

from math import isfinite, fsum

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QFontMetricsF

from ..theme import T
from .axes import chart_font, format_value
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink


def _matrix(opt):
    values,indices = {},{}
    times,names = {},{}
    for i,row in enumerate(rows(opt.get("data",[]))):
        data = row.get("value") if isinstance(row,dict) else row
        if len(data)!=3 or not isfinite(data[1]) or data[1]<0:
            raise ValueError(f"data[{i}] 需要时刻、非负数和类别")
        t,v,category = data
        name = str(category)
        times[t] = None
        names[name] = None
        values.setdefault((t,name),[]).append(v)
        indices.setdefault((t,name),[]).append(i)
    def order(keys,field):
        choice = opt.get(field,list(keys))
        if not isinstance(choice,(list,tuple)) or len(set(choice))!=len(choice) or keys.keys()-set(choice):
            raise ValueError(f"{field} 需要不重复的完整顺序")
        return list(choice)
    return order(times,"timeOrder"),order(names,"seriesOrder"),{k:fsum(v) for k,v in values.items()},indices


def _path(points,smooth):
    result = QPainterPath(points[0])
    for a,b in zip(points,points[1:]):
        if smooth:
            d = QPointF((b.x()-a.x())*.5*smooth,0.)
            result.cubicTo(a+d,b-d,b)
        else:
            result.lineTo(b)
    return result


@mode("themeRiver","bands")
class River(Layer):
    grid = False

    @staticmethod
    def validate(opt,option):
        _matrix(opt)
        if not 0<=opt.get("smooth",.6)<=1:
            raise ValueError("smooth 需要 0 到 1")
        if not isfinite(opt.get("gap",1.)) or opt.get("gap",1.)<0:
            raise ValueError("gap 需要非负间隔")
        if "totalLabel" in opt and not isinstance(opt["totalLabel"],str):
            raise ValueError("totalLabel 需要字符串")
        from .styles import _color
        if not isinstance(opt.get("categoryColors",{}),dict):
            raise ValueError("categoryColors 需要按名称设置的颜色映射")
        for name,c in opt.get("categoryColors",{}).items():
            _color(c,f"categoryColors.{name}")

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        self._areas = []

    def build(self,g):
        times,names,values,ids = _matrix(self.opt)
        self._areas = []
        if not times or not names:
            return
        fm = QFontMetricsF(chart_font(T("font.xs")))
        h = fm.height()+4
        p = g.plot.adjusted(10,h+8, -10,-h-8)
        if p.isEmpty():
            return
        n = len(times)
        dx = p.width()/n
        self._left = p.left()
        self._step = dx
        xs = [p.left()+(i+.5)*dx for i in range(n)]
        totals = [fsum(values.get((t,name),0.) for name in names) for t in times]
        peak = max(totals)
        if not peak:
            return
        scale = .96*p.height()/peak
        upper = [p.center().y()-scale*total*.5 for total in totals]
        self._times,self._totals = times,totals
        palette = self.chart.palette()
        self._colors_by_name = getattr(self,"_colors_by_name",{})
        # 不再出现的键不保留，显式类别顺序可跨窗口固定颜色。
        known = set(names)
        slots = {k:v for k,v in self._colors_by_name.items() if k in known}
        used = set(slots.values())
        free = (j for j in range(len(names)) if j not in used)
        for name in names:
            if name not in slots:
                slots[name] = next(free)
        self._colors_by_name = slots
        outline = self.opt.get("lineStyle") or {}
        style = self.opt.get("itemStyle") or {}
        gap = self.opt.get("gap",1.)*.5
        smooth = self.opt.get("smooth",.6)
        widths = []
        for name in names:
            base = palette[slots[name]%len(palette)]
            color = ink(self.opt.get("categoryColors",{}).get(name),base)
            high,low,samples = [],[],[]
            for i,t in enumerate(times):
                v = values.get((t,name),0.)
                span = scale*v
                pad = min(gap,span*.3)
                high.append(QPointF(xs[i],upper[i]+pad))
                low.append(QPointF(xs[i],upper[i]+span-pad))
                if (t,name) in ids:
                    samples.append(dict(series=self.name,name=name,value=v,x=t,color=color,
                                        pos=(high[-1]+low[-1])*.5,dataIndex=ids[t,name][0],
                                        sourceIndices=list(ids[t,name]),total=totals[i],
                                        share=v/totals[i] if totals[i] else None))
                else:
                    samples.append(None)
                upper[i]+=span
            if not any(s and s["value"] for s in samples):
                continue
            # 首末样本位于各自时间列的中心，向两端补齐半列，保留末列命中。
            pad = QPointF(dx*.5,0.)
            high = [high[0]-pad,*high,high[-1]+pad]
            low = [low[0]-pad,*low,low[-1]+pad]
            path = _path(high,smooth)
            path.connectPath(_path(low,smooth).toReversed())
            path.closeSubpath()
            g.shape(path,ink(color,opacity=style.get("opacity",.74)),
                    ink(outline.get("color"),color,outline.get("opacity",.94)),outline.get("width",1.))
            self._areas.append((path,samples))
            for sample in samples:
                if sample is not None:
                    self._hits.append((path,sample))
            widths.append((name,color,fm.horizontalAdvance(name)+23))
        x = p.left()
        for text,color,w in widths:
            if x+w>p.right():
                break
            g.dot(QPointF(x+5,g.plot.top()+h*.5),4.,color)
            g.label(QRectF(x+10,g.plot.top(),w-16,h),text)
            x += w
        last = p.left()-4
        for i,t in enumerate(times):
            text = str(t)
            width = fm.horizontalAdvance(text)+6.
            x = min(p.right()-width,max(p.left(),xs[i]-width*.5))
            if x>=last+4:
                g.label(QRectF(x,p.bottom()+6,width,h),text,T("color.text.secondary"))
                last = x+width

    def hit_test(self,pos):
        for path,samples in reversed(self._areas):
            if path.contains(pos):
                i = min(len(samples)-1,max(0,int((pos.x()-self._left)/self._step)))
                if samples[i]:
                    return dict(samples[i])
        return None

    def tooltip_value(self,hit):
        label = self.opt.get("totalLabel","Σ")
        return f'{hit["x"]}   {format_value(hit["value"])}   {label} {format_value(hit["total"])}'
