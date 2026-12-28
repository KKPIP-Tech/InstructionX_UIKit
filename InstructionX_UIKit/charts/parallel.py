# -*- coding: utf-8 -*-
"""平行坐标。按原始维度序号保留筛选条件和显示顺序。"""

from math import isfinite
from numbers import Real

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF

from ..theme import T
from ._utils import dist_point_segment
from .axes import chart_font, format_value
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink, path_of


def _state(n,order,filters):
    if not isinstance(order,(tuple,list)) or not all(type(i) is int for i in order) or sorted(order)!=list(range(n)):
        raise ValueError("axisOrder 需要所有维度下标的一个排列")
    if not isinstance(filters,dict):
        raise TypeError("axisFilters 需要按维度给出范围")
    result = {}
    for key,span in filters.items():
        if isinstance(key,str) and key.isdecimal():
            key = int(key)
        if type(key) is not int or key not in range(n) or key in result:
            raise ValueError("axisFilters 存在无效或重复维度")
        if (not isinstance(span,(tuple,list)) or len(span)!=2
                or not all(isinstance(v,Real) and isfinite(v) for v in span) or span[0]>span[1]):
            raise ValueError("axisFilters 需要递增的两个有限数")
        result[key] = tuple(span)
    return tuple(order),result


def _rows(opt,n):
    for i,row in enumerate(rows(opt.get("data",[]))):
        data = row if isinstance(row,dict) else {}
        values = data.get("value",row)
        if values is None:
            continue
        if len(values)!=n or not all(isinstance(v,Real) and isfinite(v) for v in values):
            raise ValueError(f"data[{i}] 需要与维度相同数量的有限数")
        yield i,data,values


