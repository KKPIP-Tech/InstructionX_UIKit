# -*- coding: utf-8 -*-
"""航空图上的规则纬经网格。首行为最北侧，首列为最西侧。"""

from __future__ import annotations

from math import hypot

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QTransform

from ..theme import T
from .channels import member, sequence
from .drawing import delta, ink, pen
from .layers import DataLayer


class GeoGrid:
    """网格像元使用左闭右开边界，绘制和反查均通过同一个仿射变换。"""

    def __init__(self, bounds, cells, coverage, now, *, integer):
        import numpy as np
        self.values = np.asarray(cells)
        valid = np.asarray(coverage)
        if (self.values.ndim != 2 or self.values.dtype.kind not in ("iu" if integer else "iuf")
                or self.values.shape != valid.shape or valid.dtype.kind!="b"
                or self.values.size==0 or max(self.values.shape)>32767):
            raise ValueError("数值网格和覆盖掩码须为同形的非空二维矩阵")
        points = [member(pt,"point",now,trusted=True)[0] if getattr(pt,"reference","") in ("","WGS84") else None
                  for pt in sequence(bounds)]
        if len(points) not in (2,4) or None in points:
            raise ValueError("网格范围须为两个对角或四个角点")
        lat = [pt[0] for pt in points]
        lon = [delta(pt[1], points[0][1]) for pt in points]
        north,south = max(lat),min(lat)
        west,east = min(lon),max(lon)
        if north==south or east==west or east-west>=180 or len(points)==4 and (
                set(zip(lat,lon)) != {(y,x) for y in (north,south) for x in (west,east)}):
            raise ValueError("范围须为非退化的经纬矩形")
        self.corners = tuple((y,delta(points[0][1]+x,0)) for y,x in
                             ((north,west),(north,east),(south,east),(south,west)))
        self.valid = valid & np.isfinite(self.values)
        if integer:
            self.valid &= self.values>=0
        self.rows, self.cols = self.values.shape
        self.has_any = bool(self.valid.any())
        self.partial = not bool(self.valid.all())

    def transform(self, host):
        t = host.map_transform()
        if t is None or t.projection != "Equirectangular":
            return None
        a,b,_,d = [host._screen(pt) for pt in self.corners]
        if a is None or b is None or d is None:
            return None
        vx,vy = (b-a)/self.cols, (d-a)/self.rows
        if hypot(vx.x(),vx.y())*self.cols*t.meters_per_pixel > 20_037_510:
            return None
        matrix = QTransform(vx.x(),vx.y(),vy.x(),vy.y(),a.x(),a.y())
        return matrix if matrix.isInvertible() else None

    def value(self, row, col):
        if self.valid[row,col]:
            return self.values[row,col].item()

    def index(self, host, pt):
        matrix = self.transform(host)
        if matrix is not None and host.position_at(pt) is not None:
            local = matrix.inverted()[0].map(pt)
            if 0<=local.x()<self.cols and 0<=local.y()<self.rows:
                return int(local.y()),int(local.x())

    def draw(self, host, p, levels, roles, opacity):
        """按源像元边界精确放置，未覆盖处的条纹按设备像素绘制。"""
        import numpy as np
        matrix = self.transform(host)
        if matrix is None:
            return
        colors = np.array([0 if not role else ink(role,opacity).rgba() for role in roles],np.uint32)
        pixels = colors[levels]
        pixels[~self.valid] = ink("instrument.uncovered",.22).rgba()
        image = QImage(pixels.data,self.cols,self.rows,pixels.strides[0],QImage.Format_ARGB32)
        p.save()
        p.setRenderHint(p.RenderHint.SmoothPixmapTransform,False)
        p.setTransform(matrix,True)
        p.drawImage(QPointF(),image)
        p.restore()
        if self.partial:
            self._hatch(p,host,matrix)

    def _hatch(self,p,host,matrix):
        import numpy as np
        # 只在实际屏幕像素反查覆盖，无需为每个缺测地理单元创建路径。
        dpr = host.devicePixelRatioF()
        box = host._face()
        w,h = round(box.width()*dpr), round(box.height()*dpr)
        if w<1 or h<1:
            return
        inv = matrix.inverted()[0]
        x = (np.arange(w)+.5)/dpr+box.x()
        pigment = ink("instrument.uncovered",.9).rgba()
        for first in range(0,h,96):
            y = ((np.arange(first,min(h,first+96))+.5)/dpr+box.y())[:,None]
            col = x*inv.m11()+y*inv.m21()+inv.dx()
            row = x*inv.m12()+y*inv.m22()+inv.dy()
            mask = (row>=0)&(col>=0)&(row<self.rows)&(col<self.cols)&((x+y)%9<1.5)
            pixels = np.zeros(mask.shape,np.uint32)
            pixels[mask] = (~self.valid[row[mask].astype(int),col[mask].astype(int)])*np.uint32(pigment)
            tile = QImage(pixels.data,w,len(y),pixels.strides[0],QImage.Format_ARGB32)
            tile.setDevicePixelRatio(dpr)
            p.drawImage(QPointF(box.left(),box.top()+first/dpr),tile)


