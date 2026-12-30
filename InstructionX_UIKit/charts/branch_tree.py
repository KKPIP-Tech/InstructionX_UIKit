# -*- coding: utf-8 -*-
"""按节点路径折叠的树图。节点值和形状可更新，拓扑不变时沿用分支中心与间距。"""

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

from ..theme import T
from .branches import Branches, _path
from .extensions import mode
from .mosaic import navigation
from .primitives import ink, ellipse, rectangle
from .shares import _font, _text


@mode("tree","branches")
class Tree(Branches):
    view_state = Branches.view_state+(("closed","collapsedPaths"),)

    @staticmethod
    def validate(opt,option):
        Branches.validate(opt,option)
        if opt.get("orient","LR") not in ("LR","RL","TB","BT"):
            raise ValueError("orient 需要 LR、RL、TB 或 BT")
        if opt.get("edge","curve") not in ("curve","orthogonal"):
            raise ValueError("edge 需要 curve 或 orthogonal")
        for path in opt.get("collapsedPaths",[]):
            _path(path)

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        self.closed = set(_path(p) for p in opt.get("collapsedPaths",[]))
        self._layout_cache = {}

    def activate_item(self,info):
        if info["kind"]=="breadcrumb":
            self.drill(info["path"])
            return
        if info["hasChildren"] and self.opt.get("collapsible",True):
            self.closed.symmetric_difference_update((tuple(info["path"]),))
        self.active = tuple(info["path"])
        self._changed()

    def drill(self,path):
        self._resolve()
        if path and tuple(path) in self.nodes:
            self.closed.discard(tuple(path))
        return super().drill(path)

    def _branch_color(self,node,level):
        path = node["path"]
        if len(self.roots)==1 and len(path)>1 and node["color"] is None:
            palette = self.chart.palette()
            part = self.nodes[path[:2]]
            c = part.get("color") or palette[(part["index"]+1)%len(palette)]
            return self._fill(dict(node,color=c),max(0,level-1))
        return self._fill(node,level)

    def _place(self,items):
        # 每个子树只记录相对坐标。兄弟增删时只需要更新受影响的祖先和可见范围。
        cache = {}
        def visit(node):
            path = node["path"]
            children = [] if path in self.closed else [visit(n) for n in node["children"]]
            shape = tuple((c["path"],c["count"],c["at"],c["depth"]) for c in children)
            old = self._layout_cache.get(path)
            if old and old["shape"]==shape:
                cache[path] = old
                return old
            count = sum(c["count"] for c in children) or 1
            first = children[0]["at"] if children else .5
            last = count-children[-1]["count"]+children[-1]["at"] if children else .5
            depth = 1+max((c["depth"] for c in children),default=0)
            cache[path] = dict(path=path,shape=shape,count=count,depth=depth,at=(first+last)*.5)
            return cache[path]
        roots = [visit(node) for node in items]
        self._layout_cache = cache
        return sum(v["count"] for v in roots),max((v["depth"] for v in roots),default=0)

    def draw(self,g,items,branch):
        self.closed.intersection_update(self.nodes)
        if branch:
            items = [branch]
        p = g.plot.adjusted(5,5,-5,-5)
        navigation(self,g,p)
        count,depth = self._place(items)
        if count<1 or p.isEmpty():
            return
        orient = self.opt.get("orient","LR")
        horizontal = orient in ("LR","RL")
        reverse = orient in ("RL","BT")
        data = QRectF(p) if horizontal else QRectF(p.y(),p.x(),p.height(),p.width())
        fm = _font()
        h = fm.height()+4
        size = self.opt.get("symbolSize",18.)
        step = data.height()/count
        leading = min(data.width()*.19,max(h*2.8,size+4))
        trailing = min(data.width()*.25,max(h*4.5,size+6))
        if not horizontal:
            leading = trailing = min(size*.5+h+8,data.width()*.18)
        dx = max(0.,data.width()-leading-trailing)/max(1,depth-1)
        def point(d,t):
            x = data.center().x() if depth==1 else data.left()+leading+d*dx
            if reverse:
                x = data.left()+data.right()-x
            y = data.top()+t*step
            return QPointF(x,y) if horizontal else QPointF(y,x)
        points = []
        style = self.opt.get("lineStyle",{})
        def place(nodes,level,offset,parent):
            for row in nodes:
                path = row["path"]
                chunk = self._layout_cache[path]
                at = point(level,offset+chunk["at"])
                color = self._branch_color(row,level)
                points.append((row,at,color,level))
                if parent is not None:
                    edge = QPainterPath(parent)
                    middle = (parent+at)*.5
                    if horizontal:
                        a,b = QPointF(middle.x(),parent.y()),QPointF(middle.x(),at.y())
                    else:
                        a,b = QPointF(parent.x(),middle.y()),QPointF(at.x(),middle.y())
                    if self.opt.get("edge","curve")=="curve":
                        edge.cubicTo(a,b,at)
                    else:
                        edge.lineTo(a)
                        edge.lineTo(b)
                        edge.lineTo(at)
                    focus = self._hover or self.active
                    match = bool(focus and focus[:len(path)]==path)
                    g.shape(edge,stroke=ink(style.get("color"),color,1. if match else style.get("opacity",.67)),
                            width=style.get("width",1.5)+(1. if match else 0.))
                if path not in self.closed:
                    place(row["children"],level+1,offset,at)
                offset+=chunk["count"]
        place(items,0,0,None)
        labels = []
        for row,at,c,level in points:
            path = row["path"]
            opened = bool(row["children"]) and path not in self.closed
            selected = self.active==path
            diameter = size if row["size"] is None else row["size"]
            r = max(.6,min(diameter*.5,step*.4,dx*.35 if dx else step*.4))
            if selected:
                g.dot(at,r+4,ink(c,opacity=.21))
            g.dot(at,r,c if row["children"] else ink(T("color.bg.base")),c,2.)
            if row["children"] and self.opt.get("collapsible",True) and r>=5:
                arm = r*.5
                glyph = ink(T("color.bg.base"))
                g.line([at-QPointF(arm,0),at+QPointF(arm,0)],glyph,1.7)
                if not opened:
                    g.line([at-QPointF(0,arm),at+QPointF(0,arm)],glyph,1.7)
            measure = max(r+3,7.)
            hit = ellipse(at,measure)
            if self.opt.get("label",{}).get("show",True):
                name = row["name"]
                if horizontal:
                    room = min(fm.horizontalAdvance(name)+10,max(dx*.8,h*2) if opened else trailing)
                    left = (not reverse) if opened else reverse
                    x = at.x()-r-3-room if left else at.x()+r+3
                    area = QRectF(max(x,p.left()),at.y()-h*.5,room,h)
                else:
                    room = min(fm.horizontalAdvance(name)+8,step)
                    above = (not reverse) if opened else reverse
                    y = at.y()-r-3-h if above else at.y()+r+3
                    area = QRectF(at.x()-room*.5,y,room,h)
                area = area.intersected(p)
                if area.height()>=fm.height() and not any(area.intersects(box) for box in labels):
                    labels.append(area)
                    g.box(area,ink(T("color.bg.base"),opacity=.94),radius=3)
                    _text(g,area,name,T("font.sm"))
                    hit = hit.united(rectangle(area))
            self._register(row,hit,at,level=level,collapsed=path in self.closed,color=c)
