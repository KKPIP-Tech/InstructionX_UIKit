# -*- coding: utf-8 -*-
"""三元成分和复阻抗坐标。图符仍由二维散点、折线的显式几何变体绘制。"""

from math import isfinite, sqrt, log2

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, mode
from .frames import rows
from .primitives import ellipse, ink, path_of
from .template_layers import marker, check_symbol


def composition(values, total=100., tolerance=1.e-6):
    if (len(values)!=3 or any(x is None or not isfinite(x) or x<0 for x in values)
            or abs(sum(values)-total)>tolerance or sum(values)<=0):
        return None
    a,b,c = np.asarray(values,dtype=float)/sum(values)
    return c+a*.5,a*sqrt(3)*.5


def fractions(x,y,total=100.):
    a = y*2./sqrt(3)
    c = x-a*.5
    b = 1-a-c
    if min(a,b,c)<-1.e-10 or not all(map(isfinite,(a,b,c))):
        return None
    return (np.clip([a,b,c],0.,1.)*total).tolist()


def _label(geom, point, text, color=None, width=68):
    geom.label(QRectF(point.x()-width/2,point.y()-10,width,20),text,color)


class ProjectionLayer(Layer):
    grid = False

    def active(self):
        return getattr(self,"_selected",self.opt.get("highlight"))

    def activate_item(self, info):
        idx = info["dataIndex"]
        self._selected = None if self.active()==idx else idx
        self.chart.invalidate_layout()
        self.chart.invalidate_series_layer()
        self.chart.update()

    def selected_in(self, rect):
        return [dict(hit) for _,hit in self._hits if rect.contains(hit["pos"])]

    def _panel(self, geom, rows):
        if self.panel is None:
            return
        p = self.panel
        for i,(label,value) in enumerate(rows):
            top = p.center().y()+(i-.5*len(rows))*28
            geom.label(QRectF(p.left(),top,p.width()*.46,26),label,ink(T("color.text.secondary")))
            geom.label(QRectF(p.left()+p.width()*.46,top,p.width()*.54,26),value)

    def _area(self,geom):
        p = geom.plot.adjusted(38.,28.,-38.,-28.)
        self.panel = None
        if p.width()>=500 and self.opt.get("readout",True):
            space = min(240,p.width()*.36)
            self.panel = QRectF(p.right()-space,p.top(),space,p.height())
            p.setRight(self.panel.left()-24)
        return p


