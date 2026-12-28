# -*- coding: utf-8 -*-
"""显式构成与转化模式。几何、标签、键盘和导出共用同一份分母与源行索引。"""

from math import cos, sin, radians, fsum, isfinite

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QFontMetricsF

from .._draw import annular_sector
from ..theme import T
from .axes import chart_font, format_value
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink
from .series_hierarchy import _parse_pct
from .styles import _number, _color


def _values(opt):
    values = []
    keys = set()
    for i,row in enumerate(rows(opt.get("data",[]))):
        if not isinstance(row,dict):
            row = dict(value=row)
        v = _number(row.get("value"),f"data[{i}].value")
        name = str(row.get("name",""))
        key = row.get("id",i)
        if not isinstance(key,(str,int)) or key in keys:
            raise ValueError(f"data[{i}].id 需要唯一的整数或字符串")
        keys.add(key)
        color = (row.get("itemStyle") or {}).get("color",row.get("color"))
        if color is not None:
            _color(color,f"data[{i}].color")
        values.append(dict(id=key,name=name,value=v,sourceIndices=[i],color=color))
    return values


def _font(size=None):
    return QFontMetricsF(chart_font(size or T("font.md")))


def _text(g,rect,label,size=None,color=None):
    size = size or T("font.md")
    fm = _font(size)
    if rect.width()>=fm.height() and rect.height()>=fm.height():
        g.label(rect,fm.elidedText(str(label),Qt.ElideRight,max(0,int(rect.width()-2))),color,size)


def _contrast(fill):
    from .cartesian_style import _contrast as contrast
    return contrast(fill)


def _pct(value):
    return "—" if value is None else format_value(round(value,1))+"%"


def _orb(center,radius):
    return QRectF(center.x()-radius,center.y()-radius,radius*2,radius*2)


def _radial(center,radius,theta):
    return center+QPointF(radius*cos(radians(theta)),-radius*sin(radians(theta)))


def _length(v,path):
    if isinstance(v,str) and v.strip().endswith("%"):
        v = float(v.strip()[:-1])
    return _number(v,path)


class _Proportions(Layer):
    grid = False
    view_state = (("active","activeId"),)

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        self.active = None

    def activate_item(self,info):
        self.active = None if self.active==info["id"] else info["id"]
        self.chart.invalidate_layout()
        self.chart.invalidate_series_layer()
        self.chart.update()

    def _brush(self,row,i):
        palette = self.chart.palette()
        style = self.opt.get("itemStyle") or {}
        return ink(row["color"] or style.get("color"),palette[i%len(palette)],style.get("opacity",1.))

    def tooltip_value(self,hit):
        from .readout import render, settings
        value = render(hit["value"], settings(self.chart, self, hit))
        return f'{value}   ·   {_pct(hit["percent"])}'


def _radii(opt):
    radius = opt.get("radius",["50%","92%"])
    if not isinstance(radius,(tuple,list)):
        return 0,radius
    if len(radius)!=2:
        raise ValueError("radius 需要外半径或内外半径")
    return radius


