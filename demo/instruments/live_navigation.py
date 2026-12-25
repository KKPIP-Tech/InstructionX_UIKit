# -*- coding: utf-8 -*-
"""导航示例的连续输入。轨迹仅在旧金山湾和 KSFO 的示例范围内变化。"""

from math import atan2, cos, degrees, hypot, sin

from InstructionX_UIKit._instruments.geo import destination, east_north

from .live_flight import engines, systems
from .motion import change, vessel


def _along(a, b, portion):
    return tuple(x+(y-x)*portion for x, y in zip(a, b))


def _direction(a, b):
    return degrees(atan2(*east_north(a, b))) % 360


def _air(base, t):
    points = base["flight_plan"]
    i = base["active_leg"]
    start, end = points[i], points[i+1]
    track = _direction(start, end)
    portion = (.31+t/42) % 1
    state = change(base, own=_along(start, end, portion), heading=round((track+8*sin(.55*t)) % 360, 1),
                   track=round(track, 1))
    return state, portion


def _reports(base, t):
    reports = []
    for i, row in enumerate(base["traffic"]):
        values = {}
        if row.get("bearing") is not None:
            values["bearing"] = round((row["bearing"]+16*sin(.44*t+i)) % 360, 1)
        if row.get("range") is not None:
            values["range"] = round(row["range"]*(1+.23*cos(.82*t+i)), 2)
        if row.get("relative_alt") is not None:
            altitude = round(row["relative_alt"]+200*sin(.34*t+i), -1)
            values.update(relative_alt=altitude, trend="up" if cos(.34*t+i) >= 0 else "down")
        reports.append(dict(row, **values))
    return change(base, traffic=reports)


def chart(code, base, t):
    if code == "R05":
        return change(base, distance=round(3.6+sin(.43*t), 2), bearing=round(42+21*sin(.47*t), 1),
                      age=int(t%5), tcpa=720-int(t%720))
    if code == "R06":
        return _reports(base, t)
    if code == "R09":
        altitude = round(6200+480*sin(.57*t))
        path = [round(v+(altitude-6200)*max(0, 1-d/16)) for d, v in zip(base["distance"], base["path"])]
        return change(base, own_alt=altitude, path=path)
    if code == "R13":
        # 演示一个局部定位点。不提供实际滑行路线或引导。
        a = .32*t
        lat, lon = base["own"]
        return change(base, own=(lat+.0012*sin(a), lon+.0028*(1-cos(a))),
                      accuracy=round(22+6*cos(.74*t), 1), heading=round(degrees(atan2(1.84*sin(a), cos(a))) % 360, 1))
    if code == "R14":
        points = base["route"]
        portion = t/12 % (len(points)-2)
        i = 1+int(portion)
        a, b = points[i:i+2]
        track = _direction(a, b)
        return change(base, own=_along(a, b, portion % 1), heading=round((track+6*sin(t)) % 360, 1),
                      track=round(track, 1))
    if code == "R24":
        return _air(base, t)[0]
    raise KeyError(code)


def _navigation(base, t):
    state, portion = _air(base["map_data"], t)
    leg = change(base["leg"], remaining=round((1-portion)*base["leg"]["total"], 2), track=state["track"])
    parts = dict(map_data=state, heading=change(base["heading"], heading=state["heading"]), leg=leg,
                 traffic=_reports(base["traffic"], t))
    if "radar" in base:
        import numpy as np
        wx = base["radar"]
        points = np.asarray(wx["intensity"], np.uint8)
        levels = np.roll(points, round(4*sin(.73*t)), axis=1)
        parts["radar"] = change(wx, intensity=levels)
    return change(base, **parts)


def _bridge(base, t):
    import numpy as np
    ship = vessel("B03", base["conning"], t)
    heading = ship["heading"]["heading"]
    radar = base["radar"]
    own = radar["own"]
    bridge_chart = change(base["chart"], heading=heading)
    rows = []
    grid = np.asarray(radar["intensity"], np.uint8)
    # 融合目标与雷达回波按同一时刻、位置和艏向投影。丢失的报告不生成回波。
    beams, cols = grid.shape
    levels = np.roll(grid, round((radar["heading"]-heading)*beams/360), axis=0)
    for i, track in enumerate(base["tracks"]["tracks"]):
        if track["state"] != "live":
            rows.append(track)
            continue
        points = destination(track["pos"], track["course"], .52*sin(.28*t+i))
        east, north = east_north(own, points)
        beam = round((_direction(own, points)-heading)*beams/360)
        gate = round(hypot(east, north)*cols/(1852*radar["range"]))
        if 0 <= gate < cols:
            levels[np.arange(beam-1, beam+2) % beams, gate] = 3
        rows.append(dict(track, pos=points, age=int(t+i) % 4))
    return change(base, conning=ship, radar=change(radar, heading=heading, intensity=levels),
                  chart=bridge_chart, tracks=change(base["tracks"], tracks=rows))


def _systems(base, t):
    fields = {key: systems(code, base[key], t)
              for key, code in (("electric", "A44"), ("pressure", "A42"), ("fuel", "A38"),
                                ("controls", "A41"), ("hydraulic", "A43")) if key in base}
    return change(base, load=round(62+14*sin(.8*t)), **fields)


def _engines(base, t):
    return change(base, engines=engines("A10", base["engines"], t))


def _multi(base, t):
    return change(base, navigation=_navigation(base["navigation"], t), engine=_engines(base["engine"], t),
                  systems=_systems(base["systems"], t))


CHARTS = ("R05", "R06", "R09", "R13", "R14", "R24")
PANELS = {"B04": _navigation, "B05": _multi, "B08": _engines, "B09": _systems, "B10": _bridge}
