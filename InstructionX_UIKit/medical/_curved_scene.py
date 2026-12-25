# -*- coding: utf-8 -*-
"""曲面重建的原切面路径、展开截面和横断面阵列。"""

from math import ceil

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ._mpr_scene import compass
from ._render.controls import box
from ._render.curved import CurvedScene, Strip, axial, plane
from ._render.sampling import draw_scene
from ._render.view import clipped, ink, label, pen
from ._wave_scene import line


_BRIGHT = "medical.bright"
_DIM = "medical.caption"
_HOT = "medical.amber"
_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter


def fit(rect, ratio):
    w = min(rect.width(), rect.height()*ratio)
    r = QRectF(0, 0, w, w/ratio)
    r.moveCenter(rect.center())
    return r


class ArchScene:
    def _layer(self):
        if not self._grid or self.width() < 150 or self.height() < 216:
            return None
        if self._scene and self._drawn == self._version:
            return self._scene
        w, h = self.width(), self.height()
        self._split = round(w*(.46 if self._mode == "edit" else .36))
        left = self._split
        right = w-left
        bar = 44
        bottom = h-bar
        self._middle = bar+round((bottom-bar)*(.42 if self._mode == "sections" else .52))
        mid = self._middle
        pad = 12 if w >= 600 else 6
        path = self._path
        view = axial(self._grid, QRectF(0,bar+32,left,bottom-bar-60), path)
        rect = QRectF(left+pad,bar+32,right-pad*2,mid-bar-56)
        if rect.height() < 4:
            return None
        strip = Strip(fit(rect, path.length/self._height), self._grid, path,
                      self._height, self._projection, *self._sampling)
        parts = [strip, view]
        count = self._visible
        begin = min(max(0, self._selected-count//2), len(self._fractions)-count)
        ratio = self._span/self._height
        cols = min(count, max(1, int((right-pad)/(52 if w > 540 else 32))))
        rows = ceil(count/cols)
        cols = ceil(count/rows)
        dw, dh = (right-pad)/cols, (bottom-mid-32)/rows
        if dw < pad+2 or dh < 26:
            return None
        for j in range(count):
            i = j+begin
            center, normal = path.sample(self._fractions[i]*path.length)
            frame = QRectF(left+pad+(j%cols)*dw, mid+30+(j//cols)*dh, dw-pad, dh-24)
            part = plane(i, self._grid, fit(frame,ratio), center,
                         normal*self._span, -path.up*self._height)
            parts.append(part)
        invert = self._invert != (self.volume.dimensions.get("photometric") == "MONOCHROME1")
        self._scene = CurvedScene(self.volume, tuple(parts), (w,h), self._center,
                                  self._width, self._linear, invert)
        self._track = QRectF(90 if w > 620 else 14, h-23, max(20,w-90-342 if w > 620 else w-200), 2)
        self._drawn = self._version
        return self._scene

    def _paint(self, p):
        p.fillRect(QRectF(self.rect()), ink("medical.image"))
        scene = self._layer()
        if scene:
            draw_scene(p, scene, self.devicePixelRatioF())
        self._overlay(p)

    def _overlay(self, p):
        self._buttons.clear()
        scene = self._layer()
        if not scene:
            key = "archBlocked" if self._fault else "archSmall" if self._grid else "emptyVolume"
            p.fillRect(QRectF(self.rect()), ink("medical.image"))
            label(p, QRectF(self.rect()), self._text(key), _DIM)
            return
        strip, original, *sections = scene.parts
        w,h = self.width(), self.height()
        x, y = self._split, self._middle
        p.setPen(pen("medical.grid"))
        line(p,x,44,x,h-44)
        line(p,x,y,w,y)
        self._bar(p)
        label(p, QRectF(12,46,x-20,28), self._text("archRoute"), _BRIGHT, "md",
              align=_LEFT, weight="semibold")
        if x > 190:
            idx = self._grid.index(self._path.points[0])
            if np.ptp(self._grid.index(self._path.points)[:, 2]) < 1.e-6:
                label(p, QRectF(x-96,46,84,28), self._text("archSlice", value=round(idx[2])+1), _DIM, "sm", align=_RIGHT)
        label(p, QRectF(x+12,46,w-x-130,28), self._text("archUnfold"), _BRIGHT, "md",
              align=_LEFT, weight="semibold")
        label(p, QRectF(w-124,46,112,28), self._text("archNumber", value=self._number()), _HOT, "sm",
              align=_RIGHT, weight="semibold")
        label(p, QRectF(x+12,y,w-x-18,28), self._text("archNeighbors"), _BRIGHT, "md",
              align=_LEFT, weight="semibold")
        self._original(p, original)
        self._unfold(p, strip)
        for part in sections:
            active = part.name == self._selected
            r = part.rect
            box(p,r.adjusted(-1,-1,1,1),None,_HOT if active else "medical.grid",3)
            if active:
                box(p, QRectF(r.left()-1,r.bottom()+1,r.width()+2,18),"medical.scope",radius=2)
            pos = f"{part.name+1:02}"
            label(p, QRectF(r.left(),r.bottom()+1,r.width(),18),
                  self._text("archLabel", value=pos) if r.width() > 66 else pos,
                  _HOT if active else _DIM, "xs", weight="semibold" if active else "regular")
            if active and (self._offset or self._height_at):
                at = part.screen(self._path.world(self._fractions[part.name]*self._path.length,
                                                  self._height_at, self._offset))
                p.setPen(pen(_HOT,1.5))
                p.drawEllipse(QRectF(at.x()-3,at.y()-3,6,6))
        if self._fault or self._failure:
            area = QRectF(4,h-72,x-8,24)
            box(p, area, "medical.bar")
            label(p, area, self._text("archBlocked" if self._fault else "volumeSoftware"), _HOT, "sm")

    def _original(self, p, original):
        r = original.rect
        path = self._path
        with clipped(p,r):
            pts = QPolygonF([original.screen(a) for a in path.points])
            centers, normals = path.sample(self._fractions*path.length)
            for i in range(len(centers)):
                if i != self._selected and i % max(1,ceil(len(centers)/80)):
                    continue
                if i == self._selected:
                    center, n = path.sample(self._s)
                else:
                    center, n = centers[i], normals[i]
                half = n*self._span*.5
                p.setPen(pen(_HOT,2) if i == self._selected else pen("medical.cyan",1,opacity=.6))
                p.drawLine(original.screen(center-half),original.screen(center+half))
            p.setPen(pen("medical.image",3.6))
            p.drawPolyline(pts)
            p.setPen(pen("medical.mint",1.5))
            p.drawPolyline(pts)
            radius = 4 if len(pts) <= 40 else 1.5
            if self._mode == "edit" or len(pts) <= 40:
                for i, pos in enumerate(pts):
                    active = self._mode == "edit" and self._control == i
                    s = 5 if active else radius
                    p.setPen(pen(_HOT if active else "medical.mint",1.6))
                    p.setBrush(ink("medical.image"))
                    p.drawEllipse(QRectF(pos.x()-s,pos.y()-s,s*2,s*2))
                p.setBrush(Qt.NoBrush)
            letters, _ = compass(self._grid, original, self._text)
            if letters:
                label(p,QRectF(8,r.bottom()-24,28,20),letters[0],_DIM,"sm")
                label(p,QRectF(r.right()-36,r.bottom()-24,28,20),letters[1],_DIM,"sm")
        label(p,QRectF(4,r.bottom()+2,r.width()-8,22),
              self._text("archControls", count=len(path.points)),_DIM,"sm")

    def _unfold(self, p, strip):
        r = strip.rect
        gap = max(1,ceil(len(self._fractions)*24/r.width()))
        for i,t in enumerate(self._fractions):
            active = i == self._selected
            if not active and (i % gap or abs(self._fractions[self._selected]-t)*r.width() < 23):
                continue
            x = r.left()+r.width()*t
            if not active:
                p.setPen(pen(_DIM, .8, opacity=.42))
                line(p,x,r.top(),x,r.bottom())
            label(p,QRectF(x-12,r.bottom(),24,20),f"{i+1:02}",_HOT if active else _DIM,"xs")
        x = r.left()+r.width()*self._s/self._path.length
        p.setPen(pen(_HOT,1.8))
        line(p,x,r.top(),x,r.bottom())
        if self._height_at:
            y = r.center().y()-r.height()*self._height_at/self._height
            line(p,x-5,y,x+5,y)

    def _number(self):
        return f"{self._selected+1:02} / {len(self._fractions):02}"

    def _bar(self, p):
        w,h = self.width(), self.height()
        p.fillRect(QRectF(0,0,w,44), ink("bg.base"))
        p.fillRect(QRectF(0,h-44,w,44), ink("bg.base"))
        bw = min(100, (w-24)/4)
        start = w-bw*4-16
        if start > 106:
            label(p,QRectF(14,0,124,44),self._text("archTitle"),"medical.ink","lg",align=_LEFT,weight="semibold")
        if start > 180:
            label(p,QRectF(146,0,start-156,44),self._title,"medical.muted","sm",align=_LEFT)
        for i,(key,word) in enumerate((("edit","archEdit"),("unfold","archFlat"),("sections","archCuts"),
                                       ("reset","reset"))):
            self._button(p, QRectF(start+i*bw+(8 if i == 3 else 0),8,bw-(8 if i == 3 else 1),28),
                         key,self._text(word),self._mode == key, compact=i != 3)
        track = self._track
        if w > 620:
            label(p,QRectF(12,h-44,74,44),self._text("archPosition"),"medical.muted","sm",align=_LEFT)
            label(p,QRectF(w-252,h-44,128,44),self._text("archThickness",value=f"{self._thickness:g}",
                  unit=self.volume.geometry.unit),"medical.ink","sm")
        x = track.left()+track.width()*self._s/self._path.length
        p.setPen(pen("border.strong",3))
        line(p,track.left(),track.center().y(),track.right(),track.center().y())
        p.setPen(pen("primary",3))
        line(p,track.left(),track.center().y(),x,track.center().y())
        p.setPen(pen("primary",1.6))
        p.setBrush(ink("bg.base"))
        p.drawEllipse(QRectF(x-5,track.center().y()-5,10,10))
        p.setBrush(Qt.NoBrush)
        label(p,QRectF(track.right()+8,h-44,70,44),self._number(), "primary","sm",weight="semibold")
        self._button(p,QRectF(w-112,h-36,100,28),"locate",self._text("archLocate"),not self._fault,solid=True)