@mode("pie","sectors")
class Sectors(_Proportions):
    """扇区实际夹角按原值比例计算，空隙居中分摊，合并项保留原始索引。"""

    @staticmethod
    def validate(opt,option):
        values = _values(opt)
        try:
            fsum(row["value"] for row in values)
        except OverflowError:
            raise ValueError("合计超出范围") from None
        for v in _radii(opt):
            _length(v,"radius")
        if not isfinite(opt.get("startAngle",0.)):
            raise ValueError("startAngle 需要有限角度")
        _number(opt.get("padAngle",1.),"padAngle",360)
        _number(opt.get("minPercent",0.),"minPercent",100.)
        if opt.get("minPercent") and not str(opt.get("otherLabel","")):
            raise ValueError("合并小扇区时请指定 otherLabel")
        for key in ("totalLabel","labelLine","label"):
            if key in opt and not isinstance(opt[key],dict):
                raise TypeError(f"{key} 需要映射")
        if opt.get("label",{}).get("position","side") not in ("side","inside","outside","center"):
            raise ValueError("label.position 无效")
        line = opt.get("labelLine",{})
        for key in ("length","width"):
            if key in line:
                _number(line[key],"labelLine."+key)
        if "color" in line:
            _color(line["color"],"labelLine.color")

    def build(self,g):
        values = _values(self.opt)
        self._legend = []
        total = fsum(v["value"] for v in values)
        if not total:
            self.active = None
            _text(g,g.plot,self.opt.get("emptyText","—"),T("font.title.lg"),T("color.text.secondary"))
            return
        threshold = self.opt.get("minPercent",0.)
        parts,small = [],[]
        for row in values:
            if row["value"]>0:
                (small if row["value"]/total*100<threshold else parts).append(row)
        if small:
            parts.append(dict(id=("other",),value=fsum(v["value"] for v in small),
                              sourceIndices=[v["sourceIndices"][0] for v in small],
                              name=self.opt["otherLabel"],color=None))
        if self.active not in {r["id"] for r in parts}:
            self.active = None
        label = self.opt.get("label",{})
        position = label.get("position","side") if label.get("show",True) else None
        fm = _font()
        h = fm.height()+8
        p = g.plot.adjusted(6,6,-6,-6)
        if p.width()<24 or p.height()<24:
            return
        area = QRectF(p)
        if position=="outside" and p.width()<fm.height()*17:
            position = "side"
        table = None
        if position=="side":
            if p.width()>=fm.height()*20 and p.height()>=len(parts)*h:
                w = min(p.width()*.42,max(fm.height()*9,p.width()*.32))
                area.setRight(p.right()-w-12)
                table = QRectF(p.right()-w,p.center().y()-len(parts)*h*.5,w,len(parts)*h)
            elif p.height()-len(parts)*h>=fm.height()*8:
                area.setBottom(p.bottom()-len(parts)*h-6)
                table = QRectF(p.left(),p.bottom()-len(parts)*h,p.width(),len(parts)*h)
            else:
                position = "inside"
        center = area.center()
        base = min(area.height(),area.width()*(.56 if position=="outside" else 1))*.5
        lo,hi = _radii(self.opt)
        outer = min(base,max(0.,_parse_pct(hi,base)))
        inner = min(outer,max(0.,_parse_pct(lo,base)))
        theta = 90.-float(self.opt.get("startAngle",0.))
        outside = {1:[],-1:[]}
        for k,row in enumerate(parts):
            share = row["value"]/total
            sweep = share*360.
            gap = min(sweep*.5,self.opt.get("padAngle",1.)) if len(parts)>1 else 0.
            mid = theta-.5*sweep
            active = self.active==row["id"]
            r = min(base,outer+(4. if active else 0.))
            shape = annular_sector(_orb(center,r),_orb(center,inner) if inner else None,
                                   theta-gap*.5,gap-sweep)
            theta-=sweep
            pos = _radial(center,(inner+r)*.5,mid)
            c = self._brush(row,k)
            g.shape(shape,c,ink(T("color.text.primary")) if active else None,1.4)
            key = row["sourceIndices"][0]
            self.hit(shape,key,row["value"],pos,id=row["id"],name=row["name"],color=c,
                     sourceIndices=row["sourceIndices"],percent=share*100,total=total,
                     share=share,selected=active,sector=k)
            pct = _pct(share*100)
            if table:
                band = QRectF(table.left(),table.top()+k*h,table.width(),h)
                cap = min(table.width()*.5,fm.horizontalAdvance("100.0%")+6)
                g.box(QRectF(band.left(),band.center().y()-5,12,10),c,radius=2)
                _text(g,band.adjusted(16,0,-cap,0),row["name"])
                _text(g,QRectF(band.right()-cap,band.top(),cap,h),pct)
                self._legend.append((band,self._hits[-1][1]))
            elif position=="outside":
                side = 1 if cos(radians(mid))>=0 else -1
                outside[side].append((_radial(center,r,mid),c,row["name"]+" "+pct))
            elif position=="inside" and (r-inner)>fm.height() and radians(sweep)*(r+inner)*.5>fm.horizontalAdvance(pct)+6:
                _text(g,QRectF(pos.x()-fm.horizontalAdvance(pct)*.5-3,pos.y()-h*.5,
                              fm.horizontalAdvance(pct)+6,h),pct,color=_contrast(c))
        self._outside(g,outside,center,outer,h)
        title = self.opt.get("totalLabel",{})
        if inner>fm.height() and title.get("show",True):
            txt = title.get("text","")
            sz = T("font.display") if inner>48 else T("font.title.sm")
            hh = _font(sz).height()+2
            y = center.y()-(hh+(h if txt else 0))*.5
            _text(g,QRectF(center.x()-inner*.84,y,inner*1.68,hh),format_value(total),sz)
            if txt and inner*1.68>=hh+h:
                _text(g,QRectF(center.x()-inner*.75,y+hh,inner*1.5,h),txt,
                      T("font.sm"),T("color.text.secondary"))

    def _outside(self,g,outside,center,r,h):
        line = self.opt.get("labelLine",{})
        for sign,items in outside.items():
            if not items:
                continue
            p = g.plot.adjusted(4,4,-4,-4)
            edge = center.x()+sign*(r+line.get("length",12.))
            width = p.right()-edge if sign==1 else edge-p.left()
            if width<h:
                continue
            items.sort(key=lambda v:v[0].y())
            count = min(len(items),int(p.height()/h))
            y = p.top()+h*.5
            for j,(source,c,text) in enumerate(items[:count]):
                here = min(max(y,source.y()),p.bottom()-h*(count-j-.5))
                if line.get("show",True):
                    g.line([source,QPointF(edge-sign*6,here),QPointF(edge,here)],
                           ink(line.get("color"),c),line.get("width",1.))
                _text(g,QRectF(edge+2 if sign==1 else p.left(),here-h*.5,width-2,h),text,T("font.sm"))
                y = here+h

    def hit_test(self,pos):
        for band,info in getattr(self,"_legend",()):
            if band.contains(pos):
                return dict(info)
        return super().hit_test(pos)