@mode("scatter","ternary")
class Ternary(ProjectionLayer):
    _point_hits = True

    @staticmethod
    def validate(opt,option):
        if len(opt["vertices"])!=3:
            raise ValueError("vertices 需要三个顶点标签")
        for key in ("total","symbolSize","binSize"):
            if key in opt and (not isfinite(opt[key]) or opt[key]<=0):
                raise ValueError(f"{key} 需要正数")
        if not isinstance(opt.get("divisions",5),int) or not 2<=opt.get("divisions",5)<=100:
            raise ValueError("divisions 需要在 2 到 100 之间")
        if not 0<=opt.get("tolerance",1.e-6)<opt.get("total",100.):
            raise ValueError("tolerance 不能为负或超过总量")
        check_symbol(opt.get("symbol","circle"))
        for i,item in enumerate(rows(opt.get("data",[]))):
            v = item.get("value") if isinstance(item,dict) else item
            if v is None or len(v)!=3:
                raise ValueError(f"data[{i}] 应具有三个分量")
            if isinstance(item,dict) and not isinstance(item.get("group",0),(int,np.integer)):
                raise ValueError(f"data[{i}].group 需要整数")
            composition(v,opt.get("total",100.),opt.get("tolerance",1.e-6))

    def project(self, values):
        xy = composition(values,self.total,self.opt.get("tolerance",1.e-6))
        return self.point(*xy) if xy else None

    def unproject(self, pos):
        return fractions((pos.x()-self.corner.x())/self.side,(self.corner.y()-pos.y())/self.side,self.total)

    def point(self,x,y):
        return self.corner+QPointF(x*self.side,-y*self.side)

    def build(self,geom):
        p = self._area(geom)
        self.side = max(1.,min(p.width(),p.height()*2/sqrt(3)))
        self.total = self.opt.get("total",100.)
        self.corner = p.center()+QPointF(-self.side*.5,self.side*sqrt(3)*.25)
        a,b,c = self.point(.5,sqrt(3)*.5),self.point(0,0),self.point(1,0)
        ticks = self.opt.get("divisions",5)
        edge = ink(self.opt.get("gridColor"),T("color.border"))
        geom.shape(path_of([a,b,c],True),ink(T("color.bg.canvas"),opacity=.7),self.color(),1.6)
        for i in range(1,ticks):
            t = i/ticks
            for x,y,z,offset in ((a,b,c,QPointF(-17,0)),(b,c,a,QPointF(0,12)),(c,a,b,QPointF(17,0))):
                start = x*t+y*(1.-t)
                geom.line([start,x*t+z*(1.-t)],edge)
                if self.side/ticks>29:
                    _label(geom,start+offset,f"{t*self.total:.3g}",ink(T("color.text.secondary")))
        for q,name,delta in zip((a,b,c),self.opt["vertices"],[(0,-14),(-10,14),(10,14)]):
            _label(geom,q+QPointF(*delta),str(name))
        records = rows(self.opt.get("data",[]))
        self.rejected, bins = [],{}
        width = self.opt.get("binSize",4.)
        group = self.opt.get("bin",len(records)>max(500,self.side**2/100))
        for i,item in enumerate(records):
            meta = item if isinstance(item,dict) else {}
            values = meta.get("value",item)
            pos = self.project(values)
            if pos is None:
                self.rejected.append(i)
                continue
            key = (int(pos.x()/width),int(pos.y()/width)) if group and i!=self.active() else i
            bins.setdefault(key,[]).append((i,pos,meta,values))
        self.bins = len(bins)
        for bucket in sorted(bins.values(),key=lambda items:items[0][0]==self.active()):
            i,pos,meta,v = bucket[0]
            selected = i==self.active()
            size = self.opt.get("symbolSize",8.)+min(8,log2(len(bucket)))
            base = ink(meta.get("color"),self.chart.palette()[int(meta.get("group",0))%len(self.chart.palette())])
            if selected:
                size += 5
                base = ink(self.opt.get("accentColor"),T("color.danger"))
                for end in ((a,b,v[0]),(b,c,v[1]),(c,a,v[2])):
                    t = end[2]/self.total
                    geom.polyline([pos,end[0]*t+end[1]*(1-t)],{"type":"dashed"},base)
                self._panel(geom,[(str(label),f"{n:.5g}") for label,n in zip(self.opt["vertices"],v)])
            geom.shape(marker(pos,size,self.opt.get("symbol","circle")),base,ink(T("color.bg.elevated")),1.5)
            self.hit(ellipse(pos,max(5.,size/2)),i,list(v),pos,rawValue=list(v),count=len(bucket),
                     sourceIndices=[r[0] for r in bucket],components=list(v),group=meta.get("group",0),
                     color=base, name=str(meta.get("name") or ""))

    @staticmethod
    def tooltip_value(info):
        return " / ".join(f"{x:.5g}" for x in info["components"])+f"   n={info['count']}"


def reflection(impedance, reference):
    """基准阻抗为正实数。只显示被动负载所在的单位反射圆盘。"""
    if not isfinite(reference) or reference<=0:
        raise ValueError("reference 需为正实数")
    if impedance is None:
        return None
    z = complex(*impedance) if isinstance(impedance,(list,tuple,np.ndarray)) else complex(impedance)
    if z.real<0 or not isfinite(z.real) or not isfinite(z.imag):
        return None
    return (z-reference)/(z+reference)


def impedance(gamma, reference):
    if not isfinite(reference) or reference<=0:
        raise ValueError("reference 需为正实数")
    gamma = complex(gamma)
    if not isfinite(abs(gamma)) or abs(gamma)>1+1.e-10 or abs(1-gamma)<1.e-12:
        return None
    z = reference*(1+gamma)/(1-gamma)
    return complex(max(0.,z.real),z.imag)


def _scan(opt):
    last = None
    for i,row in enumerate(rows(opt.get("data",[]))):
        if row is None:
            yield None
            last = None
            continue
        if len(row)==3:
            freq,real,imag = row
            z = complex(real,imag) if real is not None and imag is not None else None
        elif len(row)==2:
            freq,z = row
        else:
            raise ValueError(f"data[{i}] 需要频率和复阻抗")
        gamma = reflection(z,opt["reference"])
        if gamma is None or freq is None or not isfinite(freq):
            yield None
            last = None
            continue
        if last is not None and abs(freq-last)>opt.get("maxGap",float("inf")):
            yield None
        last = freq
        yield i,freq,complex(z),gamma


