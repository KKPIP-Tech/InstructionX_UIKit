# -*- coding: utf-8 -*-
"""Demo 独立的离线图源。示意轮廓不作导航使用。"""

from inspect import getsource
from pprint import pformat

from PySide6.QtCore import QObject, Signal

from .bay import bay_regions


class BayProvider(QObject):
    """美国人口普查局 2022 年加州统计区局部外环，非导航图。"""

    # 底图只依赖局部数据和视口，船位、航段等实时读数由上层仪表绘制。
    static_map = True
    ready = Signal(int, object, object)
    _indexed = None
    _center = 37.75, -122.4

    @classmethod
    def _outlines(cls):
        """只为固定的湾区示例保存两种投影的原点相对坐标。"""
        from math import asinh, radians, tan
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPolygonF

        if cls._indexed is None:
            lat, lon = cls._center
            north = asinh(tan(radians(lat)))
            items = {"Mercator": [], "Equirectangular": []}
            for name, rings in bay_regions().items():
                for j, ring in enumerate(rings):
                    points = tuple((radians(x-lon), y) for y, x in ring)
                    for projection in items:
                        if projection == "Mercator":
                            outline = QPolygonF([QPointF(x, north-asinh(tan(radians(y)))) for x, y in points])
                        else:
                            outline = QPolygonF([QPointF(x, radians(lat-y)) for x, y in points])
                        items[projection].append((name, j, outline, outline.boundingRect()))
            cls._indexed = items
        return cls._indexed

    @classmethod
    def _project(cls, tile):
        """视口内只改变尺度、旋转和中心，保持原始轮廓的所有采样点。"""
        from math import cos, radians, sin
        from PySide6.QtGui import QTransform

        center = tile.to_pixel(cls._center)
        scale = 6378137./tile.meters_per_pixel
        x_scale = scale*cos(radians(tile.center[0]))
        y_scale = x_scale if tile.projection == "Mercator" else scale
        angle = radians(tile.bearing % 360)
        c, s = cos(angle), sin(angle)
        return QTransform(x_scale*c, -x_scale*s, y_scale*s, y_scale*c, center.x(), center.y())

    def cancel(self, revision):
        """示例请求同步完成，没有后台作业。"""

    def request(self, state, revision):
        from PySide6.QtCore import QPointF, QRectF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
        from InstructionX_UIKit.components import MapTransform
        from InstructionX_UIKit.theme import T
        from InstructionX_UIKit.tokens import TokenState

        w,h = state["size"]
        dpr = state["dpr"]
        tile = MapTransform.from_request(state)
        extent = ((37.04,-123.2),(38.55,-123.2),(38.55,-121.55),(37.04,-121.55))
        footprint = QPolygonF([tile.to_pixel(point) for point in extent])
        region = QRectF(0,0,w,h)
        status = "ok"
        if not footprint.boundingRect().intersects(region):
            status = "uncovered"
        elif not all(footprint.containsPoint(pt,Qt.OddEvenFill) for pt in
                     (region.topLeft(),region.bottomLeft(),region.topRight(),region.bottomRight())):
            status = "partial"
        if state["surface_id"] == "empty":
            status = "uncovered"
        if state["surface_id"] == "denied":
            status = "no_license"
        if state["surface_id"] == "expired":
            status = "stale"
        if status == "ok" and "scale" in state and state["scale"] < 500000:
            status = "overscale"
        tile = MapTransform.from_request(state, status=status, coverage=extent)
        if status in ("uncovered","no_license","stale"):
            self.ready.emit(revision,None,tile)
            return
        image = QImage(round(w*dpr),round(h*dpr),QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(dpr)
        image.fill(QColor(T("color.instrument.scope")))
        with QPainter(image) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(T("color.border.strong")), .8))
            p.setBrush(QColor(T("color.bg.base")))
            names = []
            transform = self._project(tile)
            for name, j, ring, limits in self._outlines()[tile.projection]:
                if not transform.mapRect(limits).intersects(region):
                    continue
                poly = transform.map(ring)
                bounds = poly.boundingRect()
                if not bounds.intersects(region):
                    continue
                p.drawPolygon(poly)
                if j==0 and min(bounds.width(),bounds.height())>48 and len(name)<=12:
                    names.append((bounds.center(),name))
            p.setFont(TokenState.instance().font("sm","regular"))
            p.setPen(QColor(T("color.text.secondary")))
            drawn = []
            for point, name in names:
                box = QRectF(point-QPointF(48,11),point+QPointF(48,11))
                if region.contains(box) and not any(other.intersects(box) for other in drawn):
                    p.drawText(box,Qt.AlignCenter,name)
                    drawn.append(box)
            tag = QRectF(8,h-28,206,22)
            p.fillRect(tag,QColor(T("color.bg.elevated")))
            p.drawText(tag,Qt.AlignCenter,"U.S. Census 2022  ·  示意图")
        self.ready.emit(revision,image,tile)


def provider_source():
    """内联同一份裁剪数据。仅在复制时序列化，不读取图源网络。"""
    source = "from PySide6.QtCore import QObject, Signal\n\n\n"
    source += getsource(BayProvider)
    source += "\n\n# U.S. Census Bureau, 2022 California county subdivisions, CC0 1.0\n"
    source += "# https://github.com/uscensusbureau/citysdk/blob/master/v2/GeoJSON/500k/2022/06/county-subdivision.json\n"
    source += "# 旧金山湾局部统计区简化外轮廓，用于离线示意，不能用于导航。\n"
    source += "_BAY = " + pformat(dict(bay_regions()), width=108, compact=True)
    return source + "\n\n\ndef bay_regions():\n    return _BAY"
