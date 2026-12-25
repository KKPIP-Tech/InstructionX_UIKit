# -*- coding: utf-8 -*-
"""合成关联原图、分割及源坐标图形，只用于查看。"""

from PySide6.QtCore import QRectF, Qt

from ._render.graphic import path

from ._render.controls import box
from ._render.view import clipped, ink, label, pen
from .image import ImageViewport
from .segmentation import SegmentationLayer


class ReportPreview(ImageViewport):
    def __init__(self, parent, backend):
        self.location = None
        self.hint = self.header = self.counter = self.measure = ""
        super().__init__(parent, backend=backend, controls=False)
        self.set_controls(False, captions=False)
        self.set_read_only(True)
        self.set_tool("pan")
        self.setMinimumSize(124, 102)
        self._mask = SegmentationLayer(self)
        self._mask.set_read_only(True)

    def display(self, location, measure):
        self.measure = measure
        if location is None:
            self.location = None
            self._mask.clear()
            self.clear()
            return
        old = self.location
        self.location = location
        if not old or location.mask is not old.mask:
            self._mask.clear()
        if self.frame is not location.frame:
            self.set_document(location.frame)
        if location.mask:
            if not old or location.mask is not old.mask:
                self._mask.set_document(location.mask, location.mapping())
            else:
                self._mask.set_mapping(location.mapping())
            for seg in location.mask.segments:
                self._mask.set_segment_visible(seg.number, location.segment in (None, seg.number))
        self._refresh()

    def _overlay(self, p):
        r = self.image_rect()
        if not self.frame:
            p.fillRect(r, ink("medical.image"))
            label(p, r.adjusted(10, 0, -10, 0), self.hint, "medical.caption", "sm")
            return
        super()._overlay(p)
        with clipped(p, r):
            if self.location and self.location.points:
                self._graphic(p)
            a = r.adjusted(12, 6, -12, 0)
            a.setHeight(22)
            b = QRectF(a.center().x(), a.y(), a.width()/2, 22)
            a.setWidth(a.width()/2)
            label(p, a, self.header, "medical.bright", "xs", align=Qt.AlignLeft | Qt.AlignVCenter)
            label(p, b, self.counter, "medical.caption", "xs", align=Qt.AlignRight | Qt.AlignVCenter)

    def _graphic(self, p):
        loc = self.location
        points = [self.image_to_view(*pt) for pt in loc.points]
        p.setPen(pen("medical.amber", 1.8))
        p.setBrush(Qt.NoBrush)
        if loc.graphic in ("POLYLINE", "CIRCLE", "ELLIPSE"):
            p.drawPolyline(path(loc.graphic, loc.points, self.image_to_view))
        p.setBrush(ink("medical.image"))
        for pos in points:
            p.drawEllipse(QRectF(pos.x()-3.5, pos.y()-3.5, 7, 7))
        if self.measure and len(self.measure) < 48:
            end = points[-1]
            width = min(158, self.width()-10, max(64, 10*len(self.measure)+12))
            r = QRectF(max(4, min(self.width()-width-4, end.x()+8)),
                       max(6, min(self.height()-29, end.y()-24)), width, 23)
            box(p, r, "medical.scope")
            label(p, r.adjusted(4, 0, -4, 0), self.measure, "medical.amber", "xs")