@mode("parallel","axes")
class Parallel(Layer):
    grid = False
    view_state = (("order","axisOrder"),("filters","axisFilters"))

    @staticmethod
    def validate(opt,option):
        axes = option.get("parallelAxis")
        if not isinstance(axes,list) or len(axes)<2:
            raise ValueError("parallelAxis 需要至少两个维度")
        n = len(axes)
        for i,axis in enumerate(axes):
            if not isinstance(axis,dict):
                raise TypeError(f"parallelAxis[{i}] 需要轴定义")
            a,b = axis.get("min"),axis.get("max")
            if (not all(isinstance(v,Real) and isfinite(v) for v in (a,b)) or a>=b):
                raise ValueError(f"parallelAxis[{i}] 需要固定的递增量程")
        _state(n,opt.get("axisOrder",list(range(n))),opt.get("axisFilters",{}))
        for _ in _rows(opt,n):
            pass
        if not 0<=opt.get("inactiveOpacity",.075)<=1:
            raise ValueError("inactiveOpacity 超出范围")
        if opt.get("highlightAxis") is not None and opt["highlightAxis"] not in range(n):
            raise ValueError("highlightAxis 无效")

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        n = len(chart._option["parallelAxis"])
        self.order,self.filters = _state(n,opt.get("axisOrder",list(range(n))),opt.get("axisFilters",{}))
        self._drag = self._focus_axis = None
        self._axes = []
        self._passing = []
        self._paths = []

    def state(self):
        return dict(order=self.order,filters=dict(self.filters),sourceIndices=list(self._passing))

    def _matches(self,values):
        return all(low<=values[axis]<=high for axis,(low,high) in self.filters.items())

    def configure(self,order,filters,*,notify=True):
        candidate = _state(len(self.order),self.order if order is None else order,
                           self.filters if filters is None else filters)
        if candidate == (self.order,self.filters):
            return False
        self.order,self.filters = candidate
        self.chart.invalidate_layout()
        self.chart.update()
        if notify:
            self._notify()
        return True

    def _notify(self):
        self.chart._layout_all()
        self.chart.selection_changed.emit(dict(kind="parallel",series=self.name,
                                                seriesIndex=self._series_index,**self.state()))

    @staticmethod
    def _y(area,axis,value):
        f = (value-axis["min"])/(axis["max"]-axis["min"])
        return area.bottom()-min(1.,max(0.,f))*area.height()

    def build(self,g):
        axes = self.chart._option["parallelAxis"]
        n = len(axes)
        fm = QFontMetricsF(chart_font(T("font.xs")))
        h = fm.height()+4.
        pad = min(54.,g.plot.width()*.15)
        self._area = p = g.plot.adjusted(pad,h*2.5,-pad,-h*1.6)
        self._axes,self._passing,self._paths = [],[],[]
        if p.isEmpty():
            return
        pitch = p.width()/(n-1)
        label_width = min(pitch-4,pad*2)
        for j,i in enumerate(self.order):
            axis = axes[i]
            x = p.left()+pitch*j
            head = QRectF(x-label_width/2,p.top()-h*2.5,label_width,h)
            self._axes.append(dict(index=i,x=x,head=head,**{k:axis[k] for k in ("min","max")}))
        style = dict(width=1.8,opacity=.55)
        style.update(self.opt.get("lineStyle") or {})
        base = self.color()
        muted = dict(style,opacity=self.opt.get("inactiveOpacity",.075))
        passing,others = [],[]
        for i,meta,values in _rows(self.opt,n):
            visible = self._matches(values)
            if visible:
                self._passing.append(i)
            points = [QPointF(a["x"],self._y(p,a,values[a["index"]])) for a in self._axes]
            hit = dict(series=self.name,name=meta.get("name",str(i+1)),dataIndex=i,
                       value=list(values),passed=visible,pos=points[0],color=ink(style.get("color"),base))
            if "id" in meta:
                hit["id"] = meta["id"]
            (passing if visible else others).append((points,hit))
        self._paths = others+passing
        for points,hit in self._paths:
            g.polyline(points,style if hit["passed"] else muted,base)
            self._hits.append((path_of(points),hit))
        for a in self._axes:
            i,x,head = a["index"],a["x"],a["head"]
            selected = i==self._focus_axis or i in self.filters or i==self.opt.get("highlightAxis")
            color = ink(T("color.primary") if selected else T("color.border.strong"))
            title = color if selected else ink(T("color.text.primary"))
            if selected:
                g.box(head,ink(color,opacity=.14),radius=4.)
            g.line([QPointF(x,p.top()),QPointF(x,p.bottom())],color,2. if selected else 1.)
            if i in self.filters:
                low,high = self.filters[i]
                top,bot = self._y(p,a,high),self._y(p,a,low)
                span = QRectF(x-7,top,14,max(1.,bot-top))
                g.box(span,ink(color,opacity=.26),color,1.,2.)
                for y in (top,bot):
                    g.box(QRectF(x-8,y-2,16,4),color,radius=2.)
            if label_width>6:
                def short(text):
                    return fm.elidedText(str(text),Qt.ElideRight,int(label_width-4))
                g.label(head,short(axes[i].get("name",str(i+1))),title)
                for y,key in ((p.top()-h-2,"max"),(p.bottom()+2,"min")):
                    g.label(QRectF(head.left(),y,label_width,h),short(format_value(a[key])),
                            T("color.text.secondary"))

    def hit_test(self,pos):
        best,found = 6.,None
        for points,info in self._paths:
            for a,b in zip(points,points[1:]):
                if not a.x()-6<=pos.x()<=b.x()+6:
                    continue
                d = dist_point_segment(pos,a,b)
                if d<=best:
                    best,found = d,info
        if found:
            return dict(found,pos=QPointF(pos))

    def _at(self,pos):
        if pos is not None:
            for axis in self._axes:
                if axis["head"].contains(pos):
                    return axis,True
                if abs(axis["x"]-pos.x())<=8 and self._area.top()-4<=pos.y()<=self._area.bottom()+4:
                    return axis,False
        return None,False

    def hover_item(self,pos):
        axis,_ = self._at(pos)
        i = axis["index"] if axis else None
        if i!=self._focus_axis:
            self._focus_axis = i
            return True
        return False

    def begin_drag(self,pos):
        axis,header = self._at(pos)
        if not axis or not self.opt.get("reorder" if header else "filterable",True):
            return False
        self._drag = axis,header,QPointF(pos),self.order,dict(self.filters)
        return True

    def drag_item(self,pos):
        if not self._drag or not self._axes:
            return
        axis,header,origin,order,filters = self._drag
        k = axis["index"]
        if header:
            target = min(range(len(self._axes)),key=lambda j:abs(self._axes[j]["x"]-pos.x()))
            result = list(order)
            result.remove(k)
            result.insert(target,k)
            self.configure(result,None,notify=False)
            return
        def value(y):
            f = min(1.,max(0.,(self._area.bottom()-y)/self._area.height()))
            return axis["min"]+f*(axis["max"]-axis["min"])
        result = dict(filters)
        if abs(origin.y()-pos.y())<3.:
            result.pop(k,None)
        else:
            result[k] = sorted((value(origin.y()),value(pos.y())))
        self.configure(None,result,notify=False)

    def end_drag(self,pos):
        if self._drag:
            self.drag_item(pos)
            _,_,_,order,filters = self._drag
            self._drag = None
            if (order,filters)!=(self.order,self.filters):
                self._notify()

    def cancel_drag(self):
        if self._drag:
            _,_,_,order,filters = self._drag
            self._drag = None
            self.configure(order,filters,notify=False)
