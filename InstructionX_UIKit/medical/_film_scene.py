# -*- coding: utf-8 -*-
"""投影片网格与复核区采用相同源像素变换，按可见区域保留纹理。"""

from collections import OrderedDict
from math import hypot

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter

from ._image_geometry import spacing, transform, ruler_size
from ._render.controls import box
from ._render.layers import Plane, PlaneGrid
from ._render.pixels import default_window, plane_window, frame_image
from ._render.view import ink, pen, label, clipped

_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter


def _scale(film):
    if film.calibrated:
        return spacing(film.frame.geometry)
    if (detector := film.frame.dimensions.get("detector_spacing")) is not None:
        return tuple(detector)[::-1]
    return 1., 1.


def _transform(film, area, zoom, offset):
    return transform(area, film.frame.pixels.shape, _scale(film), zoom,
                     offset, film.rotation, (film.mirror, False))


def _uv(t, rect, shape):
    inv, ok = t.inverted()
    if not ok:
        raise ValueError("film.transform")
    a = inv.map(rect.topLeft())
    dx, dy = inv.map(rect.topRight())-a, inv.map(rect.bottomLeft())-a
    h, w = shape[:2]
    return ((a.x()+.5)/w, (a.y()+.5)/h, .5), (dx.x()/w, dx.y()/h, 0.), (dy.x()/w, dy.y()/h, 0.)


