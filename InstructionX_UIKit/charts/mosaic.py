# -*- coding: utf-8 -*-
"""矩形树图。目录标题与子项共享外框，面包屑使用可命中的完整路径。"""

from math import fsum

from PySide6.QtCore import QRectF

from ..theme import T
from .axes import format_value
from .branches import Branches
from .extensions import mode
from .primitives import ink
from .series_hierarchy import _squarify
from .shares import _font, _text, _contrast


def navigation(layer,g,p):
    path = layer.current_path
    opts = layer.opt.get("breadcrumb",{})
    if not path or not opts.get("show",True):
        return
    h = _font().height()+8
    if p.height()<=2*h:
        return
    visible = max(1,int(p.width()/(h*2)))
    trail = [((),str(opts.get("rootLabel","‹")))]
    for i,key in enumerate(path):
        target = path[:i+1]
        trail.append((target,layer.nodes[target]["name"]))
    # 空间有限优先保留返回上一级，所有面包屑点击后仍回到对应祖先。
    if visible==1:
        trail = [(path[:-1],"‹")]
    elif len(trail)>visible:
        trail = [trail[0]]+trail[-visible:-1]
    x = p.left()
    for j,(target,caption) in enumerate(trail):
        w = min((p.right()-x+4)/(len(trail)-j)-4,max(h,_font().horizontalAdvance(caption)+24))
        area = QRectF(x,p.top(),w,h)
        g.box(area,ink(T("color.primary"),opacity=.16 if target==path else .08),radius=4)
        _text(g,area,caption,T("font.sm"))
        layer.hit(area,-1,None,area.center(),kind="breadcrumb",path=target,rawValue=None,name=caption)
        x+=w+4
    p.adjust(0,h+6,0,0)


@mode("treemap","branches")
class Mosaic(Branches):
    def draw(self,g,items,branch):
        p = g.plot.adjusted(2,2,-2,-2)
        navigation(self,g,p)
        gap = self.opt.get("gap",3.)*.5
        limit = self.opt.get("minLabelArea",760.)
        h = _font().height()+6
        show = self.opt.get("label",{}).get("show",True)
        total = branch["value"] if branch else fsum(n["value"] for n in items)
        if total<=0:
            return
        def render(nodes,area,level,amount):
            if area.isEmpty() or not amount:
                return
            capacities = [(i,n["value"]) for i,n in enumerate(nodes)]
            delta = amount-fsum(v for _,v in capacities)
            if delta>amount*1e-12:
                capacities.append((-1,delta))
            boxes = _squarify(capacities,area)
            for i,node in enumerate(nodes):
                if i not in boxes:
                    continue
                box = boxes[i]
                inset = min(gap,box.width()*.2,box.height()*.2)
                rect = box.adjusted(inset,inset,-inset,-inset)
                if rect.isEmpty():
                    continue
                selected = node["path"]==self.active
                color = self._fill(node,level)
                nested = node["children"] and rect.width()>h*2 and rect.height()>h*2
                g.box(rect,color,ink(T("color.text.primary")) if selected else None,
                      2. if selected else 0.)
                labels = show and rect.width()*rect.height()>=limit and rect.height()>=h
                text_color = _contrast(color)
                head = QRectF(rect.x(),rect.y(),rect.width(),h)
                title = node["name"]
                value = format_value(node["value"])
                if labels:
                    if nested:
                        _text(g,head,title+"    "+value,T("font.sm"),text_color)
                    elif rect.height()>h*2:
                        head.moveCenter(rect.center())
                        _text(g,head.translated(0,-h*.5),title,T("font.md"),text_color)
                        _text(g,head.translated(0,h*.5),value,T("font.sm"),text_color)
                    else:
                        _text(g,rect,title,T("font.sm"),text_color)
                self._register(node,rect,head.center() if nested else rect.center(),level=level,color=color,
                               percent=100.*node["value"]/total,share=node["value"]/amount)
                if nested:
                    render(node["children"],rect.adjusted(inset,h,-inset,-inset),level+1,node["value"])
        render(items,p,0,total)
