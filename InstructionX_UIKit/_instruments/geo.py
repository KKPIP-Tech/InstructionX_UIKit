# -*- coding: utf-8 -*-
"""仪表使用的地理坐标显示与局部相对位置。不参与导航决策。"""

from math import atan2, cos, hypot, radians, sin


def coordinates(view, point, style):
    """先按显示精度取整再拆分整数度和分，避免 60 分未进位。"""
    def one(a, lat):
        direction = ("north" if a >= 0 else "south") if lat else ("east" if a >= 0 else "west")
        unit = view._text("unit.deg", "°")
        if style == "dm":
            degree, tenth = divmod(round(abs(a)*600), 600)
            number = f"{degree:0{2 if lat else 3}d}"+unit+f"{tenth/10:04.1f}′"
        else:
            number = f"{abs(a):.5f}"+unit
        return number+view._text(direction)
    return one(point[0], True), one(point[1], False)


def east_north(origin, point):
    """球面等距方位坐标，单位米。跨日期变更线取最短方向。"""
    a, b = radians(origin[0]), radians(point[0])
    lon = radians((point[1]-origin[1]+180)%360-180)
    east = cos(b)*sin(lon)
    north = cos(a)*sin(b)-sin(a)*cos(b)*cos(lon)
    norm = hypot(east, north)
    dot = sin(a)*sin(b)+cos(a)*cos(b)*cos(lon)
    if norm < 1.e-13:
        return (0., 0.) if dot > 0 else None
    scale = 6371008.8*atan2(norm, dot)/norm
    return east*scale, north*scale