class FilmScene:
    def _layout(self):
        w, h = max(2, self.width()), max(2, self.height())
        top = 48 if w >= 780 else 82
        bottom = 48 if w >= 730 else 76
        self._zone = QRectF(0, top, w, max(2, h-top-bottom))
        z = self._zone
        if w < 620:
            height = min(164., z.height()*.38)
            self._grid = QRectF(0, top, w, height)
            self._panel = z.adjusted(0, height, 0, 0)
        else:
            split = round(w*.575)
            self._grid = QRectF(0, top, split, z.height())
            self._panel = z.adjusted(split, 0, 0, 0)
        self._compact = self._grid.height() < 254
        self._detail = self._panel.adjusted(12, 38, -12, -80 if self._panel.height() > 260 else -42)
        if self._detail.height() < 2:
            self._detail.setHeight(2)
        self._tiles, self._planes, self._rows = {}, [], []
        self._full = None
        g = self._grid
        items = self._visible()
        cols = self._columns if self._mode == "intraoral" else 2
        rows = 2
        stride = (g.width()-16)/cols
        height = (g.height()-8)/rows
        for row in range(rows):
            y = g.top()+4+row*height
            group = items[row*cols:(row+1)*cols]
            if not group:
                break
            pos = QRectF(g.x()+12, y, g.width()-24, 26)
            if not self._compact:
                self._rows.append((pos, group))
            gap = 2 if self._compact else 30
            for j, film in enumerate(group):
                tile = QRectF(g.x()+10+j*stride, y+gap, stride-4, max(2, height-gap-8))
                area = tile.adjusted(2, 2, -2, -2 if self._compact else -25)
                self._tiles[film.key] = (film, tile, area)
                if film.frame and area.height() > 1:
                    scale = self._zooms.get(film.key, 1.)
                    self._planes.append((film, area, _transform(film, area, scale, QPointF()), False))
        film = self.current
        if film and film.frame:
            self._full = _transform(film, self._detail, self._zooms[film.key], self._pan)
            self._planes.append((film, self._detail, self._full, True))

    def _window(self, film):
        if film.key not in self._windows:
            f = film.frame
            self._windows[film.key] = default_window(f) if f.pixels.ndim == 2 else (128., 256.)
        return self._windows[film.key]

    def _layer(self):
        self._layout()
        w, h = max(1, self.width()), max(1, self.height())
        parts = []
        for film, rect, t, detail in self._planes:
            f = film.frame
            region = (rect.left()/w, rect.top()/h, rect.right()/w, rect.bottom()/h)
            layer = Plane(f, *plane_window(*self._window(film)), f.photometric == "MONOCHROME1",
                          True, *_uv(t, rect, f.pixels.shape), background="medical.image")
            parts.append(((f.ref, detail), region, layer))
        return PlaneGrid(tuple(parts))

    def _paint(self, p):
        self._layout()
        p.fillRect(QRectF(self.rect()), ink("medical.bar"))
        active = OrderedDict()
        for film, rect, t, _ in self._planes:
            f = film.frame
            obj = self._images.get(f.ref) or active.get(f.ref)
            if obj is None:
                obj = frame_image(f, window=self._window(film))
            active[f.ref] = obj
            with clipped(p, rect):
                p.fillRect(rect, ink("medical.image"))
                p.setTransform(t)
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.drawImage(QPointF(-.5, -.5), obj)
        self._images = active
        self._overlay(p)

    def _overlay(self, p):
        self._buttons.clear()
        self._controls(p)
        g = self._grid
        p.fillRect(QRectF(g.right(), g.top(), 1, g.height()), ink("medical.grid"))
        if not self._films:
            label(p, self._zone, self._text("filmEmpty"), "medical.caption", "md")
            return
        for rect, group in self._rows:
            same = {film.arch for film in group}
            key = ("filmUpper" if same == {"upper"} else "filmLower" if same == {"lower"}
                   else "filmPan" if self._mode == "panoramic" else "filmGroup")
            label(p, rect, self._text(key), "medical.bright", "sm", align=_LEFT, weight="semibold")
            if self._mode == "intraoral" and rect.width() >= 300:
                for item, align in ((group[0], _LEFT), (group[-1], _RIGHT)):
                    if item.side in ("left", "right"):
                        label(p, rect.adjusted(78, 0, 0, 0), self._text("film"+item.side.title()),
                              "medical.caption", "xs", align=align)
        for key, (film, tile, area) in self._tiles.items():
            active = key == self._current
            over = self._drop == key
            role = "medical.mint" if active else "medical.bright" if over else "medical.grid"
            p.setBrush(Qt.NoBrush)
            p.setPen(pen(role, 1.6 if active or over else 1.))
            p.drawRoundedRect(tile, 4, 4)
            if not film.frame:
                label(p, area, self._text("filmMissing"), "medical.caption", "xs")
            if not self._compact:
                band = QRectF(tile.x()+2, tile.bottom()-24, tile.width()-4, 22)
                p.fillRect(band, ink("medical.selected" if active else "medical.scope"))
                w = min(46, band.width()*.31)
                label(p, band.adjusted(4, 0, w-band.width(), 0), film.key,
                      role if active else "medical.caption", "xs", align=_LEFT, weight="semibold")
                label(p, band.adjusted(w, 0, -4, 0), " ".join(film.teeth) or film.title,
                      "medical.bright", "xs", align=_RIGHT)
            else:
                box(p, QRectF(tile.x()+2, tile.y()+2, min(30, tile.width()-4), 19), "medical.scope", alpha=.82)
                label(p, QRectF(tile.x()+2, tile.y()+2, min(30, tile.width()-4), 19),
                      film.key, "medical.mint" if active else "medical.bright", "xs")
        if self.current:
            self._draw_detail(p)

    def _draw_detail(self, p):
        r, d, f = self._panel, self._detail, self.current
        area = QRectF(d.x(), r.y()+4, d.width(), 30)
        label(p, area.adjusted(0, 0, -area.width()*.64, 0), self._text("filmSlot", slot=f.key),
              "medical.bright", "md", align=_LEFT, weight="semibold")
        if self._tooth:
            badge = QRectF(area.x()+area.width()*.35, area.y()+4, min(96., area.width()*.30), 22)
            box(p, badge, "medical.selected")
            label(p, badge, self._text("filmSelected", code=self._tooth), "medical.mint", "xs")
        desc = self._text("film"+f.side.title()) if f.side else f.title
        label(p, area.adjusted(area.width()*.67, 0, 0, 0), desc, "medical.caption", "xs", align=_RIGHT)
        if f.frame is None:
            label(p, d, self._text("filmMissing"), "medical.amber")
            return
        if self._region is not None:
            rect = QRectF(*f.regions[self._region])
            for other, band, tr, full in self._planes:
                if not full and other.key == f.key:
                    p.setPen(pen("medical.mint", 1.5))
                    p.setBrush(Qt.NoBrush)
                    with clipped(p, band):
                        p.drawRect(tr.mapRect(rect))
        with clipped(p, d):
            self._draw_marks(p, f)
        h, w = f.frame.pixels.shape[:2]
        y = d.bottom()+4
        if r.height() > 260:
            line = QRectF(d.x(), y, d.width(), 28)
            label(p, line.adjusted(0, 0, -line.width()*.46, 0), f"{w} × {h}  ·  {self._zooms[f.key]*100:.0f}%",
                  "medical.caption", "xs", align=_LEFT)
            value = self._text("filmPosition", angle=f.rotation, flip=self._text("filmMirror" if f.mirror else "filmNormal"))
            label(p, line.adjusted(line.width()*.54, 0, 0, 0), value, "medical.caption", "xs", align=_RIGHT)
            y += 31
        band = QRectF(d.x(), y, d.width(), 32)
        box(p, band, "medical.scope")
        color = "medical.mint" if f.calibrated else "medical.amber"
        note = "filmVerified" if f.calibrated else "filmLossy" if f.frame.dimensions.get("lossy") else "filmUnset"
        p.setBrush(ink(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(band.x()+9, y+13, 6, 6))
        label(p, band.adjusted(22, 0, -4, 0), self._text(note), color, "xs", align=_LEFT)

    def _draw_marks(self, p, film):
        d, t = self._detail, self._full
        if self._regions:
            for index, rect in enumerate(film.regions):
                area = QRectF(*rect)
                p.setBrush(Qt.NoBrush)
                p.setPen(pen("medical.mint" if index == self._region else "medical.caption",
                             2 if index == self._region else 1))
                p.drawRect(t.mapRect(area))
        if self._measure is not None:
            a, b = (t.map(QPointF(*pos)) for pos in self._measure)
            value, unit, _ = film.distance(*self._measure)
            p.setPen(pen("medical.cyan", 1.6))
            p.drawLine(a, b)
            p.setBrush(ink("medical.image"))
            for pt in (a, b):
                p.drawEllipse(QRectF(pt.x()-4, pt.y()-4, 8, 8))
            tag = QRectF(0, 0, 108, 23)
            tag.moveCenter((a+b)*.5+QPointF(0, -18))
            box(p, tag, "medical.scope")
            label(p, tag, f"{value:.4g} {unit}", "medical.cyan", "sm")
        if d.width() >= 220 and d.height() >= 110:
            inv = t.inverted()[0]
            delta = inv.map(QPointF(1, 0))-inv.map(QPointF())
            length = hypot(*delta.toTuple())
            if film.calibrated:
                sx, sy = spacing(film.frame.geometry)
                length = hypot(sx*delta.x(), sy*delta.y())
            unit = "mm" if film.calibrated else self._text("pixelUnit")
            value, width = ruler_size(length, min(86., d.width()*.18))
            end = d.bottomRight()-QPointF(12, 12)
            start = end-QPointF(width, 0)
            bg = max(64., width)
            box(p, QRectF(end.x()-bg-6, end.y()-28, bg+12, 34), "medical.image", alpha=.78)
            label(p, QRectF(end.x()-bg, end.y()-24, bg, 19), f"{value:g} {unit}",
                  "medical.bright", "xs", align=_RIGHT)
            p.setPen(pen("medical.bright", 1.4))
            p.drawLine(start, end)
            for pt in (start, end):
                p.drawLine(pt, pt-QPointF(0, 6))

    def _controls(self, p):
        t = self._text
        w = self.width()
        top, bottom = self._zone.top(), self._zone.bottom()
        p.fillRect(QRectF(0, 0, w, top), ink("bg.base"))
        p.fillRect(QRectF(0, bottom, w, max(0, self.height()-bottom)), ink("bg.base"))
        short = w < 780
        y = 8
        modes = tuple(dict.fromkeys(f.mode for f in self._films.values()))
        options = [("intraoral", t("filmMode")), ("panoramic", t("filmPan"))]
        if w < 460:
            self._button(p, QRectF(8, y, 84, 28), "mode", dict(options)[self._mode], arrow=True)
            self._button(p, QRectF(98, y, 72, 28), "columns", f"{self._columns} × 2", arrow=True)
            x = 176
        else:
            x = 10
            for key, name in options:
                if not modes or key in modes:
                    self._button(p, QRectF(x, y, 82, 28), key, name, self._mode == key, compact=True)
                    x += 84
            if self._mode == "intraoral":
                x += 10
                for cols in (2, 4):
                    self._button(p, QRectF(x, y, 60, 28), ("grid", cols), f"{cols} × 2",
                                 self._columns == cols, compact=True)
                    x += 62
            x += 8
        self._button(p, QRectF(x, y, min(94, w-x-8), 28), "sync", t("filmSync"), self._sync, solid=True)
        if short:
            x, y = 8, 46
        else:
            x = max(x+102, w-396)
        step = min(100., (w-x-6)/4)
        for i, (key, text) in enumerate((("tool", "filmDistance" if self._tool == "measure" else
                                        "filmArea" if self._tool == "region" else "filmPanTool"),
                                       ("rotate", "filmRotate"), ("mirror", "filmFlip"), ("fit", "filmFit"))):
            self._button(p, QRectF(x+i*step, y, step-4, 28), key, t(text), arrow=key == "tool")
        if not self._films:
            return
        y = bottom+8
        count = len(self._keys)
        a = self._page*self._per_page
        caption = t("filmRange", start=f"{a+1:02}", end=f"{min(count, a+self._per_page):02}", count=count)
        span = min(145., w*.42)
        label(p, QRectF(10, y, span-12, 28), caption, "medical.ink", "sm", align=_LEFT)
        pages = self.page_count
        x = span
        steps = min(72, max(40, ((w*.58 if w >= 730 else w)-span-86)/2))
        self._button(p, QRectF(x, y, steps, 28), "prev", t("filmPrev") if steps >= 62 else "‹")
        x += steps+5
        if pages <= 4 and (w >= 870 or 490 <= w < 730):
            for i in range(pages):
                self._button(p, QRectF(x, y, 33, 28), ("page", i), str(i+1), self._page == i, compact=True)
                x += 35
        else:
            self._button(p, QRectF(x, y, 64, 28), "page", f"{self._page+1}/{pages}", arrow=True)
            x += 69
        self._button(p, QRectF(x, y, steps, 28), "next", t("filmNext") if steps >= 62 else "›")
        if self.current and self.current.teeth:
            x = max(x+steps+10, int(w*.58)) if w >= 730 else 10
            y = bottom+8 if w >= 730 else bottom+41
            label(p, QRectF(x, y, 78, 26), t("filmLinks"), "medical.muted", "sm", align=_LEFT)
            x += 84
            if len(self.current.teeth)*36 > w-x-10:
                self._button(p, QRectF(x, y, min(112, w-x-8), 26),
                             "teeth", self._tooth or t("filmLinks"), arrow=True)
            else:
                for code in self.current.teeth:
                    self._button(p, QRectF(x, y, 32, 26), ("tooth", code), code, code == self._tooth,
                                 solid=True, compact=True)
                    x += 36
