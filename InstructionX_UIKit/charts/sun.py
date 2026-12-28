# -*- coding: utf-8 -*-
"""旭日图共享扇区边界，按路径下钻。小扇区保留拾取和键盘读数。"""

from math import fsum, radians, isfinite

from PySide6.QtCore import QRectF

from .._draw import annular_sector
from ..theme import T
from .axes import format_value
from .branches import Branches
from .extensions import mode
from .primitives import ink, ellipse
from .series_capacity import _depth
from .series_hierarchy import _parse_pct
from .shares import _font, _length, _orb, _radial, _text, _contrast


@mode("sunburst","branches")
class Sunburst(Branches):
    @staticmethod
    def validate(opt,option):
        Branches.validate(opt,option)
        _length(opt.get("innerRadius","30%"),"innerRadius")
        if not isfinite(opt.get("startAngle",0.)):
            raise ValueError("startAngle 需要有限角度")

    def draw(self,g,items,branch):
        total = branch["value"] if branch else fsum(row["value"] for row in items)
        center = g.plot.center()
        radius = .47*min(g.plot.width(),g.plot.height())
        if radius<8:
            return
        hole = min(radius*.85,max(6.,_parse_pct(self.opt.get("innerRadius","30%"),radius)))
        levels = max(1,_depth(items))
        width = min(self.opt.get("ringWidth",radius),(radius-hole)/levels)
        gap = min(width*.3,self.opt.get("gap",2.))
        fm = _font()
        label = self.opt.get("label",{})
        min_angle = self.opt.get("minAngle",9.)
        def allocate(nodes,level,start,parent,angle):
            r0,r1 = hole+level*width,hole+(level+1)*width
            for node in nodes:
                if not node["value"] or parent<=0:
                    continue
                span = angle*(node["value"]/parent)
                mid = start-span*.5
                pos = _radial(center,(r0+r1)*.5,mid)
                color = self._fill(node,level)
                path = annular_sector(_orb(center,r1),_orb(center,r0),start,-span)
                selected = node["path"]==self.active
                g.shape(path,color,ink(T("color.text.primary" if selected else "color.bg.base")),
                        max(2.,gap) if selected else gap)
                self._register(node,path,pos,color=color,percent=100.*(node["value"]/total),
                               share=node["value"]/parent,level=level)
                name = node["name"]
                if (label.get("show",True) and span>=min_angle and width>fm.height()+5
                        and radians(span)*(r0+r1)*.5>fm.horizontalAdvance(name)+8):
                    side = min(width-gap,fm.horizontalAdvance(name)+10)
                    box = QRectF(pos.x()-side*.5,pos.y()-fm.height()*.6,side,fm.height()*1.2)
                    _text(g,box,name,color=_contrast(color))
                allocate(node["children"],level+1,start,node["value"],span)
                start-=span
        if total and width>0:
            allocate(items,0,90.-self.opt.get("startAngle",0.),total,360.)
        size = T("font.title.lg") if hole>=50 else T("font.title.sm")
        height = _font(size).height()+2
        title = ("‹ "+branch["name"] if branch else self.opt.get("centerText",""))
        y = center.y()-height*(1. if title and hole>=height*1.2 else .5)
        _text(g,QRectF(center.x()-.87*hole,y,hole*1.74,height),format_value(total),size)
        if title and hole>=height*1.2:
            _text(g,QRectF(center.x()-.82*hole,y+height,hole*1.64,height),
                  title,T("font.sm"),T("color.text.secondary"))
        if branch:
            self.hit(ellipse(center,hole),-1,total,center,path=self.current_path[:-1],
                     kind="breadcrumb",name=title,rawValue=total)