@mode("line","smith")
class Smith(ProjectionLayer):
    @staticmethod
    def validate(opt,option):
        reflection(0.,opt["reference"])
        for key in ("resistance","reactance"):
            if any(not isfinite(r) or r<=0 for r in opt.get(key,())):
                raise ValueError(f"{key} 刻度应为正实数")
        if "maxGap" in opt and (not isfinite(opt["maxGap"]) or opt["maxGap"]<=0):
            raise ValueError("maxGap 需要正数")
        list(_scan(opt))

    def _point(self,w):
        return self.center+QPointF(w.real*self.radius,-w.imag*self.radius)

    def project(self,z):
        w = reflection(z,self.opt["reference"])
        return self._point(w) if w is not None else None

    def unproject(self,p):
        q = (p-self.center)/self.radius
        z = impedance(complex(q.x(),-q.y()),self.opt["reference"])
        return [z.real,z.imag] if z is not None else None

    def build(self, geom):
        from .series_field import arrow
        p = self._area(geom)
        self.radius,self.center = max(1.,min(p.width(),p.height())*.5),p.center()
        border = ink(self.opt.get("gridColor"),T("color.border.strong"))
        fine = ink(self.opt.get("gridColor"),T("color.border"))
        circle = ellipse(self.center,self.radius)
        geom.shape(circle,ink(T("color.bg.canvas"),opacity=.62),self.color(),1.7)
        geom.line([self._point(-1),self._point(1)],border)
        for r in self.opt.get("resistance",(.2,.5,1.,2.,5.)):
            center = self._point(r/(1+r))
            geom.shape(ellipse(center,self.radius/(1+r)),None,fine)
            _label(geom,self._point((r-1)/(r+1))+QPointF(0,12),f"{r:g}")
        for x in self.opt.get("reactance",(.2,.5,1.,2.,5.)):
            for sign in (1.,-1.):
                # 归一化电阻从零扫到无穷，参数 u=r/(1+r)，只取圆盘内部。
                u = np.linspace(0.,1.,97)
                v = u+(1-u)*(1j*x*sign)
                w = (v-(1-u))/(v+(1-u))
                geom.line([self._point(k) for k in w],fine)
        for w,offset,label in ((1j,(0,-13),"+j"),(-1j,(0,13),"−j"),(1,(12,0),"∞"),(-1,(-12,0),"0")):
            _label(geom,self._point(w)+QPointF(*offset),label)
        self.runs,run = [],[]
        for sample in _scan(self.opt):
            if sample is None:
                if run:
                    self.runs.append(run)
                run = []
            else:
                run.append(sample)
        if run:
            self.runs.append(run)
        active = self.active()
        self._pick_strokes = None
        style = self.opt.get("lineStyle") or {}
        for run in self.runs:
            points = [self._point(s[-1]) for s in run]
            geom.polyline(points,style,self.color())
            if len(run)>2 and self.opt.get("direction",True):
                a,b = points[len(run)//3-1],points[len(run)//3]
                if (b-a).manhattanLength()>1.e-7:
                    d = (b-a)*(11/(b-a).manhattanLength())
                    arrow(geom,b-d,b+d,self.color(),style.get("width",2.),7.)
            for point,(i,f,z,w) in zip(points,run):
                if self.opt.get("showSymbol") is True or len(run)==1:
                    geom.dot(point,2.5,self.color())
                self.hit(ellipse(point,7.),i,[z.real,z.imag],point,frequency=f,reference=self.opt["reference"],
                         reflection=[w.real,w.imag],rawValue=[f,z.real,z.imag],
                         color=(ink(self.opt.get("accentColor"), T("color.danger")) if i == active
                                else ink(style.get("color"), self.color())))
        readout = [("Z₀",f"{self.opt['reference']:g} Ω")]
        if self._hits:
            chosen = next((row for _,row in self._hits if row["index"]==active),None)
            if chosen:
                geom.dot(chosen["pos"],6,ink(self.opt.get("accentColor"),T("color.danger")),
                         ink(T("color.bg.elevated")),2.)
                readout += [("f",f"{chosen['frequency']:g} {self.opt.get('frequencyUnit','')}"),
                            ("Z",f"{complex(*chosen['value']):.3g} Ω"),("Γ",f"{complex(*chosen['reflection']):.3g}")]
        self._panel(geom,readout)

    def hit_test(self, pos):
        match = self._stroke_hit(pos, self._coord)
        return match[1] if match else None

    def _stroke_hit(self, pos, coord, *, axis=False):
        if not self._hits or not self._geometry.plot.contains(pos):
            return None
        # 无效阻抗和过大的频率间隔分段处理，避免跨越空白直连。
        from .stroke import Stroke
        if self._pick_strokes is None:
            self._pick_strokes = []
            offset = 0
            for run in self.runs:
                points = [row["pos"] for _, row in self._hits[offset:offset+len(run)]]
                self._pick_strokes.append((offset, Stroke(points)))
                offset += len(run)
        best = None
        for offset, stroke in self._pick_strokes:
            hit = stroke.nearest(pos, self._geometry.plot, 12.)
            if hit and (best is None or hit[0] <= best[0]):
                best = hit[0], dict(self._hits[offset+hit[1]][1])
        return best

    def tooltip_value(self, hit):
        frequency = f"{hit['frequency']:g} {self.opt.get('frequencyUnit','')}".strip()
        return f"f={frequency}  Z={complex(*hit['value']):.4g} Ω  Γ={complex(*hit['reflection']):.4g}"
