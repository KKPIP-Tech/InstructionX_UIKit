# -*- coding: utf-8 -*-
"""有向带图。流带按同一比例分配入量和出量，保留差额，不用端点最大值填补流量。"""

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

from ..theme import T
from .axes import format_value
from .extensions import mode
from .network import Network, _order
from .primitives import ink, rectangle
from .shares import _font, _text
from .styles import _number


@mode("sankey","network")
class Flow(Network):
    @staticmethod
    def validate(opt,option):
        Network.validate(opt,option)
        _number(opt.get("curveness",.47),"curveness",1.)

    def _arrange(self):
        order = _order(self.nodes,self.links)
        self.columns = [[] for _ in range(max(order,default=0)+1)]
        for i,rank in enumerate(order):
            self.columns[rank].append(i)
        # 在拓扑变更时才重排源和目标插槽。数值变动不改变节点的相对顺序。
        sequence = {i:j for group in self.columns for j,i in enumerate(group)}
        for adjacent,key in ((self.up,"source"),(self.down,"target")):
            for edges in adjacent:
                edges.sort(key=lambda j:sequence[self.links[j][key]])

    def _band(self,j,a,b,height):
        geom = (a.x(),a.y(),b.x(),b.y(),height,self.opt.get("curveness",.47))
        cached = self._geometry_cache.get(j)
        if cached and cached[0]==geom:
            return cached[1:]
        path = QPainterPath(a)
        d = QPointF((b.x()-a.x())*geom[-1],0)
        h = QPointF(0,height)
        path.cubicTo(a+d,b-d,b)
        # 交叉带的几何中心可能被另一条带遮挡。键盘落点设在源侧的带宽中心。
        mid = path.pointAtPercent(.012)+h*.5
        path.lineTo(b+h)
        path.cubicTo(b-d+h,a+d+h,a+h)
        path.closeSubpath()
        self._geometry_cache[j] = geom,path,mid
        return path,mid

    def build(self,g):
        self._load()
        if not self.nodes:
            return
        fm = _font()
        label = self.opt.get("label",{})
        show = label.get("show",True)
        h = fm.height()+4
        p = g.plot.adjusted(6,6,-6,-6)
        levels = len(self.columns)
        pad = min(p.width()*.2,8+max(fm.horizontalAdvance(n["name"]+"  999.99") for n in self.nodes)) if show else 0.
        p.adjust(pad,0,-pad,0)
        if p.isEmpty():
            return
        capacity = [max(a,b) for a,b in zip(self.income,self.outcome)]
        width = max(.5,min(p.width()/(levels*2),self.opt.get("nodeWidth",16.)))
        gap = min(self.opt.get("nodeGap",18.),p.height()/(max(map(len,self.columns))*2))
        dx = (p.width()-width)/max(1,levels-1)
        scale = float("inf")
        for group in self.columns:
            amount = sum(capacity[i] for i in group)
            if amount>0:
                scale = min(scale,(p.height()-(len(group)-1)*gap-sum(capacity[i]==0 for i in group))/amount)
        if scale==float("inf"):
            scale = 0.
        scale = max(0.,scale)
        heights = [c*scale if c>0 else 1. for c in capacity]
        rects,sinks,sources = {},{},{}
        for rank,group in enumerate(self.columns):
            x = p.left()+rank*dx if levels>1 else p.center().x()-width*.5
            y = p.center().y()-(sum(heights[i] for i in group)+gap*(len(group)-1))*.5
            for i in group:
                rects[i] = QRectF(x,y,width,heights[i])
                for side,adjacent,offset in ((sinks,self.up[i],0.),(sources,self.down[i],width)):
                    start = y
                    for j in adjacent:
                        side[j] = QPointF(x+offset,start)
                        start+=self.links[j]["value"]*scale
                y+=heights[i]+gap
        focus,through = self._focus()
        for j,edge in enumerate(self.links):
            if not edge["value"]:
                continue
            path,mid = self._band(j,sources[j],sinks[j],edge["value"]*scale)
            color,_ = self._edge_style(j,through,self._tone(edge["source"],None))
            g.shape(path,color)
            self._identify(j,path,mid,color)
        labels = []
        for i,rect in rects.items():
            c = self._tone(i,focus)
            selected = self.active==("node",self._keys[i])
            g.box(rect,c,ink(T("color.text.primary")) if selected else None,1.5)
            self._node_hit(i,rect,rect.center(),color=c)
            if show:
                value = format_value(capacity[i]) if label.get("showValue",True) else ""
                text = self.nodes[i]["name"]+"  "+value
                if i in self.columns[0]:
                    area = QRectF(rect.left()-pad,rect.center().y()-h*.5,pad-4,h)
                elif i in self.columns[-1]:
                    area = QRectF(rect.right()+4,rect.center().y()-h*.5,pad-4,h)
                else:
                    label_w = min(dx-width-4,pad)
                    area = QRectF(rect.center().x()-label_w*.5,rect.center().y()-h*.5,label_w,h)
                if area.width()<h or any(area.intersects(old) for old in labels):
                    continue
                labels.append(area)
                g.box(area,ink(T("color.bg.base"),opacity=.9),radius=3)
                _text(g,area,text,T("font.sm"),ink(T("color.text.primary"),
                      opacity=.58 if focus is not None and i not in focus else 1.))
                self._hits[-1] = rectangle(rect).united(rectangle(area)),self._hits[-1][1]