class MapGridLayer(DataLayer):
    """配准检查和部分覆盖状态共用。网格不可用不改变宿主航段或定位。"""

    _hosts = ("R24",)
    _base_layer = True
    _channel = ""
    _time_aligned = False

    def __init__(self):
        self._grid = None
        self._grid_state = "missing"
        super().__init__()

    def _changed(self):
        self._load_grid(self._channels)

    def _load_grid(self, channels):
        self._grid = None
        for key in ("bounds",self._channel,"covered"):
            if channels.states[key]!="valid":
                self._grid_state = channels.states[key]
                return
        if channels.readings["bounds"].reference not in ("","WGS84"):
            self._grid_state = "ref_mismatch"
            return
        try:
            self._grid = GeoGrid(channels.value("bounds"),channels.value(self._channel),
                                 channels.value("covered"),self._now(),integer=self._channel=="bins")
        except (ValueError, TypeError, OverflowError):
            self._grid_state = "invalid"
            return
        self._grid_state = ("uncovered" if not self._grid.has_any else
                            "map_partial" if self._grid.partial else "map_ok")

    def _problem(self):
        host = self._host()
        if host is None or not host.map_transform():
            return "no_surface" if host is None else host.surface_status()
        if self._grid is None:
            return self._grid_state
        if self._time_aligned:
            stamp = host.view_state().meta.sampled_at
            received = self.data().meta.sampled_at
            if stamp or received:
                if not stamp or not received or (
                        abs((stamp-received).total_seconds())*1000>host.config()["max_skew_ms"]):
                    return "time_skew"
        if self._grid.transform(host) is None:
            return "projection_mismatch"
        return None

    def _badge(self):
        host = self._host()
        width = min(354,host.width()-80)
        rows = [v for v in host.layers() if getattr(v,"_paint_status",None)
                and (v._visible or getattr(v,"_always_summarize",False))]
        i = rows.index(self) if self in rows else 0
        y = 40+sum(item._status_height() if hasattr(item,"_status_height")
                   else host._hit_size() for item in rows[:i])
        return QRectF(host.width()-width-6, y, width,host._hit_size()-2)

    def _legend(self, width, height):
        host = self._host()
        width = min(width,host.width()-16)
        bottom = host._face().bottom()-4
        for item in host.layers():
            if item is self:
                break
            if isinstance(item,MapGridLayer) and item.is_visible():
                bottom -= item._legend_height+4
        return QRectF(host.width()-width-8, bottom-height,width,height)

    _legend_height = 26

    def _draw_badge(self,p,box):
        p.setPen(pen("border"))
        p.setBrush(ink("bg.elevated",.96))
        p.drawRoundedRect(box,T("radius.sm"),T("radius.sm"))
