# -*- coding: utf-8 -*-
"""轮廓取归一化牙冠、牙根及五个表面分区，绘制和命中用同一投影。"""

from math import cos, sin, pi, copysign

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ._render.view import ink, pen
from ._teeth import is_primary, surfaces
from ._wave_scene import line


def _shape(fdi):
    pos = int(fdi[1])
    if pos <= 2:
        return .61 if pos == 1 else .52, .59, 1
    if pos == 3:
        return .6, .78, 1
    if not is_primary(fdi) and pos <= 5:
        return .78, .81, 2 if pos == 4 else 1
    return .96 if pos != 8 else .87, .93, 3 if fdi[0] in "1256" else 2


def _spline(points, step=5):
    """闭合曲线用等距参数取样，避免在两个后端采用不同语义的圆弧。"""
    result = QPolygonF()
    for i in range(len(points)):
        a, b, c, d = (QPointF(*points[j%len(points)]) for j in range(i-1, i+3))
        for j in range(step):
            t = j/step
            result.append(b+((c-a)+((a*2-b*5+c*4-d)+(b*3-c*3+d-a)*t)*t)*(.5*t))
    return result


def _poly(p, shape, fill, outline, *, dashed=False, opacity=1.):
    p.setBrush(ink(fill, opacity) if fill else Qt.NoBrush)
    p.setPen(pen(outline, 1.2) if outline and not dashed else Qt.NoPen)
    p.drawPolygon(shape)
    p.setBrush(Qt.NoBrush)
    if dashed:
        p.setPen(pen(outline, 1., dashed=True))
        if getattr(p, "_instrument_canvas", False):
            from PySide6.QtGui import QPainterPath
            path = QPainterPath()
            path.addPolygon(shape)
            path.closeSubpath()
            p._dashed(path)
        else:
            p.drawPolygon(shape)


def tooth_body(p, rect, fdi, upper, state, selected, roots):
    """上颌牙根朝上，下颌牙根朝下。乳牙冠更短，根部采用分叉轮廓。"""
    if rect.height() < 10:
        return
    width, _, count = _shape(fdi)
    x = rect.center().x()
    y = rect.bottom() if upper else rect.top()
    dx = min(58., rect.width())*width
    dy = min(rect.height(), dx*3.5)*(1 if upper else -1)
    if is_primary(fdi):
        dy *= .85
    crown = min(abs(dy)*(.48 if roots else .88), dx*(1.23 if count == 1 else .89))
    h = crown if upper else -crown
    outline = ("primary" if selected else "border.strong" if state == "unlisted" else
               "medical.muted" if state != "unerupted" else "medical.caption")
    hollow = state in ("unlisted", "unknown", "missing", "unerupted")
    shade = "primary.subtle" if selected else "bg.base"
    if roots and abs(dy)-crown > 4.:
        for i in range(count):
            mid = x+((i+.5)/count-.5)*dx*.86
            end = x+(mid-x)*(1.37 if count > 1 else .8)+dx*(.035 if i%2 else -.04)
            w = dx*(.32 if count == 1 else .51/count)
            length = dy*(.8 if count == 3 and i == 1 else .98)
            poly = _spline([(mid-w, y-h*.75), (mid-w*.73, y-h*.9-length*.21),
                            (end-w*.28, y-length*.92), (end, y-length),
                            (end+w*.37, y-length*.83), (mid+w, y-h*.78)])
            _poly(p, poly, shade, outline, dashed=hollow)
            if not hollow:
                p.setPen(pen("border.strong", .9))
                line(p, mid, y-h*.88, end, y-length*.87)
    cusp = .14 if int(fdi[1]) == 3 else .05
    poly = _spline([(x+u*dx, y-v*h) for u, v in
                    ((-.45, .15), (-.41, .85), (-.22, .99), (.17, .98), (.42, .86),
                     (.46, .15), (.27, .04), (.0, cusp if count > 1 else .0), (-.29, .04))])
    if state != "fragment":
        _poly(p, poly, shade, outline, dashed=hollow)
        if not hollow:
            p.setPen(pen("border.strong", .8))
            line(p, x-.28*dx, y-.18*h, x-.26*dx, y-.69*h)
            line(p, x+.31*dx, y-.24*h, x+.26*dx, y-.67*h)
    if is_primary(fdi) and state != "unlisted":
        p.setPen(Qt.NoPen)
        p.setBrush(ink("medical.teal"))
        p.drawEllipse(QRectF(x-2.8, y-h*.5-2.8, 5.6, 5.6))
        p.setBrush(Qt.NoBrush)
    if state == "missing":
        p.setPen(pen("warning.hover", 2.))
        for sign in (-1, 1):
            line(p, x-sign*dx*.44, y-.12*h, x+sign*dx*.44, y-h*.98)


def face_map(rect, fdi, mirror, *, expanded=False):
    """圆角牙面轮廓按中央、近远中与颊舌方向分区。"""
    w, h, count = _shape(fdi)
    half = .48*min(rect.width(), rect.height())
    rx, ry = half*(1. if expanded else max(w, .82)), half*(1. if expanded else h)
    center = rect.center()
    key = surfaces(fdi, mirror)
    def point(angle, scale):
        c, s = cos(angle), sin(angle)
        power = .61 if count > 1 or expanded else .85
        dip = 1.-(.1 if count > 1 or expanded else .02)*cos(angle*2)**6
        u = copysign(abs(c)**power, c)
        v = copysign(abs(s)**power, s)
        return center+QPointF(rx*u, ry*v)*(scale*dip)
    inner = [center+QPointF(rx*dx*.35, ry*dy*.35) for dx, dy in ((-1,-1), (1,-1), (1,1), (-1,1))]
    result = {key[4]:QPolygonF(inner)}
    outline = []
    for i, name in enumerate(key[:4]):
        pts = [point((-3+i*2+j/6)*pi*.25, 1.) for j in range(13)]
        outline.extend(pts[:-1])
        result[name] = QPolygonF([inner[i], *pts, inner[(i+1)%4]])
    return QPolygonF(outline), result


def tooth_face(p, rect, fdi, mirror, state, selected, marks, fills, *, expanded=False):
    outer, cells = face_map(rect, fdi, mirror, expanded=expanded)
    hollow = state in ("unlisted", "unknown", "missing", "unerupted")
    edge = "primary" if selected else "border.strong" if state == "unlisted" else "medical.muted"
    _poly(p, outer, "primary.subtle" if selected else "bg.muted", edge, dashed=hollow)
    if state == "missing":
        c, d = rect.center(), min(rect.height(), rect.width())*.31
        p.setPen(pen("warning.hover", 1.8))
        for sign in (-1, 1):
            line(p, c.x()-d, c.y()-d*sign, c.x()+d, c.y()+d*sign)
    elif not hollow or expanded:
        for key, points in cells.items():
            if key in marks or key in fills:
                _poly(p, points, "primary" if key in marks else fills[key], None)
        middle = next(iter(cells.values()))
        p.setPen(pen(edge, 1.3 if expanded else .84))
        p.drawPolygon(middle)
        for i in range(4):
            p.drawLine(middle[i], outer[i*12])
        c, size = rect.center(), min(rect.width(), rect.height())*.09
        p.setPen(pen("bg.base" if next(iter(cells)) in marks else edge, 1.2))
        line(p, c.x()-size, c.y()-size*.4, c.x(), c.y()+size*.16)
        line(p, c.x(), c.y()+size*.16, c.x()+size, c.y()-size*.4)
        if expanded:
            line(p, c.x(), c.y()+size*.16, c.x()-size*.36, c.y()+size*.65)
    return cells
