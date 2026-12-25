# -*- coding: utf-8 -*-
"""手册的连续模拟。以逻辑秒为输入，只对示例快照作局部替换。"""

from dataclasses import replace
from math import cos, sin

from InstructionX_UIKit.components import DataMap, Reading


def change(base, **fields):
    """保留来源、单位、时间基准和未改通道，不改动静态示例与原始回放。"""
    result = dict(base)
    for key, value in fields.items():
        source = result.get(key)
        if isinstance(source, Reading) and not isinstance(value, Reading):
            value = replace(source, value=value)
        result[key] = value
    if isinstance(base, DataMap):
        return type(base)(result, meta=base.meta)
    return result


def number(base, key):
    value = base[key]
    return value.value if isinstance(value, Reading) else value


def flight(code, base, t):
    """同一条往复转弯轨迹驱动六联表、单表与主飞行显示。"""
    if code == "A01":
        return change(base, ias=round(base["ias"]+24*sin(.55*t), 1))
    if code == "A02":
        # 独立姿态回放从平飞开始。其余示例沿用首个姿态，平滑并入同一条轨迹。
        initial = max(0., 1.-t/3.8)**2
        return change(base, pitch=round(number(base, "pitch")*initial+7*sin(.32*t), 1),
                      roll=round(number(base, "roll")*initial+18*sin(.24*t), 1))
    if code == "A03":
        return change(base, altitude=round(base["altitude"]+62*(1-cos(.32*t))))
    if code == "A04":
        turn = sin(.24*t)
        return change(base, slip=round(.28*sin(1.5*t), 2), turn_indication=round(.92*turn, 2),
                      turn_rate=round(2.76*turn, 2))
    if code == "A05":
        return change(base, heading=round(number(base, "heading")+11.5*(1-cos(.24*t)), 1) % 360)
    if code == "A06":
        return change(base, vertical_speed=round(60*62*.32*sin(.32*t)))
    if code == "A07":
        return change(base, heading=round(base["heading"]+11.5*(1-cos(.24*t)), 1) % 360,
                      deviation=round(4.5*sin(.63*t), 2))
    return change(base, **{field: flight(item, base[field], t) for field, item in (
        ("airspeed", "A01"), ("attitude", "A02"), ("baro_altitude", "A03"),
        ("turn", "A04"), ("heading", "A05"), ("climb", "A06"))})


def vessel(code, base, t):
    """舵令领先实际舵角，船首向与航迹保留偏差。"""
    if code == "M01":
        return change(base, heading=round(number(base, "heading")+2.4*sin(.16*t), 1) % 360,
                      course_over_ground=round(number(base, "course_over_ground")+4.6*sin(.16*t-.35), 1) % 360)
    if code == "M02":
        return change(base, speed_over_ground=round(8.4+1.7*sin(.58*t), 2),
                      speed_through_water=round(7.1+1.4*sin(.58*t-.24), 2))
    if code == "M03":
        return change(base, rate_of_turn=round(60*2.4*.16*cos(.16*t), 1))
    if code == "M04":
        return change(base, actual=round(19*cos(.16*t+.28), 1), ordered=round(21*cos(.16*t+.62), 1))
    if code == "M05":
        return change(base, depth=round(4.2+1.5*sin(.56*t)+.22*sin(1.6*t), 2))
    if code == "M06":
        return change(base, active_target=round(90+8*sin(.16*t+.8)))
    return change(base, **{field: vessel(item, base[field], t) for field, item in (
        ("heading", "M01"), ("speed", "M02"), ("turn", "M03"),
        ("rudder", "M04"), ("depth", "M05"), ("steering", "M06"))})


_DRIVERS = {
    **dict.fromkeys(("A01", "A02", "A03", "A04", "A05", "A06", "A07", "B01", "B02"), flight),
    **dict.fromkeys(("M01", "M02", "M03", "M04", "M05", "M06", "B03"), vessel),
}


def driver_for(code):
    """手册窗口和独立脚本共用的输入定义，返回函数、间隔和是否按编号分派。"""
    if code in ("C03", "C04", "C06"):
        from .live_status import MONITORS
        return *MONITORS[code], False
    if code.startswith(("R", "B")):
        from .live_navigation import CHARTS, PANELS, chart
        if code in CHARTS:
            return chart, 32, True
        if code in PANELS:
            return PANELS[code], 16 if code in ("B08", "B09") else 32, False
    if code.startswith("M") or code in ("B11", "B12"):
        from .live_marine import DOCKING, ENGINE, WATCH, docking, engine, watch
        if code in DOCKING:
            return docking, 16, True
        if code in ENGINE:
            return engine, {"M22": 250, "M30": 100}.get(code, 32), True
        if code in WATCH:
            return watch, 250, True
    if code.startswith("M"):
        from .live_sailing import ROUTE, SAILING, route, sailing
        if code in ROUTE:
            return route, {"M12": 250, "M15": 200, "M34": 200}.get(code, 16), True
        if code in SAILING:
            return sailing, 250 if code == "M40" else 16, True
    if code.startswith("A"):
        from .live_flight import ENGINES, NAVIGATION, SYSTEMS, engines, navigation, systems
        if code in NAVIGATION:
            return navigation, 250 if code == "A09" else 16, True
        if code in ENGINES:
            return engines, 16, True
        if code in SYSTEMS:
            return systems, 250 if code in ("A40", "A45") else 16, True
    if code in ("B06", "B13", "B14", "R12"):
        from .live_avionics import _hover, _vehicle, _vision
        if code in ("R12", "B06"):
            return _vision, 16, True
        return (_hover, 16, False) if code == "B14" else (_vehicle, 50, False)
    if code in ("R01", "R02"):
        from .sweep import _marine, _weather
        return (_weather if code == "R01" else _marine), 16, False
    if code in ("R21", "R22", "R23"):
        from .live_sonar import source
        return source, None, True
    if driver := _DRIVERS.get(code):
        return driver, 16, True
    return None


def simulation(code, base):
    """按原始样本创建本页独有的生成函数，第二项为刷新间隔（毫秒）。"""
    spec = driver_for(code)
    if spec is None:
        return None
    model, interval, shared = spec
    if interval is None:
        return model(code, base)
    if code in ("R01", "R02"):
        return model(base), interval
    if shared:
        return (lambda t: model(code, base, t)), interval
    return (lambda t: model(base, t)), interval
