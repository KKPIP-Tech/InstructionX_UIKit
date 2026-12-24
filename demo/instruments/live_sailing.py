# -*- coding: utf-8 -*-
"""航行、风浪和帆船示例。轨迹限于局部样本，长时过程使用压缩时间。"""

from datetime import timedelta
from math import cos, pi, radians, sin

from InstructionX_UIKit._instruments.geo import destination

from .motion import change


def route(code, base, t):
    if code == "M07":
        observations = [dict(row, speed=round(row["speed"]+3*sin(.7*t+i), 1),
                             from_angle=round((row["from_angle"]+39*sin(.46*t+i)) % 360, 1))
                        for i, row in enumerate(base["winds"])]
        return change(base, winds=observations)
    if code == "M08":
        return change(base, set_angle=round((62+38*sin(.54*t)) % 360, 1), drift=round(1.8+.65*cos(t), 2))
    if code == "M09":
        portion = (.47+t/28) % 1
        return change(base, fraction=round(portion, 4), remaining=round((1-portion)*7.92, 2),
                      bearing=round(84+9*sin(.64*t), 1))
    if code == "M10":
        cross = .34*cos(.83*t)
        return change(base, side="starboard" if cross >= 0 else "port", distance=round(abs(cross), 3))
    if code == "M12":
        legs = base["legs"]
        return change(base, active=legs[(1+int(t/4)) % len(legs)]["id"])
    if code == "M13":
        seconds = 24-2*(t%16)
        return change(base, to_line=round(seconds/300, 3), remaining=round(seconds, 1), passed=seconds < 0)
    if code == "M14":
        profile = [v if v["clearance"] is None else dict(v, clearance=round(v["clearance"]+.52*sin(.7*t+i*.45), 2))
                   for i, v in enumerate(base["profile"])]
        return change(base, profile=profile)
    if code == "M15":
        count = int(5*t)
        rows = []
        for n in range(count, count+25):
            pos = destination(base["anchor"], 270+38*sin(n*.13), (45+11*cos(n*.24))/1852)
            rows.append(dict(pos=pos, at=base["track"][0]["at"]+timedelta(minutes=n)))
        return change(base, track=rows, outside=False)
    if code == "M32":
        return change(base, heel=round(10*sin(2*pi*t/base["period"]), 2))
    if code == "M33":
        mid = 6.1+.17*cos(.72*t)
        trim = .76*sin(.84*t)
        forward, aft = round(mid-trim/2, 2), round(mid+trim/2, 2)
        return change(base, forward=forward, midship=round(mid, 2), aft=aft, trim=round(aft-forward, 2))
    if code == "M34":
        index = 1+int(t*.83) % (len(base["samples"])-2)
        samples = [dict(row, forecast=i > index) for i, row in enumerate(base["samples"])]
        return change(base, samples=samples)
    if code == "M35":
        return change(base, height=round(2.4+.82*sin(.78*t), 2), angle=round(120+21*sin(.53*t), 1),
                      period=round(8.2+.94*cos(.51*t), 1), observed_at=base["observed_at"]+timedelta(seconds=t))
    if code == "M46":
        rows = [dict(row, heading=round((row["heading"]+11*sin(.6*t)+1.3*cos(.82*t+i)) % 360, 2),
                     at=row["at"]+timedelta(seconds=t)) for i, row in enumerate(base["sources"])]
        return change(base, sources=rows)
    raise KeyError(code)


def sailing(code, base, t):
    if code == "M36":
        modes = []
        for i, row in enumerate(base["modes"]):
            angle = round(row["delta"]+24*sin(.75*t+i), 1)
            speed = round(row["speed"]+1.3*sin(.63*t), 1)
            modes.append(dict(row, delta=angle, speed=speed, vmg=round(speed*cos(radians(angle)), 2)))
        return change(base, modes=modes)
    if code == "M38":
        wind = round(95+58*sin(.52*t), 1)
        for a, b in zip(base["curve"], base["curve"][1:]):
            if a["angle"] <= wind <= b["angle"]:
                mix = (wind-a["angle"])/(b["angle"]-a["angle"])
                target = a["speed"]*(1-mix)+b["speed"]*mix
                return change(base, twa=wind, target=round(target, 2),
                              actual=round(target*(.88+.12*sin(.83*t)), 2))
    if code == "M39":
        now = (t%18)*7
        delta = -8+5*sin(.68*t)
        progress = now/(112+delta)
        bow = tuple(a+(b-a)*progress for a, b in zip(base["bow"], base["crossing"]))
        return change(base, bow=bow, now=base["now"]+timedelta(seconds=now), delta=round(delta, 1))
    if code == "M40":
        first = base["samples"][0]["at"]
        start = int(t*4)
        rows = [dict(at=first+timedelta(seconds=i*10), wind=(4*sin(i/9)+2*sin(i/3)+359) % 360,
                     baseline=(1.6*sin(i/13)+359) % 360, tack="port" if i//30 % 2 else "starboard")
                for i in range(start, start+91)]
        return change(base, samples=rows)
    raise KeyError(code)


ROUTE = ("M07", "M08", "M09", "M10", "M12", "M13", "M14", "M15", "M32", "M33", "M34", "M35", "M46")
SAILING = ("M36", "M38", "M39", "M40")
