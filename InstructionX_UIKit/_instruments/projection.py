# -*- coding: utf-8 -*-
"""当前底图的配准快照。所有坐标均为 WGS 84 经纬度或图面内的 Qt 逻辑像素。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from math import asinh, atan, cos, degrees, radians, sin, sinh, tan

from PySide6.QtCore import QPointF

from .channels import finite, matches
from .drawing import delta
from .model import freeze


@dataclass(frozen=True, slots=True)
class MapTransform:
    """不可变的外部底图配准参数。图源按同一参数绘制图面，控件用它对齐叠层与命中。"""

    surface_id: str
    center: tuple[float, float]
    size: tuple[int, int]
    meters_per_pixel: float
    bearing: float
    projection: str
    datum: str = "WGS84"
    status: str = "ok"
    cycle: str = ""
    sampled_at: datetime | None = None
    features: tuple = ()
    coverage: tuple = ()
    revision: int | None = None

    def __post_init__(self):
        for field in ("center","size","features","coverage"):
            object.__setattr__(self, field, freeze(getattr(self, field)))
        if (not matches("point", self.center) or abs(self.center[0]) >= 89.99
                or not isinstance(self.size,tuple) or len(self.size) != 2
                or any(type(v) is not int or v <= 0 for v in self.size)
                or not finite(self.meters_per_pixel) or not .000001 <= self.meters_per_pixel <= 1e8
                or not finite(self.bearing) or not isinstance(self.features,tuple)
                or self.revision is not None and (type(self.revision) is not int or self.revision < 0)
                or not isinstance(self.coverage,tuple)
                or self.coverage and (len(self.coverage) < 3 or
                                      not all(matches("point",v) for v in self.coverage))
                or not all(isinstance(getattr(self,k),str)
                           for k in ("surface_id","projection","datum","status","cycle"))
                or self.sampled_at is not None and not matches("datetime",self.sampled_at)):
            raise ValueError("底图中心、采样时刻、朝向、像素尺度或尺寸不合法")

    @classmethod
    def from_request(cls, state, **changes):
        """沿用请求的视野，图源可补充状态、实际时刻、版本和可拾取对象。"""
        transform = cls(**{k:state[k] for k in ("surface_id","center","size","meters_per_pixel",
                                                "bearing","projection","datum","cycle","sampled_at")})
        if "revision" in state:
            transform = replace(transform, revision=state["revision"])
        return replace(transform, **changes) if changes else transform

    def to_pixel(self, point) -> QPointF | None:
        """地理位置到图面坐标，跨日期线取近侧。非法地理位置和不支持的投影返回空。"""
        if not matches("point", point) or self.datum != "WGS84":
            return None
        lat, lon = self.center
        # 局部等距圆柱或以中心纬度为标尺的球面墨卡托。
        f = 6378137./self.meters_per_pixel
        c = cos(radians(lat))
        x = radians(delta(point[1],lon))*f*c
        if self.projection == "Mercator":
            if abs(point[0]) >= 89.99:
                return None
            y = (asinh(tan(radians(lat))) - asinh(tan(radians(point[0]))))*c*f
        elif self.projection == "Equirectangular":
            y = radians(lat-point[0])*f
        else:
            return None
        a = radians(self.bearing%360)
        return QPointF(self.size[0]/2+x*cos(a)+y*sin(a), self.size[1]/2+y*cos(a)-x*sin(a))

    def to_geo(self, point: QPointF) -> tuple | None:
        """图面坐标到纬经度。超出投影定义域时不生成地理位置。"""
        if not finite(point.x()) or not finite(point.y()) or self.datum != "WGS84":
            return None
        x = point.x()-self.size[0]/2
        y = point.y()-self.size[1]/2
        lat, lon = self.center
        c = cos(radians(lat))
        f = self.meters_per_pixel/6378137.
        a = radians(self.bearing%360)
        east = (x*cos(a)-y*sin(a))*f/c
        north = -(y*cos(a)+x*sin(a))*f
        if self.projection == "Mercator":
            v = asinh(tan(radians(lat)))+north/c
            if abs(v) > 10:
                return None
            new_lat = degrees(atan(sinh(v)))
        elif self.projection == "Equirectangular":
            new_lat = lat+degrees(north)
        else:
            return None
        if abs(east)>3.141592654 or abs(new_lat)>=89.99:
            return None
        return new_lat, delta(lon+degrees(east),0)
