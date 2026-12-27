# -*- coding: utf-8 -*-
"""身体部位图的双面投影、患者侧别、标记与选择列表。"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ._render.controls import box
from ._render.view import clipped, ink, label, pen
from ._wave_scene import line


_FG = "medical.ink"
_DIM = "medical.muted"
_MARK = "medical.teal"
_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter


class BodyScene:
    def _geometry(self):
        w,h = self.width(), self.height()
        narrow = w<660
        top = 86 if narrow else 54
        panel = w if narrow and self._drawer else 0 if narrow else min(308,round(w*.28))
        return top,w-panel,QRectF(w-panel,top,panel,h-top)

    def _panes(self):
        top, width, _ = self._geometry()
        if width<80 or self.height()<240 or not self._ref:
            return {}
        views = ("front","back") if self._view=="both" else (self._view,)
        span = width/len(views)
        return {key:QRectF(i*span+6,top+12,span-12,self.height()-top-48) for i,key in enumerate(views)}

    def _project(self,r,q):
        return QPointF(r.left()+r.width()*(1.-q[0] if self._mirror else q[0]),r.top()+r.height()*q[1])

    def _paint(self,p):
        self._buttons.clear()
        area = QRectF(self.rect())
        p.fillRect(area,ink("bg.base"))
        if not self._regions or self.width()<316 or self.height()<298:
            label(p,area,self._text("bmSmall" if self._regions else "bmEmpty"),_DIM)
            return
        self._toolbar(p)
        top,width,panel = self._geometry()
        p.setPen(pen("border"))
        line(p,0,top,self.width(),top)
        if panel.width()>0:
            line(p,width,top,width,self.height())
            self._side(p,panel)
        for view,pane in self._panes().items():
            with clipped(p,pane):
                self._draw_body(p,view,pane)
            label(p,QRectF(pane.x(),pane.bottom()+4,pane.width(),26),
                  self._name(view),_DIM,"md",weight="semibold")

    def _name(self,view):
        return self._text("bmFront" if view=="front" else "bmBack")

    def _badge(self,p,pos,number=None):
        x,y = pos.x(),pos.y()
        r = 10 if number is not None else 6
        if number and number>99:
            r = 13
        cell = QRectF(x-r,y-r,2*r,2*r)
        p.setPen(pen("bg.base",1.8))
        p.setBrush(ink("primary" if number else _MARK))
        p.drawEllipse(cell)
        p.setBrush(Qt.NoBrush)
        if number:
            label(p,cell,str(number),"bg.base","xs",weight="semibold")
        else:
            p.setPen(pen("bg.base",.9))
            p.drawEllipse(cell.adjusted(2.,2.,-2.,-2.))

    def _draw_body(self,p,view,pane):
        r = self._projection(view)
        if self._zoom==1. and self._pan==(0.,0.):
            p.setPen(Qt.NoPen)
            p.setBrush(ink("primary",.09))
            p.drawEllipse(QRectF(r.center().x()-r.width()*.31,r.bottom()-8,r.width()*.62,8))
            p.setBrush(Qt.NoBrush)
        index = {k:i+1 for i,k in enumerate(self._selected)}
        labels = []
        for k,reg in self._regions.items():
            if reg.view!=view:
                continue
            polygon = QPolygonF([self._project(r,pt) for pt in reg.contour])
            if not pane.intersects(polygon.boundingRect()):
                continue
            selected = k in index
            hovered = k==self._hover_region
            p.setBrush(ink("primary",.57 if selected else .25 if hovered else .105))
            p.setPen(pen("primary",1.5 if selected or hovered else .85, opacity=.9 if selected else .62))
            p.drawPolygon(polygon)
            if selected:
                pt = self._project(r,reg.anchor) if reg.anchor else polygon.boundingRect().center()
                labels.append((pt,index[k]))
        p.setBrush(Qt.NoBrush)
        p.setPen(pen("primary",.74,opacity=.38))
        for side,points in self._art:
            if side == view:
                p.drawPolyline(QPolygonF([self._project(r,pt) for pt in points]))
        if self._show_marks:
            for mark in self._marks.values():
                if self._regions[mark.region].view == view:
                    pt = self._project(r,mark.position)
                    if pane.contains(pt):
                        self._badge(p,pt)
        for pos,number in labels:
            self._badge(p,pos,number)
        left,right = self._text("bmLeft"),self._text("bmRight")
        if (view=="front") != self._mirror:
            left,right = right,left
        y = pane.top()+pane.height()*.14
        for x,value in ((pane.left()+2,left),(pane.right()-54,right)):
            tag = QRectF(x,y,52,22)
            box(p, tag, "bg.base",alpha=.87)
            label(p,tag,value,_DIM,"sm",weight="medium")

    def _toolbar(self,p):
        w = self.width()
        x,y = 12,12
        if w>800:
            label(p,QRectF(x+2,8,112,36),self._text("bmTitle"),_FG,"lg",align=_LEFT,weight="semibold")
            x += 120
        narrow = w<660
        for k,name,active in (("single","bmSingle",not self._multiple),("multi","bmMulti",self._multiple)):
            bw = 56 if narrow else 68
            self._button(p,QRectF(x,y,bw,28),k,self._text(name),active,compact=True)
            x += bw
        if narrow:
            self._button(p,QRectF(w-76,y,64,28),"drawer",self._text("bmMap" if self._drawer else "bmList"),
                         self._drawer)
            x,y = 12,48
        else:
            x += 10
        bw = 54 if narrow else 62
        for k,name in (("front","bmFront"),("both","bmBoth"),("back","bmBack")):
            self._button(p,QRectF(x,y,bw,28),k,self._text(name),self._view==k,compact=True)
            x += bw
        if narrow:
            x,y = w-130,48
        else:
            x = w-273
        for key,value,bw in (("out","−",28),("percent",f"{round(100*self._zoom)}%",54),("in","+",28),
                             ("reset",self._text("reset"),52),("mirror",self._text("bmMirror"),56)):
            if narrow and key=="percent":
                continue
            if narrow and key=="reset":
                self._button(p,QRectF(132,12,56,28),key,value)
                continue
            if key=="percent":
                label(p,QRectF(x,y,bw,28),value,"primary","sm")
            else:
                self._button(p,QRectF(x,y,bw,28),key,value,key=="mirror" and self._mirror)
            x += bw+4

    def _side(self,p,panel):
        x = panel.left()+14
        width = panel.width()-28
        y = panel.top()+8
        h = panel.height()
        choosing = bool(self._options)
        items = self._options if choosing else self._selected
        title = self._text("bmChoose" if choosing else "bmSelected")
        label(p,QRectF(x,y,width-54,28),f"{title}  {len(items)}",_FG,"md",align=_LEFT,weight="semibold")
        if choosing or not self._readonly:
            self._button(p,QRectF(x+width-50,y,50,26),"cancel" if choosing else "clear",
                         self._text("bmCancel" if choosing else "bmClear"),compact=True)
        y += 34
        row = 46 if h>370 else 34
        count = max(1,int((h-(62 if choosing else 174))/row))
        count = min(count,9 if choosing else max(2,int(h*.36/row)))
        start = min(self._offset,max(0,len(items)-count))
        if not items:
            label(p,QRectF(x,y,width,32),self._text("bmNone"),_DIM,"sm")
        for j,key in enumerate(items[start:start+count]):
            zone = self._regions[key]
            area = QRectF(x,y+j*row,width,row-5)
            box(p,area,"primary.subtle","border")
            self._badge(p,QPointF(x+17,area.center().y()),start+j+1)
            label(p,QRectF(x+34,area.y(),width-66,area.height() if row<=34 else 24),
                  zone.label,_FG,"sm",align=_LEFT,weight="semibold")
            if row>34:
                label(p,QRectF(x+34,area.y()+20,width-66,18),self._name(zone.view),_DIM,"xs",align=_LEFT)
            if not self._readonly:
                k = ("pick" if choosing else "remove",key)
                self._buttons[k] = area,zone.label
                if self._hover==k or self._focus==k:
                    box(p,area,None,"primary")
                label(p,QRectF(area.right()-28,area.y(),24,area.height()),"+" if choosing else "×","primary")
        y += row*max(1,min(count,len(items)))
        if len(items)>count:
            self._page(p,x,y,width,start,count,len(items),"site")
            y += 24
        if choosing:
            return
        y += 6
        p.setPen(pen("border"))
        line(p,x,y,x+width,y)
        y += 4
        label(p,QRectF(x,y,width,24),self._text("bmMarkers")+f"  {len(self._marks)}",_FG,"md",
              weight="semibold",align=_LEFT)
        y += 24
        count = max(0,int((panel.bottom()-y-84)/26))
        if count==0 and h>224 and len(self._marks)==1:
            count = 1
        if not self._marks and count:
            label(p,QRectF(x,y,width,26),self._text("bmNoMarks"),_DIM,"sm")
        start = min(self._mark_offset,max(0,len(self._marks)-count))
        for i,mark in enumerate(list(self._marks.values())[start:start+count]):
            zone = self._regions[mark.region]
            area = QRectF(x,y+i*26,width,26)
            key = ("marker",mark.key)
            self._buttons[key] = area,mark.label or zone.label
            if self._hover==key or self._focus==key:
                box(p,area,"bg.muted")
            self._badge(p,QPointF(x+10,area.center().y()))
            label(p,area.adjusted(24,0,-48,0),mark.label or zone.label,_FG,"sm",align=_LEFT)
            label(p,area.adjusted(width-44,0,0,0),self._name(zone.view),_DIM,"xs",align=_RIGHT)
        if count and len(self._marks)>count:
            self._page(p,x,y+count*26,width,start,count,len(self._marks),"markerPage")
        self._button(p,QRectF(x,panel.bottom()-56,width,26),"show",self._text("bmToggle"),
                     self._show_marks,compact=True)
        label(p,QRectF(x,panel.bottom()-28,width,24),self._text("bmSide"),_DIM,"xs",align=_LEFT)

    def _page(self,p,x,y,width,start,count,total,kind):
        for dx,sign in ((0,-1),(width-30,1)):
            to = min(max(0,start+sign*count),total-count)
            if to!=start:
                self._button(p,QRectF(x+dx,y,30,22),(kind,to),"‹" if sign<0 else "›",compact=True)
        label(p,QRectF(x+30,y,width-60,22),f"{start+1}–{start+count} / {total}",_DIM,"xs")
