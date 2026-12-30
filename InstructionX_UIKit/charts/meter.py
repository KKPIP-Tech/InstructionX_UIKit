# -*- coding: utf-8 -*-
"""分段刻度仪表。阈值、目标、峰值和读数时刻由宿主给出，越界读数只限制指针位置。"""

from math import isfinite
from numbers import Real

from PySide6.QtCore import QRectF

from .._draw import annular_sector
from ..theme import T
from .axes import format_value
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink, path_of, ellipse
from .series_hierarchy import _parse_pct
from .shares import _font, _length, _orb, _radial, _text
from .styles import _color, _number


def _reading(opt):
    data = rows(opt.get("data",[]))
    if not len(data):
        return None
    if len(data)!=1:
        raise ValueError("每个仪表只接受一条当前读数")
    return data[0] if isinstance(data[0],dict) else {"value":data[0]}


def _limit(key,v):
    if isinstance(v,bool) or not isinstance(v,Real) or not isfinite(v):
        raise ValueError(f"{key} 需要有限数值")
    return v


_ROLES = ("color.success","color.warning","color.danger","color.text.primary","color.text.secondary")


def _color_of(c):
    return ink(T(c) if isinstance(c,str) and c in _ROLES else c)


@mode("gauge","thresholds")
class Meter(Layer):
    grid = False

    @staticmethod
    def validate(opt,option):
        lo = _limit("min",opt.get("min",0.))
        hi = _limit("max",opt.get("max",100.))
        if not lo<hi or not isfinite(hi-lo):
            raise ValueError("仪表需要递增的有限量程")
        for k in ("startAngle","endAngle"):
            if k in opt:
                _limit(k,opt[k])
        for field in ("pointer","anchor","axisLine","progress","title","detail","targetStyle"):
            if not isinstance(opt.get(field,{}),dict):
                raise TypeError(f"{field} 需要映射")
            for k in ("width","size","fontSize"):
                if k in opt.get(field,{}):
                    _number(opt[field][k],field+"."+k)
            if "color" in opt.get(field,{}):
                _color(opt[field]["color"],field+".color")
        _length(opt.get("radius","96%"),"radius")
        _length(opt.get("pointer",{}).get("length","64%"),"pointer.length")
        style = opt.get("axisLine",{}).get("lineStyle",{})
        if not isinstance(style,dict):
            raise TypeError("axisLine.lineStyle 需要映射")
        _number(style.get("width",14.),"axisLine.lineStyle.width")
        prev = 0.
        bands = style.get("color",())
        for slot in bands:
            if not isinstance(slot,(list,tuple)) or len(slot)!=2:
                raise ValueError("axisLine.lineStyle.color 需要比例与颜色的分段列表")
            end,c = slot
            if not prev<_number(end,"axisLine.lineStyle.color",1.):
                raise ValueError("色带分界应严格递增")
            if not isinstance(c,str) or c not in _ROLES:
                _color(c,"axisLine.lineStyle.color")
            prev = end
        if prev not in (0.,1.):
            raise ValueError("色带应覆盖到刻度终点 1")
        if "bandLabels" in opt and len(opt["bandLabels"])!=len(bands):
            raise ValueError("bandLabels 数量须与色带相同")
        split = opt.get("splitNumber",5)
        if not isinstance(split,int) or not 1<=split<=100:
            raise ValueError("splitNumber 需要 1 至 100 的整数")
        row = _reading(opt)
        if row is not None:
            _limit("data[0].value",row.get("value"))
        for source in (opt,row or {}):
            for k in ("target","peak"):
                if source.get(k) is not None:
                    _limit(k,source[k])

    def build(self,g):
        row = _reading(self.opt)
        if row is None:
            return
        opt = self.opt
        p = g.plot.adjusted(6,6,-6,-6)
        if min(p.width(),p.height())<32:
            return
        v = row["value"]
        lo,hi = opt.get("min",0.),opt.get("max",100.)
        target = row.get("target",opt.get("target"))
        peak = row.get("peak",opt.get("peak"))
        start = opt.get("startAngle",225.)%360
        arc = (start-opt.get("endAngle",-45.))%360 or 360.
        def angle(x):
            return start-arc*max(0.,min(1.,(x-lo)/(hi-lo)))
        style = opt.get("axisLine",{}).get("lineStyle",{})
        bands = style.get("color") or [(1.,T("color.bg.muted"))]
        band_names = opt.get("bandLabels",())
        fm = _font()
        h = fm.height()+10
        area = QRectF(p)
        legend = None
        if band_names and p.width()>=fm.height()*23 and p.height()>=h*len(bands):
            w = min(p.width()*.36,max(fm.horizontalAdvance(str(v)) for v in band_names)+36)
            area.setRight(p.right()-w-10)
            legend = QRectF(p.right()-w,p.center().y()-len(bands)*h*.5,w,h)
        center = area.center()
        R = min(area.width(),area.height())*.5
        radius = min(R-4.,max(10.,_parse_pct(opt.get("radius","96%"),R)))
        width = min(radius*.28,style.get("width",14.))
        prev = 0.
        for j,(end,c) in enumerate(bands):
            color = _color_of(c)
            gap = min(.5,arc*(end-prev)*.15) if len(bands)>1 else 0.
            arcpath = annular_sector(_orb(center,radius),_orb(center,radius-width),
                                     start-prev*arc-gap*.5,-arc*(end-prev)+gap)
            g.shape(arcpath,color)
            if legend:
                band = legend.translated(0,j*h)
                g.box(QRectF(band.left()+2,band.center().y()-5,12,10),color,radius=2)
                _text(g,band.adjusted(16,0,0,0),band_names[j])
            prev = end
        fg = ink(T("color.text.primary"))
        secondary = ink(T("color.text.secondary"))
        base = ink(self.color())
        progress = opt.get("progress",{})
        if progress.get("show",False) and v>lo:
            d = min(radius*.1,progress.get("width",4.))
            g.shape(annular_sector(_orb(center,radius-width-2),_orb(center,radius-width-2-d),
                                   start,angle(v)-start),ink(progress.get("color"),base))
            width+=d+2
        divisions = opt.get("splitNumber",5)
        accepted = []
        scale = radius-width-5
        if scale>8:
            for i in range(divisions*4+1):
                theta = start-arc*i/(divisions*4)
                major = i%4==0
                g.line([_radial(center,scale,theta),_radial(center,scale*(.93 if major else .97),theta)],
                       fg if major else secondary,1.4 if major else .8)
                if major and scale>fm.height()*3:
                    pt = _radial(center,scale*.79,theta)
                    text = format_value(lo+(hi-lo)*i/(divisions*4))
                    w = fm.horizontalAdvance(text)+6
                    box = QRectF(pt.x()-w*.5,pt.y()-h*.5,w,h)
                    if area.contains(box) and not any(box.intersects(b) for b in accepted):
                        _text(g,box,text,T("font.sm"))
                        accepted.append(box)
        if target is not None and lo<=target<=hi:
            ts = opt.get("targetStyle",{})
            g.line([_radial(center,radius-width-4,angle(target)),_radial(center,radius+4,angle(target))],
                   ink(ts.get("color"),fg),ts.get("width",2.5))
        pointer = opt.get("pointer",{})
        theta = angle(v)
        end = _radial(center,min(radius,_parse_pct(pointer.get("length","64%"),radius)),theta)
        if pointer.get("show",True):
            half = min(radius*.14,pointer.get("width",9.)*.5)
            g.shape(path_of([_radial(center,half,theta+90.),end,_radial(center,half,theta-90.)],True),
                    ink(pointer.get("color"),base))
        anchor = opt.get("anchor",{})
        if anchor.get("show",True):
            size = min(radius*.15,anchor.get("size",14.)*.5)
            g.dot(center,size,ink(anchor.get("color"),base))
            g.dot(center,size*.4,ink(T("color.bg.base")))
        name = str(row.get("name",self.name))
        unit = str(opt.get("unit",""))
        title,detail = opt.get("title",{}),opt.get("detail",{})
        sz = detail.get("fontSize",T("font.display") if radius>103 else T("font.title.sm"))
        dh = _font(sz).height()+2
        y = center.y()+radius*.21
        if detail.get("show",True):
            _text(g,QRectF(center.x()-.57*radius,y,1.14*radius,dh),format_value(v)+unit,
                  sz,detail.get("color"))
            y+=dh
        if title.get("show",True) and y+h<=area.bottom():
            _text(g,QRectF(center.x()-.64*radius,y,radius*1.28,h),
                  name,title.get("fontSize",T("font.sm")),title.get("color",secondary))
        if row.get("stale") and row.get("timestamp") is not None:
            line = (str(opt.get("staleLabel",""))+" "+str(row["timestamp"])).strip()
            _text(g,QRectF(area.left(),area.bottom()-h,area.width(),h),line,
                  T("font.sm"),T("color.warning"))
        self.hit(ellipse(center,radius),0,v,end,name=name,unit=unit,peak=peak,target=target,
                 timestamp=row.get("timestamp"),stale=bool(row.get("stale")),
                 outOfRange=not lo<=v<=hi,angle=theta)

    def tooltip_value(self,hit):
        fields = [format_value(hit["value"])+hit["unit"]]
        for field in ("peak","target"):
            if hit[field] is not None:
                prefix = self.opt.get(field+"Label","")
                fields.append((str(prefix)+" " if prefix else "")+format_value(hit[field])+hit["unit"])
        if hit.get("timestamp") is not None:
            fields.append(str(hit["timestamp"]))
        return "   ·   ".join(fields)
