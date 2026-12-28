# -*- coding: utf-8 -*-
"""带稳定位置与手动固定的关系图。后台结果只在同一拓扑和拖动版本生效。"""

from math import cos, sin, tau, isfinite

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QPainterPathStroker

from ..theme import T
from .core import _AnimatedSeries
from .extensions import mode
from .network import Network
from .primitives import ink, ellipse, rectangle
from .relation_data import relation
from .shares import _font, _text
from .styles import _number


def _point(values):
    if (not isinstance(values,(list,tuple)) or len(values)!=2 or
            not all(isfinite(x) and 0<=x<=1 for x in values)):
        raise ValueError("position 需要 0 到 1 的两个坐标")
    return tuple(values)


@mode("graph","network")
class Graph(_AnimatedSeries,Network):
    view_state = Network.view_state+(("_positions","layout"),("_pinned","fixedPositions"),
                                     ("_last_layout","layout"),("_applied","layout"))

    @staticmethod
    def validate(opt,option):
        Network.validate(opt,option)
        if opt.get("layout","circular") not in ("force","circular","fixed"):
            raise ValueError("layout 需要 circular、force 或 fixed")
        force = opt.get("force",{})
        if not isinstance(force,dict):
            raise TypeError("force 需要映射")
        for key,bound in (("iterations",4096),("iterationsPerFrame",16),("seed",2**32-1)):
            if key in force and (type(force[key]) is not int or
                                 not (0 if key=="seed" else 1)<=force[key]<=bound):
                raise ValueError(f"force.{key} 超出范围")
        _number(abs(opt.get("curveness",0.)),"curveness",1.)
        nodes,_ = relation(opt)
        for node in nodes:
            if "position" in node or opt.get("layout")=="fixed":
                _point(node.get("position"))
        if not isinstance(opt.get("fixedPositions",{}),dict):
            raise TypeError("fixedPositions 需要映射")
        for value in opt.get("fixedPositions",{}).values():
            _point(value)

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        self._epoch = 0
        self._pinned = {k:_point(v) for k,v in opt.get("fixedPositions",{}).items()}
        self._drag = self._job = self._last_layout = self._applied = None
        self._rejected = 0
        self._iteration = 0
        self._enabled = False
        self._steps = self.opt.get("force",{}).get("iterations",72)
        if self.opt.get("layout")=="force" and not getattr(chart,"_print_view",False):
            self._create_effect_timer(16)

    def _arrange(self):
        self._epoch+=1
        layout = self.opt.get("layout","circular")
        self._iteration = self._steps if self._topology==self._applied else 0
        old = self._positions if self._last_layout==layout else {}
        self._pinned = {key:v for key,v in self._pinned.items() if key in self._keys}
        n = len(self.nodes)
        self._positions = {}
        seed = self.opt.get("force",{}).get("seed",0)
        for i,key in enumerate(self._keys):
            angle = tau*i/n+((seed%541)*tau/541 if layout=="force" else 0.)
            point = self.nodes[i].get("position",(.5+.48*sin(angle),.5-.48*cos(angle)))
            if (layout=="force" and key in old and not self.nodes[i].get("fixed",False)
                    and "position" not in self.nodes[i]):
                point = old[key]
            self._positions[key] = self._pinned.get(key,tuple(point))
        self._last_layout = layout
        if self._drag and self._drag[0] not in self._positions:
            self._drag = None
        self._on_visible_changed()

    def _on_visible_changed(self):
        if self._timer is None:
            return
        self._enabled = (self.visible and self.chart._ui_active and
                         not self.chart._resize_preview.active and self.chart.isVisible())
        if self._enabled and self._keys_ready() and self._iteration<self._steps:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def _keys_ready(self):
        return bool(self._positions) and self._drag is None

    def _release_effect_timer(self):
        self._epoch+=1
        if self._job is not None:
            self._job.cancel()
            self._job = None
        super()._release_effect_timer()

    def _accept(self,result):
        epoch,step,values = result
        if epoch!=self._epoch or self._drag or len(values)!=len(self._keys):
            self._rejected+=1
            return False
        self._positions = dict(zip(self._keys,values))
        self._iteration = step
        if step>=self._steps:
            self._applied = self._topology
        self._dirty()
        return True

    def _tick(self):
        if not self._enabled or not self._keys_ready():
            self._on_visible_changed()
            return
        self._load()
        if self._job:
            if not self._job.done():
                return
            job,self._job = self._job,None
            if not job.cancelled():
                self._accept(job.result())
        if self._iteration>=self._steps or not self._keys_ready():
            self._on_visible_changed()
            return
        from .force import dispatch
        force = self.opt.get("force",{})
        self._job = dispatch(self._epoch,tuple(self._positions[k] for k in self._keys),
                             tuple((e["source"],e["target"]) for e in self.links),
                             tuple(k in self._pinned or self.nodes[i].get("fixed",False)
                                   for i,k in enumerate(self._keys)),
                             force.get("seed",0),self._iteration,force.get("iterationsPerFrame",3),self._steps)

    def _curve(self,j,a,b,width):
        signature = (a.x(),a.y(),b.x(),b.y(),width)
        item = self._geometry_cache.get(j)
        if item and item[0]==signature:
            return item[1:]
        d = b-a
        mid = (a+b)*.5+QPointF(d.y(),-d.x())*self.opt.get("curveness",0.)
        path = QPainterPath(a)
        path.quadTo(mid,b)
        stroker = QPainterPathStroker()
        stroker.setWidth(max(9.,width+5.))
        hit = stroker.createStroke(path)
        pos = path.pointAtPercent(.36)
        self._geometry_cache[j] = signature,path,hit,pos
        return path,hit,pos

    def build(self,g):
        self._load()
        if not self.nodes:
            return
        for key,node in zip(self._keys,self.nodes):
            if "position" in node and key not in self._pinned and (
                    self.opt.get("layout")!="force" or node.get("fixed",False)):
                self._positions[key] = tuple(node["position"])
        fm = _font()
        h = fm.height()+4
        size = self.opt.get("symbolSize",20.)
        pad = size*.5+8
        bound = min(min(g.plot.width(),g.plot.height())*.24,pad+h)
        p = g.plot.adjusted(bound,bound,-bound,-bound)
        self._field = p
        if p.isEmpty():
            return
        positions = [QPointF(p.x()+x*p.width(),p.y()+y*p.height()) for x,y in self._positions.values()]
        focus,through = self._focus()
        edge_color = ink(T("color.text.secondary"))
        for j,edge in enumerate(self.links):
            a,b = positions[edge["source"]],positions[edge["target"]]
            c,w = self._edge_style(j,through,edge_color)
            path,shape,anchor = self._curve(j,a,b,w)
            g.shape(path,stroke=c,width=w)
            self._identify(j,shape,anchor,c)
        labels = []
        for i,pt in enumerate(positions):
            row = self.nodes[i]
            color = self._tone(i,focus)
            key = self._keys[i]
            radius = min(bound,max(0.,row.get("symbolSize",size)*.5))
            selected = self.active==("node",key)
            mark = key in self._pinned or row.get("fixed",False)
            g.dot(pt,radius+4,ink(color,opacity=.27 if selected or mark else .1))
            g.dot(pt,radius,color,ink(T("color.text.primary")) if mark else None,1.3)
            if radius>4:
                g.dot(pt,max(2.,radius*.26),ink(T("color.bg.base")))
            hit = ellipse(pt,max(6.,radius+2.))
            if self.opt.get("label",{}).get("show",True):
                name = row["name"]
                w = min(fm.horizontalAdvance(name)+12,p.width())
                x = max(g.plot.left(),min(pt.x()-w*.5,g.plot.right()-w))
                sign = -1 if pt.y()<p.center().y() else 1
                for direction in (sign,-sign):
                    y = (pt.y()+radius+3) if direction==1 else (pt.y()-radius-h-3)
                    area = QRectF(x,y,w,h)
                    if g.plot.contains(area) and not any(box.intersects(area) for box in labels):
                        labels.append(area)
                        g.box(area,ink(T("color.bg.base"),opacity=.87),radius=4)
                        muted = focus is not None and i not in focus
                        _text(g,area,name,T("font.sm"),ink(T("color.text.primary"),opacity=.52 if muted else 1.))
                        hit = hit.united(rectangle(area))
                        break
            self._node_hit(i,hit,pt,color=color,pinned=bool(mark),position=self._positions[key])

    def begin_drag(self,pos):
        if not self.opt.get("draggable",True):
            return False
        info = self.hit_test(pos)
        if not info or info["kind"]!="node":
            return False
        key = info["nodeId"]
        if self.nodes[self.indices["node",key]].get("fixed",False):
            return False
        self._epoch+=1
        self._drag = key,QPointF(pos),self._positions[key],self._pinned.get(key),False
        self._on_visible_changed()
        return True

    def drag_item(self,pos):
        if not self._drag:
            return
        key,start,origin,pin,moved = self._drag
        d = pos-start
        if not moved and d.manhattanLength()<4:
            return
        self._drag = key,start,origin,pin,True
        p = self._field
        def clip(v):
            return max(0.,min(1.,v))
        self._pinned[key] = self._positions[key] = (clip(origin[0]+d.x()/max(1.,p.width())),
                                                    clip(origin[1]+d.y()/max(1.,p.height())))
        self._dirty()

    def end_drag(self,pos):
        if not self._drag:
            return
        self.drag_item(pos)
        key,_,_,_,moved = self._drag
        self._drag = None
        self._on_visible_changed()
        if moved:
            self.chart.selection_changed.emit(dict(kind="fixed",series=self.name,nodeId=key,
                                                   position=self._pinned[key],seriesIndex=self._series_index))
        else:
            info = self.chart.item_at(pos)
            if info and info.get("nodeId")==key:
                self.activate_item(info)
                self.chart.item_clicked.emit(info)

    def cancel_drag(self):
        if not self._drag:
            return
        key,_,previous,pin,_ = self._drag
        self._positions[key] = previous
        if pin is not None:
            self._pinned[key] = pin
        else:
            self._pinned.pop(key,None)
        self._drag = None
        self._on_visible_changed()
        self._dirty()