@mode("funnel","conversion")
class Conversion(_Proportions):
    """保持数据源的业务顺序，明确选择以上一步或首步作分母，缺失比率不替换成零。"""

    @staticmethod
    def validate(opt,option):
        _values(opt)
        if opt.get("denominator","previous") not in ("previous","first"):
            raise ValueError("denominator 需要 previous 或 first")
        if opt.get("sort","none")!="none":
            raise ValueError("转化率要求保留步骤原序")
        _number(opt.get("gap",4.),"gap")
        _number(opt.get("minSize",0.),"minSize",1.)
        label = opt.get("label",{})
        if not isinstance(label,dict) or label.get("position","outside") not in ("inside","outside"):
            raise ValueError("label.position 需要 inside 或 outside")

    def build(self,g):
        from .primitives import path_of
        items = _values(self.opt)
        if not items:
            self.active = None
            return
        peak = max(row["value"] for row in items)
        label = self.opt.get("label",{})
        fmt = self.opt.get("denominator","previous")
        p = g.plot.adjusted(6,6,-6,-6)
        gap = min(p.height()/(len(items)*2),self.opt.get("gap",4.))
        h = (p.height()-gap*(len(items)-1))/len(items)
        if p.width()<10 or h<1:
            return
        fm = _font()
        show = bool(label.get("show",True) and h>=fm.height())
        side = show and label.get("position","outside")=="outside" and p.width()>=fm.height()*13
        name_width = min(p.width()*.24,max(fm.horizontalAdvance(v["name"]) for v in items)+16) if side else 0.
        number_width = min(p.width()*.31,fm.horizontalAdvance("1234567    100.0%")+14) if side else 0.
        area = p.adjusted(name_width,0,-number_width,0)
        fraction = self.opt.get("minSize",0.)
        def width(row):
            if not row["value"]:
                return 0.
            return area.width()*(fraction+(1.-fraction)*(row["value"]/peak))
        if self.active not in {r["id"] for r in items}:
            self.active = None
        cx = area.center().x()
        for i,row in enumerate(items):
            v = row["value"]
            prev = items[i-1 if i else 0]["value"]
            first = items[0]["value"]
            base = prev if fmt=="previous" else first
            pct = v/base*100. if base else None
            y = p.top()+i*(gap+h)
            top = width(row)*.5
            bottom = width(items[i+1])*.5 if i+1<len(items) else top
            path = path_of([QPointF(cx-top,y),QPointF(cx+top,y),QPointF(cx+bottom,y+h),
                            QPointF(cx-bottom,y+h)],True)
            color = self._brush(row,i)
            active = self.active==row["id"]
            g.shape(path,color,ink(T("color.text.primary")) if active else None,1.5)
            hit = QRectF(p.left(),y,p.width(),h)
            self.hit(hit,i,v,QPointF(cx,y+h*.5),name=row["name"],id=row["id"],
                     color=color,percent=pct,denominator=base,denominatorMode=fmt,
                     previousShare=v/prev if prev else None,totalShare=v/first if first else None,
                     selected=active)
            if not show:
                continue
            values = format_value(v)
            if label.get("showRate",True):
                values+="    "+_pct(pct)
            if side:
                _text(g,QRectF(p.left(),y,name_width-6,h),row["name"])
                text_box = QRectF(area.right()+6,y,number_width-6,h)
                if label.get("showRate",True) and text_box.width()>=fm.horizontalAdvance("000000  100.0%")+4:
                    text_box.setWidth(text_box.width()*.5)
                    _text(g,text_box,format_value(v))
                    _text(g,text_box.translated(text_box.width(),0),_pct(pct),T("font.sm"),T("color.text.secondary"))
                elif text_box.width()<fm.horizontalAdvance(values)+2 and h>=fm.height()*2+2:
                    text_box.setHeight(h*.5)
                    _text(g,text_box,format_value(v))
                    if label.get("showRate",True):
                        _text(g,text_box.translated(0,h*.5),_pct(pct),T("font.sm"),T("color.text.secondary"))
                else:
                    _text(g,text_box,values,T("font.sm"))
            else:
                text = row["name"]+"    "+values
                if min(top,bottom)*2>=fm.horizontalAdvance(text)+6:
                    _text(g,hit,text,color=_contrast(color))
                else:
                    w = min(hit.width(),fm.horizontalAdvance(text)+16)
                    back = QRectF(cx-w/2,y+(h-fm.height())*.5-1,w,fm.height()+2)
                    g.box(back,ink(T("color.bg.base"),opacity=.92),radius=4)
                    _text(g,back,text,T("font.sm"))
