# -*- coding: utf-8 -*-
"""按宿主定义的参考区间和测量点画标尺，单一 Canvas 支持多行滚动。"""

from math import ceil

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPolygonF

from .._instruments.drawing import disc
from ._render.controls import box, triangle
from ._render.view import View, clipped, ink, label, pen
from ._wave_scene import line
from .bands import BandRow, numeric
from .source import MedicalError


INK = "medical.ink"
MUTED = "medical.muted"
TEAL = "medical.teal"


def _bounds(row):
    xs = [numeric(v) for item in row.intervals for v in (item.low,item.high) if v is not None]
    if row.marker is not None:
        xs.append(numeric(row.marker))
    if row.domain:
        return row.domain
    low,high = min(xs),max(xs)
    spread = (high-low)/5 if low!=high else (abs(low) or numeric(1))/2
    return low-spread,high+spread


class ReferenceBand(View):
    """单行或多行标尺，支持缺少上下限、参考范围或测量点，不作结论判定。"""

    marker_activated = Signal(object)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent, backend=backend)
        self._rows = {}
        self._keys = ()
        self._index = {}
        self._token = None
        self._current = None
        self._legend = True
        self._title = None
        self._scroll = 0.
        self._pressed = None
        self._hits = {}

    def sizeHint(self):
        return QSize(866, min(560, max(112, len(self._keys)*82+52)))

    def minimumSizeHint(self):
        return QSize(240, 86)

    def set_heading(self, title=None, *, legend=True):
        self._title = title
        self._legend = bool(legend)
        self._refresh()

    def set_document(self, rows):
        if isinstance(rows,BandRow):
            rows = (rows,)
        data = {}
        token = None
        for item in rows:
            if (not isinstance(item,BandRow) or len(data)>=100000 or item.ref.key in data
                    or token is not None and item.ref.token != token):
                raise MedicalError("band.rows")
            data[item.ref.key] = item
            token = item.ref.token
        self._rows, self._token = data,token
        self._keys = tuple(data)
        self._index = {key:i for i,key in enumerate(self._keys)}
        self._scroll = 0.
        self._hits.clear()
        self._current = self._pressed = None
        self.setAccessibleDescription("")
        self.updateGeometry()
        self._refresh()

    def clear(self):
        self.set_document(())

    def apply_row(self, row):
        if not isinstance(row,BandRow):
            raise MedicalError("band.rows")
        before = self._rows.get(row.ref.key)
        if not before or row.ref.token != self._token or row.ref.revision <= before.ref.revision:
            return False
        self._rows[row.ref.key] = row
        if row.ref.key == self._current:
            self._describe(row)
        self._refresh()
        return True

    def location(self, key):
        return self._rows[key].location() if key in self._rows else None

    def _describe(self, row):
        self.setAccessibleDescription(" · ".join(v for v in (row.title, row.raw, row.unit, row.caption) if v))

    def _layout(self):
        compact = self.width() < 570
        head = 46 if self.height()>=148 and (self._legend or self._title) else 0
        minimum = 106 if compact else 76
        available = max(0, self.height()-head)
        step = min(140., max(minimum, available/max(1,len(self._rows))))
        maximum = max(0, len(self._rows)*step-available)
        return compact,head,step,maximum

    def select_marker(self, key):
        if key not in self._rows:
            raise MedicalError("band.key")
        _,head,step,maximum = self._layout()
        top = self._index[key]*step
        self._scroll = max(0., min(maximum, min(top,max(self._scroll,top+head+step-self.height()))))
        self._current = key
        row = self._rows[key]
        self._describe(row)
        self._refresh()
        self.marker_activated.emit(row.location())

    def wheelEvent(self, event):
        _,head,step,maximum = self._layout()
        before = self._scroll
        delta = event.pixelDelta().y() or event.angleDelta().y()/120*step
        self._scroll = max(0.,min(maximum,self._scroll-delta))
        if self._scroll != before:
            self._refresh()
            event.accept()
        else:
            super().wheelEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if self._keys and key in (Qt.Key_Down,Qt.Key_Up,Qt.Key_End,Qt.Key_Home,Qt.Key_Return,Qt.Key_Enter):
            i = self._index.get(self._current, -1)
            if key == Qt.Key_Down:
                i += 1
            elif key == Qt.Key_Up:
                i -= 1
            elif key in (Qt.Key_Home, Qt.Key_End):
                i = 0 if key==Qt.Key_Home else len(self._keys)-1
            self.select_marker(self._keys[max(0,min(i,len(self._keys)-1))])
            event.accept()
        else:
            super().keyPressEvent(event)

    def _hit(self, point):
        return next((k for k,r in self._hits.items() if r.contains(point)),None)

    def mousePressEvent(self, event):
        if event.button()==Qt.LeftButton:
            self._pressed = self._hit(event.position())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button()==Qt.LeftButton:
            key, self._pressed = self._pressed, None
            if key is not None and key==self._hit(event.position()):
                self.select_marker(key)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def _paint(self, p):
        area = QRectF(self.rect())
        p.fillRect(area,ink("bg.base"))
        self._hits.clear()
        if not self._rows:
            label(p,area,self._text("bandEmpty"),MUTED)
            return
        w = self.width()
        compact,head,step,maximum = self._layout()
        self._scroll = min(self._scroll, maximum)
        if head:
            title = self._title if self._title is not None else self._text("bandTitle")
            reserve = 436 if self._legend and w>=636 else 0
            label(p,QRectF(18,0,w-reserve-32,head),title,INK,"title.sm",align=Qt.AlignLeft,weight="bold")
            if reserve:
                x = w-reserve
                for i, key in enumerate(("bandClosed","bandOpen","bandSpan","bandPoint")):
                    point = QPointF(x+8,head/2)
                    if i<2:
                        self._dot(p,point,not i)
                    elif i==2:
                        box(p,QRectF(x-4,head/2-3,22,6),TEAL,radius=3,alpha=.42)
                    else:
                        triangle(p,x+8,head/2,4,"primary")
                    label(p,QRectF(x+24,0,78,head),self._text(key),MUTED,"sm",align=Qt.AlignLeft)
                    x+=108
            p.fillRect(QRectF(0,head-1,w,1),ink("border"))
        body = area.adjusted(0,head,0,0)
        first = int(self._scroll/step)
        stop = min(len(self._keys),first+ceil(body.height()/step)+1)
        with clipped(p,body):
            for i in range(first,stop):
                y = head+i*step-self._scroll
                rect = QRectF(0,y,w,step)
                k = self._keys[i]
                self._hits[k] = rect.intersected(body)
                if k==self._current:
                    p.fillRect(rect,ink("primary.subtle"))
                    p.fillRect(QRectF(0,y,3,step),ink("primary"))
                self._draw_row(p,rect,self._rows[k],compact)
                p.fillRect(QRectF(16,y+step-1,w-32,1),ink("border.subtle"))
            if maximum:
                thumb = max(12., body.height()**2/(body.height()+maximum))
                box(p,QRectF(w-6,head+(body.height()-thumb)*self._scroll/maximum,4,thumb),
                    "border.strong",radius=2)

    def _dot(self, p, point, included):
        p.setPen(pen(TEAL,1.5,included is None))
        p.setBrush(ink(TEAL if included else "bg.base"))
        p.drawEllipse(disc(point,4.5))
        p.setBrush(Qt.NoBrush)
        if included is None:
            p.drawEllipse(disc(point,1.25))

    def _draw_row(self, p, r, row, compact):
        note = row.caption
        if not note and not row.intervals:
            note = self._text("bandUnavailable")
        w = r.width()
        x = 14.
        anchor = r.top()+22 if compact else r.center().y()
        limit = w-14 if compact else min(326.,w*.32)
        left = min(limit*.6, limit-70)
        label(p,QRectF(x,anchor-20,left-x,22),row.title,INK,"md",align=Qt.AlignLeft,weight="semibold")
        label(p,QRectF(x,anchor+1,left-x,20),note,MUTED,"xs",align=Qt.AlignLeft)
        raw = row.raw or self._text("rdNoValue")
        room = limit-left-6
        scale = "title.md" if label(p,QRectF(),raw,INK,"title.md",weight="semibold") <= room else "sm"
        if label(p,QRectF(),raw,INK,scale,weight="semibold") > room:
            raw = self._text("rdNoValue")
        label(p,QRectF(left+6,anchor-21,room,24),raw,"primary" if row.raw else MUTED,scale,
              align=Qt.AlignRight,weight="semibold")
        label(p,QRectF(left+6,anchor+1,room,20),row.unit,MUTED,"xs",align=Qt.AlignRight)
        start = 28 if compact else limit+42
        end = w-34
        mid = r.center().y()+23 if compact else r.center().y()+3
        if end <= start:
            return
        if not row.intervals or any(v.unit!=row.unit for v in row.intervals):
            p.setPen(pen(MUTED,1,True,.54))
            line(p,start,mid,end,mid)
            reason = "bandUnavailable" if not row.intervals else "bandUnit"
            width = min(end-start,184)
            note = QRectF((start+end-width)/2,mid-14,width,28)
            box(p,note,"bg.muted")
            label(p,note,self._text(reason),MUTED,"sm")
            return
        a,b = _bounds(row)

        def pos(value):
            return start+float((value-a)/(b-a))*(end-start)

        box(p,QRectF(start,mid-3,end-start,6),"bg.muted",radius=3)
        digits = []
        for v in row.intervals:
            lo = numeric(v.low) if v.low is not None else a
            hi = numeric(v.high) if v.high is not None else b
            if lo>b or hi<a:
                continue
            x1,x2 = pos(max(a,lo)),pos(min(b,hi))
            box(p,QRectF(x1,mid-3,max(1,x2-x1),6),TEAL,radius=3,alpha=.4)
            for x,raw,closed,sign,val in ((x1,v.low,v.low_closed,1,lo),(x2,v.high,v.high_closed,-1,hi)):
                if raw is None or not a<=val<=b:
                    p.setPen(pen(TEAL,1.5))
                    p.drawPolyline(QPolygonF([QPointF(x+sign*6,mid-6),QPointF(x,mid),QPointF(x+sign*6,mid+6)]))
                else:
                    self._dot(p,QPointF(x,mid),closed)
                    digits.append((x,str(raw)))
        previous = start-30
        for x, text in sorted(digits):
            width = label(p,QRectF(),text,MUTED,"xs")+6
            if x-width/2>previous and x+width/2<w-4:
                label(p,QRectF(x-width/2,mid+8,width,20),text,MUTED,"xs")
                previous = x+width/2
        if row.marker is not None:
            value = numeric(row.marker)
            if a<=value<=b:
                x = pos(value)
                marker = str(row.marker)
                width = max(42.,label(p,QRectF(),marker,"bg.base","sm",weight="semibold")+16)
                if width < end-start:
                    left = min(max(start-20,x-width/2),end+20-width)
                    rect = QRectF(left,mid-32,width,20)
                    box(p,rect,"primary")
                    label(p,rect,marker,"bg.base","sm",weight="semibold")
                triangle(p,x,mid-10,4,"primary")
                p.setPen(pen("primary",1.5))
                line(p,x,mid-8,x,mid+6)
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(QPointF(x,mid),2.6))
                p.setBrush(Qt.NoBrush)
            else:
                label(p,QRectF(start,mid-30,end-start,22),self._text("bandOutside"),MUTED,"sm",
                      align=Qt.AlignLeft if value<a else Qt.AlignRight)
