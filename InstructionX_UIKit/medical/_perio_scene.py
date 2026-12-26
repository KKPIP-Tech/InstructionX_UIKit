# -*- coding: utf-8 -*-
"""牙周记录图的双面网格和双期断线。"""

from math import ceil

from PySide6.QtCore import QPointF, QRectF, Qt

from ._render.controls import box
from ._render.view import clipped, ink, label, pen
from ._teeth import quadrant
from ._tooth_draw import tooth_face
from ._wave_scene import line


_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter
_FG = "medical.ink"
_DIM = "medical.muted"
_COLORS = ("medical.teal", "warning.hover")


class PeriodontalScene:
    def _position_editor(self):
        if not self._ref or self.width() < 316 or self.height() < 328:
            self._editor.hide()
            return
        x = min(228, max(84, round(self.width()*.21)))
        width = min(92, max(46, self.width()-x-180))
        y = self.height()-48
        self._editor.setGeometry(x,y,width,36)
        self._editor.show()
        self._editor.raise_()

    def _paint(self, p):
        self._buttons.clear()
        self._cells.clear()
        self._plots = {}
        rect = QRectF(self.rect())
        w,h = self.width(),self.height()
        p.fillRect(rect, ink("bg.base"))
        if not self._ref or w < 316 or h < 328:
            label(p,rect,self._text("pdSmall" if self._ref else "pdEmpty"),"text.secondary")
            return
        self._toolbar(p)
        self._footer(p)
        codes = self._rows[self._jaw]
        current = codes.index(self._tooth)
        left = 74 if w > 580 else 64
        count = min(len(codes), max(1, int((w-left-14)/48)))
        start = min(max(0, current-count//2),len(codes)-count)
        teeth = codes[start:start+count]
        col = (w-left-12)/count
        y, end = (88 if h > 445 else 76), h-78 if h > 420 else h-58
        row_h = 40 if h > 480 else 30
        header_h = 26 if h > 440 else 20
        side_h = (end-y-header_h-row_h)*.5
        area = QRectF(12,y,w-24,end-y)
        self._displayed = self._periods if self._compare else (self._period,)
        box(p,area,None,"border",0)
        p.fillRect(QRectF(12,y,w-24,header_h),ink("bg.muted"))
        label(p,QRectF(12,y,left-12,header_h),self._text("pdTooth"),_DIM,"sm")
        middle = y+header_h+side_h
        p.fillRect(QRectF(12,middle,w-24,row_h),ink("bg.muted"))
        label(p,QRectF(12,middle,left-12,row_h),self._text("toothOcclusal"),_DIM,"xs")
        for j,code in enumerate(teeth):
            x = left+j*col
            active = code == self._tooth
            if active:
                p.fillRect(QRectF(x,y,col,end-y),ink("primary.subtle"))
            p.setPen(pen("border.strong" if j and quadrant(self._teeth[code]) !=
                          quadrant(self._teeth[teeth[j-1]]) else "border",1))
            line(p,x,y,x,end)
            label(p,QRectF(x,y,col,header_h), code, "primary" if active else _FG,
                  "sm",weight="semibold")
            d = min(row_h-6, col-8)
            r = QRectF(x+(col-d)*.5,middle+(row_h-d)*.5,d,d)
            tooth_face(p,r,self._teeth[code],False,"present",active,(),{})
            self._cells[code,self._site,None] = QRectF(x,middle,col,row_h)
            self._cells[code,self._site,""] = QRectF(x,y,col,header_h)
        for side,top in enumerate((y+header_h,middle+row_h)):
            self._face(p,teeth,left,top,side_h,col,side)
        if h > 420:
            label(p,QRectF(left,end,118,20),self._text("toothRight"),_DIM,"xs",align=_LEFT)
            label(p,QRectF(w-134,end,122,20),self._text("toothLeft"),_DIM,"xs",align=_RIGHT)
        if len(codes)>count and h>420:
            label(p,QRectF(w*.5-48,end,96,20),f"{start+1}–{start+count} / {len(codes)}",_DIM,"xs")

    def _face(self,p,teeth,left,top,height,col,side):
        n = len(self._displayed)
        row = max(13,min(20,height/(4+n)))
        mark = 20 if height > 94 else 14
        baseline = top+height-row*n
        chart = QRectF(left,top+mark+6,self.width()-left-12,max(1.,baseline-top-mark-12))
        label(p,QRectF(12,top,left-12,mark),self._faces[side],_FG,"xs",weight="semibold")
        self._plots[side] = chart
        lo,hi = self._ticks[0],self._ticks[-1]
        step = max(1,ceil(14*len(self._ticks)/max(10,chart.height())))
        for i,tick in enumerate(self._ticks):
            y = chart.top()+chart.height()*(tick-lo)/(hi-lo)
            p.setPen(pen("border",.8,dashed=True))
            line(p,left,y,self.width()-12,y)
            if i%step==0 and chart.height() > 24:
                label(p,QRectF(12,y-7,left-18,14),self._region.toString(tick,"g",5),_DIM,"xs",align=_RIGHT)
        for y in (top,top+mark,baseline,baseline+row,top+height):
            p.setPen(pen("border",.8))
            line(p,12,y,self.width()-12,y)
        sub = col/3
        locations = [(code,site,left+(j*3+k+.5)*sub) for j,code in enumerate(teeth)
                     for k,site in enumerate(self._order(code)[side*3:side*3+3])]
        for code,site,x in locations:
            selected = code == self._tooth and site == self._site
            if selected:
                p.fillRect(QRectF(x-sub/2,top,sub,baseline-top),ink("primary",.12))
            label(p,QRectF(x-sub/2,top,sub,mark),self._short[site],"primary" if selected else _DIM,
                  "xs",weight="semibold" if selected else "regular")
            self._cells[code,site,self._period,side] = QRectF(x-sub/2,top,sub,baseline-top)
        for k in range(n):
            period = self._displayed[k]
            dashed = self._periods.index(period) != 0
            role = _COLORS[int(dashed)]
            cy = baseline+k*row
            label(p,QRectF(12,cy,left-12,row),period,role,"xs",weight="semibold")
            previous = None
            trace = []
            for code,site,x in locations:
                raw,value = self._get(period,code,site)
                cell = QRectF(x-sub*.5,cy,sub,row)
                self._cells[code,site,period] = cell
                active = code==self._tooth and site==self._site and period==self._period
                if active:
                    box(p,cell.adjusted(.5,.5,-.5,-.5),"primary",radius=2)
                label(p,cell,raw if value is not None else self._text("pdDash"),
                      "bg.base" if active else _DIM if value is None else role,
                      "xs",weight="semibold" if active or not dashed else "regular")
                if value is None:
                    previous = None
                    continue
                y = chart.top()+chart.height()*(float(value)-lo)/(hi-lo)
                pos = QPointF(x,y)
                trace.append((previous,pos,active))
                previous = pos
            with clipped(p,chart.adjusted(0,-5,0,5)):
                p.setPen(pen(role,1.1 if dashed else 1.75,dashed=dashed))
                for a,b,_ in trace:
                    if a is not None:
                        p.drawLine(a,b)
                p.setPen(pen(role,1.1))
                p.setBrush(Qt.NoBrush if dashed else ink(role))
                for _,pos,active in trace:
                    size = 3.6 if dashed else 2.25
                    r = QRectF(pos.x()-size,pos.y()-size,size*2,size*2)
                    p.drawEllipse(r)
                    if active:
                        p.setBrush(Qt.NoBrush)
                        p.drawEllipse(r.adjusted(-3,-3,3,3))
                        p.setBrush(Qt.NoBrush if dashed else ink(role))
                p.setBrush(Qt.NoBrush)

    def _toolbar(self,p):
        w = self.width()
        y = 10
        jw = 64 if w >= 600 else 46
        x = 12
        for key,word in (("upper","toothUpper"),("lower","toothLower")):
            if self._rows[key]:
                self._button(p,QRectF(x,y,jw,28),key,self._text(word),self._jaw==key,compact=True)
                x += jw
        right = w-12
        for key,word in (("next","pdNext"),("prev","pdPrev")):
            size = 72 if w >= 640 else 48
            right -= size
            self._button(p,QRectF(right,y,size,28),key,self._text(word),key=="next",solid=True)
            right -= 6
        if len(self._periods)>1:
            size = 92 if w>=640 else 58
            right -= size
            self._button(p,QRectF(right,y,size,28),"compare",self._text("pdCompare"),self._compare,compact=True)
        if right-x > 52:
            value = self._metric+("  /  "+self._unit if self._unit else "")
            label(p,QRectF(x+12,8,right-x-24,30),value,_FG,"md",align=_LEFT,weight="semibold")
        p.setPen(pen("border",1))
        line(p,0,46,w,46)
        row_y = 54 if self.height()>445 else 48
        x = 12
        for i,period in enumerate(self._periods):
            p.setPen(pen(_COLORS[i],1.6,dashed=bool(i)))
            line(p,x,row_y+12,x+22,row_y+12)
            p.setBrush(ink("bg.base" if i else _COLORS[i]))
            p.drawEllipse(QRectF(x+8,row_y+9,6,6))
            p.setBrush(Qt.NoBrush)
            self._button(p,QRectF(x+26,row_y,64,24),("period",period),period,self._period==period,compact=True)
            x += 104
        label(p,QRectF(x,row_y,88,24),self._text("pdDash")+" "+self._text("rdMissing"),_DIM,"sm",align=_LEFT)
        if w>448:
            label(p,QRectF(x+100,row_y,w-x-114,24),self._hint,_DIM,"sm",align=_RIGHT)

    def _footer(self,p):
        w,h = self.width(),self.height()
        box(p,QRectF(10,h-54,w-20,46),"bg.muted",radius=4)
        r = self._editor.geometry()
        label(p,QRectF(16,h-54,r.x()-22,46),self._tooth+" · "+(self._site if w > 532 else self._short[self._site]),_FG,"sm",align=_LEFT,weight="semibold")
        x = w-16
        if not self._readonly:
            for key,word in (("confirm","pdConfirm"),("missing","pdMissing")):
                bw = 86 if w >= 600 else 64
                x -= bw
                self._button(p,QRectF(x,h-46,bw,30),key,self._text(word),key=="confirm",solid=True)
                x -= 6
        other = self._periods[1-self._periods.index(self._period)] if len(self._periods)>1 else None
        info = self._unit
        result = self._editor.value()
        if other and self._compare and x-r.right()>118:
            raw,value = self._get(other,self._tooth,self._site)
            info += "      "+other+"  "+(raw or self._text("pdDash"))+" "+self._unit
            if value is not None and result["number"] is not None:
                delta = result["number"]-value
                number = format(delta,"+f").replace(".",self._region.decimalPoint())
                info += "      "+self._text("pdChange",value=number,unit=self._unit)
        label(p,QRectF(r.right()+8,h-54,max(0,x-r.right()-16),46),info,_DIM,"sm",align=_LEFT)
