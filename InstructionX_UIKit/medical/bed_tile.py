# -*- coding: utf-8 -*-
"""床位位置、占用与关联快照。选择态和键盘焦点独立，失联不推断空闲。"""

from collections.abc import Mapping

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter

from ..icons import get_pixmap, ICONOIR_ICONS
from ..theme import T
from ._render.controls import box
from ._render.view import ink, label, pen
from ._status_widget import StatusWidget
from .source import MedicalError

_INK = "medical.ink"
_MUTED = "medical.muted"
_TONES = {"plain":_INK, "muted":_MUTED, "accent":"primary", "notice":"warning.hover",
          "critical":"danger", "teal":"medical.teal"}


class BedTile(StatusWidget):
    """只显示提供的床位快照。宿主负责选中集合、重新排序与补齐。"""

    activated = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._selected = False
        self._pressed = None
        self._icons = {}
        self._sync()

    @staticmethod
    def _validate(values):
        if (not isinstance(values, Mapping) or set(values)-{"room","label","suffix","occupancy","link","device"}
                or not values.get("label") or any(not isinstance(values.get(k,""),str) or len(values.get(k,""))>512
                                                 for k in ("room","label","suffix","device"))):
            raise MedicalError("bed.fields")
        for key in ("occupancy","link"):
            part = values.get(key)
            if part is None:
                continue
            if (not isinstance(part, Mapping) or set(part)-{"text","icon","tone"}
                    or not all(isinstance(part.get(k,""),str) and len(part.get(k,""))<=256
                               for k in ("text","icon","tone"))
                    or not part.get("text") or part.get("tone","plain") not in _TONES
                    or part.get("icon") and part["icon"] not in ICONOIR_ICONS):
                raise MedicalError("bed.status")

    @property
    def selected(self):
        return self._selected

    def set_selected(self, value):
        self._selected = bool(value) and self._feed.current is not None
        self._sync()

    def set_document(self, event):
        before = self._feed.current
        if event is not None:
            self._feed._validated(event)
        if (not before or not event or before.ref.key!=event.ref.key or before.ref.token!=event.ref.token):
            self._selected = False
            self._pressed = None
        super().set_document(event)

    def displayed_state(self):
        status = self.source_status()
        entry = self._feed.current
        status.update(selected=self._selected, last_known=bool(entry and self._feed.state!="valid"))
        if entry:
            status.update(entry.values)
        return status

    def _sync(self):
        self._icons.clear()
        data = self.displayed_state()
        parts = [data.get("room"), data.get("label"), data.get("suffix"), self._status(),
                 (data.get("occupancy") or {}).get("text"), (data.get("link") or {}).get("text"),
                 data.get("device"), self._text("bedSelected") if self._selected else ""]
        self.setAccessibleDescription(" · ".join(v for v in parts if v))
        self.update()

    def sizeHint(self):
        return QSize(286,146)

    def minimumSizeHint(self):
        return QSize(172,116)

    def _activate(self):
        if not self._readonly and self._feed.current and self.isEnabled():
            serial = self._feed.serial
            self._feed.ready()
            if self._feed.current and self._feed.serial == serial:
                ref = self._feed.current.ref
                self.activated.emit(dict(key=ref.key, ref=ref, state=self._feed.state, selected=self._selected))

    def mousePressEvent(self, event):
        if event.button()==Qt.LeftButton:
            self._pressed = self._feed.serial
            self.setFocus(Qt.MouseFocusReason)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button()==Qt.LeftButton:
            pressed, self._pressed = self._pressed, None
            if pressed == self._feed.serial and self.rect().contains(event.position().toPoint()):
                self._activate()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return,Qt.Key_Space,Qt.Key_Enter):
            if not event.isAutoRepeat():
                self._activate()
            event.accept()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        self.update()

    def _icon(self,p,name,x,y,size,role):
        if name:
            key = name,size,role
            if key not in self._icons:
                if len(self._icons)>=12:
                    self._icons.clear()
                self._icons[key] = get_pixmap(name,size,T("color."+role))
            p.drawPixmap(int(x),int(y),self._icons[key])

    def paintEvent(self,event):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing|QPainter.TextAntialiasing)
            self._draw(p)

    def _draw(self,p):
        r = QRectF(self.rect()).adjusted(2,2,-2,-2)
        box(p,r,"primary.subtle" if self._selected else "bg.base","primary" if self._selected else "border",9)
        if self.hasFocus():
            p.setPen(pen("primary",1.4,True))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(3,3,-3,-3),7,7)
        if not self._feed.current:
            label(p,r,self._text("bedEmpty"),_MUTED,"sm")
            return
        data = self._feed.current.values
        last = self._feed.state!="valid"
        pad = T("layout.card.pad_x")
        x = r.left()+pad
        w = r.width()-2*pad
        y = r.top()+6
        short = w<214
        occ = data.get("occupancy") or {}
        link = data.get("link") or {}
        tone = _MUTED if last else _TONES[occ.get("tone","muted")]
        status = occ.get("text",self._text("rdUnknown"))
        if last:
            status = self._text("bedLast", value=status)
        title = data.get("room","")
        sw = min(w*.46,max(44,label(p,QRectF(),status,tone,"xs")+18))
        bubble = QRectF(x+w-sw,y+2,sw,22)
        box(p,bubble,tone,alpha=.12)
        label(p,bubble,status,tone,"xs",weight="medium")
        label(p,QRectF(x,y,w-sw-6,26),title,_MUTED,"xs" if short else "sm",
              weight="medium" if last else "regular",align=Qt.AlignLeft)
        icon_size = 26 if short else 36
        mid = r.center().y()-2
        name = occ.get("icon","bed")
        icon_box = QRectF(x,mid-icon_size/2,icon_size,icon_size)
        if name:
            box(p,icon_box,tone,radius=8,alpha=.1)
            size = 20 if short else 24
            self._icon(p,name,icon_box.center().x()-size/2,mid-size/2,size,tone)
        pos = x+(icon_size+10 if name else 0)
        width = x+w-pos-(26 if self._selected else 0)
        extra = data.get("suffix","")
        end = label(p,QRectF(),extra,_INK,"md")+6 if extra else 0
        scale = "hero" if not short else "display"
        amount = data["label"]
        if label(p,QRectF(),amount,_INK,scale,weight="bold") > width-end:
            scale = "title.sm"
        ink_width = label(p,QRectF(pos,mid-22,width-end,44),amount,_INK if not last else _MUTED,
                          scale,weight="bold",align=Qt.AlignLeft)
        if end > 0:
            label(p,QRectF(pos+min(ink_width,width-end)+4,mid-12,end,28),extra,_INK,"md",align=Qt.AlignLeft)
        if self._selected:
            center = QPointF(x+w-12,mid)
            p.setPen(Qt.NoPen)
            p.setBrush(ink("primary"))
            p.drawEllipse(center,10,10)
            p.setBrush(Qt.NoBrush)
            self._icon(p,"check",center.x()-8,mid-8,16,"bg.base")
        y = r.bottom()-34
        p.fillRect(QRectF(x,y,w,1),ink("border"))
        if last:
            label(p, QRectF(x,y,w,32), self._status(), "warning.hover", "sm", align=Qt.AlignLeft)
            return
        name = link.get("icon","")
        role = _TONES[link.get("tone","muted")]
        left = x
        if name:
            self._icon(p,name,x,y+8,16,role)
            left += 21
        marker = data.get("device","")
        n = min(w*.42,label(p,QRectF(),marker,_MUTED,"xs")+8) if marker else 0
        label(p,QRectF(left,y,x+w-n-left,32),link.get("text",self._text("bedLinkUnknown")),role,
              "xs" if short else "sm",align=Qt.AlignLeft)
        if marker:
            label(p,QRectF(x+w-n,y,n,32),marker,_MUTED,"xs",align=Qt.AlignRight)
