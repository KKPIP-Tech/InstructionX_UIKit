# -*- coding: utf-8 -*-
"""传递函数画布。高密度直方图保留每个设备列的峰值。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPolygonF, QKeySequence

from ._render.controls import box
from ._render.view import View, ink, label, pen
from ._wave_scene import line


def _dot(x, y, r):
    return QRectF(x-r, y-r, r*2, r*2)


class TransferPlot(View):
    def __init__(self, editor, parent, backend):
        self.editor = editor
        self._drag = None
        super().__init__(parent, backend=backend)

    def sizeHint(self):
        return QSize(556, 314)

    def minimumSizeHint(self):
        return QSize(206, 176)

    def area(self):
        return QRectF(46, 30, max(1, self.width()-68), max(1, self.height()-102))

    def position(self, index, band=False):
        r = self.area()
        x, _, a = self.editor._curve.points[index]
        return QPointF(r.x()+x*r.width(), r.bottom()+54 if band else r.bottom()-a*r.height())

    def _paint(self, p):
        e = self.editor
        p.fillRect(QRectF(self.rect()), ink("bg.base"))
        if not e._curve:
            label(p, QRectF(self.rect()), e._text("tfEmpty"), "medical.muted")
            return
        r = self.area()
        a, b, y = r.left(), r.right(), r.bottom()
        w, h = r.width(), r.height()
        label(p, QRectF(2, 0, 114, 22), e._text("volumeOpacity"), "medical.ink", "md",
              align=Qt.AlignLeft | Qt.AlignVCenter, weight="semibold")
        if self.width() > 356:
            p.fillRect(QRectF(b-208, 6, 10, 10), ink("primary", .32))
            label(p, QRectF(b-196, 0, 88, 22), e._text("tfHist"), "medical.muted", "sm")
            p.setPen(pen("primary", 2))
            line(p, b-92, 11, b-72, 11)
            label(p, QRectF(b-70, 0, 70, 22), e._text("tfCurve"), "medical.muted", "sm")
        p.setPen(pen("primary", 1, opacity=.13))
        for x in np.linspace(a, b, max(3, min(11, int(w/44)))):
            line(p, x, r.top(), x, y)
        divisions = 5 if h >= 134 else 2
        for i in range(divisions+1):
            yy = y-h*i/divisions
            p.setPen(pen("primary", 1, opacity=.13))
            line(p, a, yy, b, yy)
            label(p, QRectF(0, yy-10, 38, 20), f"{100*i/divisions:.0f}%", "medical.muted", "xs",
                  align=Qt.AlignRight | Qt.AlignVCenter)
        hist = e._hist
        count = min(len(hist), max(1, round(w*self.devicePixelRatioF())))
        if len(hist) > count:
            hist = np.maximum.reduceat(hist, np.arange(count)*len(hist)//count)
        p.setPen(pen("primary", max(.5, w/count*.9), opacity=.29))
        for j, height in enumerate(hist*(h*.88)):
            if height > 0:
                x = a+(j+.5)*w/count
                line(p, x, y, x, y-height)
        nodes, selected = e._curve.points, e._selected
        stops = [self.position(i) for i in range(len(nodes))]
        path = QPolygonF([stops[0]])
        style = e._curve.interpolation
        for l, u in zip(stops, stops[1:]):
            if style == "step":
                path.append(QPointF(u.x(), l.y()))
            if style == "smooth":
                for j in range(1, 21):
                    q = j/21
                    path.append(QPointF(l.x()+q*(u.x()-l.x()), l.y()+q*q*(3-2*q)*(u.y()-l.y())))
            path.append(u)
        p.setPen(pen("primary", 2))
        p.drawPolyline(path)
        self._band(p, r, nodes, style)
        keep = []
        dense = len(nodes) > w/20
        for i in dict.fromkeys((selected, 0, len(stops)-1, *range(len(stops)))):
            x, yy = stops[i].toTuple()
            hot = i == selected
            if (not dense or hot) and yy < y-10:
                p.setPen(pen("primary", 1, True, .46))
                line(p, x, yy+5, x, y)
            txt = e._format(nodes[i][0])
            width = min(self.width(), max(42, len(txt)*8+8))
            tx = max(0., min(self.width()-width, x-width/2))
            rect = QRectF(tx, y+5, width, 20)
            if not any(rect.intersects(other) for other in keep):
                label(p, rect, txt, "primary" if hot else "medical.muted", "xs",
                      weight="bold" if hot else "regular")
                keep.append(rect)
        for i in [n for n in range(len(stops)) if n != selected]+[selected]:
            x, yy = stops[i].toTuple()
            hot = i == selected
            p.setPen(pen("primary", 1.6))
            p.setBrush(ink("primary" if hot else "bg.base"))
            p.drawEllipse(_dot(x, yy, 5 if hot else 3 if dense else 4))
            if hot:
                p.setBrush(Qt.NoBrush)
                p.setPen(pen("primary", 1, opacity=.74))
                p.drawEllipse(_dot(x, yy, 9))
            p.setBrush(QColor(nodes[i][1]))
            p.setPen(pen("medical.ink", 1.7 if hot else 1))
            d = 5 if hot or not dense else 3
            p.drawPolygon(QPolygonF([QPointF(x, y+48), QPointF(x+d, y+54), QPointF(x+d, y+60),
                                     QPointF(x-d, y+60), QPointF(x-d, y+54)]))
        p.setBrush(Qt.NoBrush)
        xy = stops[selected]
        text = e._text("tfValue", value=e._format(nodes[selected][0]), alpha=f"{nodes[selected][2]*100:.0f}")
        width = min(w, max(88, len(text)*8+14))
        tip = QRectF(max(a, min(b-width, xy.x()-width/2)), xy.y()-40, width, 24)
        if tip.y() < r.y()-4:
            tip.moveTop(xy.y()+14)
        box(p, tip, "medical.scope")
        label(p, tip, text, "medical.bright", "sm", weight="semibold")
        if self.hasFocus():
            box(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), None, "primary")

    @staticmethod
    def _band(p, r, nodes, style):
        gradient = QLinearGradient
        if hasattr(p, "ctx"):
            from PySide6.QtCanvasPainter import QCanvasLinearGradient
            gradient = QCanvasLinearGradient
        for (a, ca, _), (b, cb, _) in zip(nodes, nodes[1:]):
            x = r.x()+a*r.width()
            segment = QRectF(x, r.bottom()+30, (b-a)*r.width(), 16)
            first, last = QColor(ca), QColor(cb)
            if style == "step":
                p.fillRect(segment, first)
                continue
            ramp = gradient(x, 0., segment.right(), 0.)
            ramp.setColorAt(0., first)
            if style == "smooth":
                left, right = np.array(first.getRgbF()[:3]), np.array(last.getRgbF()[:3])
                for i in range(1, 8):
                    t = i/8
                    ramp.setColorAt(t, QColor.fromRgbF(*(left+t*t*(3-2*t)*(right-left))))
            ramp.setColorAt(1., last)
            p.fillRect(segment, ramp)

    def _hit(self, pos):
        e, r = self.editor, self.area()
        band = pos.y() > r.bottom()+23
        i = min(range(len(e._curve.points)), key=lambda j: (self.position(j, band)-pos).manhattanLength())
        return i, band, (self.position(i, band)-pos).manhattanLength() <= 16

    def mousePressEvent(self, event):
        e = self.editor
        if e._curve and event.button() == Qt.LeftButton:
            i, band, hit = self._hit(event.position())
            e.select_node(i)
            if hit and not e._read_only and (e._mode == 2 or band == (e._mode == 0)):
                self._drag = (i, band, e._curve, event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def _move(self, pos):
        if self._drag is None:
            return
        i, band, start, origin = self._drag
        e, r = self.editor, self.area()
        x, _, alpha = start.points[i]
        x += (pos.x()-origin.x())/r.width()
        if not band:
            alpha -= (pos.y()-origin.y())/r.height()
        e._drag_node(i, x, alpha, start)

    def mouseMoveEvent(self, event):
        if self._drag:
            self._move(event.position())
        elif self.editor._curve:
            self.setCursor(Qt.PointingHandCursor if self._hit(event.position())[2] else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if self._drag and event.button() == Qt.LeftButton:
            self._move(event.position())
            self._drag = None

    def mouseDoubleClickEvent(self, event):
        self._drag = None
        e, pos, r = self.editor, event.position(), self.area()
        if not e._curve or e._read_only or event.button() != Qt.LeftButton:
            return
        x = (pos.x()-r.x())/r.width()
        if 0 < x < 1 and r.y() <= pos.y() <= r.bottom()+60 and not self._hit(pos)[2]:
            a = (r.bottom()-pos.y())/r.height() if pos.y() <= r.bottom() and e._mode != 0 else None
            e.add_node(x, opacity=a)

    def keyPressEvent(self, event):
        e = self.editor
        if not e._curve:
            return super().keyPressEvent(event)
        i = e._selected
        key = event.key()
        if event.matches(QKeySequence.Undo):
            e.undo()
        elif event.matches(QKeySequence.Redo):
            e.redo()
        elif key in (Qt.Key_PageDown, Qt.Key_PageUp):
            e.select_node((i+(1 if key == Qt.Key_PageDown else -1)) % len(e._curve.points))
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            e.remove_node()
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            x, _, a = e._curve.points[i]
            dx = int(key == Qt.Key_Right)-int(key == Qt.Key_Left)
            da = int(key == Qt.Key_Up)-int(key == Qt.Key_Down)
            e._drag_node(i, x+dx/len(e._hist), a+da*.01 if e._mode else a, None)
        elif key == Qt.Key_Escape and self._drag:
            start = self._drag[2]
            self._drag = None
            if e._curve.points != start.points:
                e.undo()
        else:
            return super().keyPressEvent(event)
        event.accept()
