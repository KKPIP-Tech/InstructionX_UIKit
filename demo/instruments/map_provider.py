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

    def _outlines(self):
        """局部轮廓的经纬度包围框，只与这份固定的示例数据同寿命。"""
        if self._indexed is None:
            items = []
            for name, rings in bay_regions().items():
                for j, ring in enumerate(rings):
                    lat, lon = zip(*ring)
                    south, north, west, east = min(lat), max(lat), min(lon), max(lon)
                    corners = ((south, west), (south, east), (north, east), (north, west))
                    items.append((name, j, ring, corners))
            self._indexed = tuple(items)
        return self._indexed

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
            for name, j, ring, corners in self._outlines():
                # 两种局部投影在湾区轴向单调。旋转后的四角包围框仍覆盖完整多边形。
                limits = QPolygonF([tile.to_pixel(point) for point in corners])
                if not limits.boundingRect().intersects(region):
                    continue
                poly = QPolygonF([tile.to_pixel(point) for point in ring])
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
