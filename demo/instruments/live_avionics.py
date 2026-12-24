# -*- coding: utf-8 -*-
"""Demo 的外景姿态、悬停和湾区模拟航迹。全部位置与时钟由示例宿主管理。"""

from dataclasses import replace
from datetime import timedelta
from math import atan2, cos, degrees, hypot, sin

from InstructionX_UIKit._instruments.geo import destination, east_north

from .motion import change


def _vision(code, base, t):
    pitch, roll = round(2+4.5*sin(.62*t), 2), round(14*sin(.48*t), 2)
    if code == "R12":
        return change(base, pitch=pitch, roll=roll, pose_at=base["pose_at"]+timedelta(seconds=t))
    attitude = base["attitude"]
    at = attitude.meta.sampled_at+timedelta(seconds=t)
    pose = type(attitude)(pitch=pitch, roll=roll, meta=replace(attitude.meta, sampled_at=at))
    return change(base, attitude=pose,
                  heading=change(base["heading"], heading=(80+9*(1-cos(.48*t))) % 360),
                  altitude=change(base["altitude"], altitude=round(4500+45*(1-cos(.62*t)))),
                  airspeed=change(base["airspeed"], ias=round(120+16*sin(.57*t), 1)),
                  vector=(1.4*cos(.52*t), 2*sin(.64*t)),
                  director=change(base["director"], pitch=pitch, roll=roll,
                                  pitch_cmd=pitch+2.5*cos(.52*t), roll_cmd=roll-7*sin(.43*t)))


def _hover(base, t):
    forward, right = 1.1*sin(.8*t), .85*cos(.48*t)
    collective = 52+10*cos(.67*t)
    return change(base, forward=round(forward, 2), right=round(right, 2),
                  controls=change(base["controls"], forward=round(22*cos(.8*t)),
                                  lateral=round(-16*sin(.48*t)), pedals=round(7*sin(.7*t)),
                                  collective=round(collective, 1)),
                  rotor=change(base["rotor"], nr=round(395+9*sin(1.2*t), 1), ne=round(3930+57*sin(1.2*t+.37))),
                  height=change(base["height"], height=round(18+2.5*sin(.67*t), 1)),
                  torque=change(base["torque"], torque_nm=round(650+15*collective)))


def _vehicle(base, t):
    # 由各载具自身的末点和返航向量确定固定返航点。仅保留最近 40 个采样点。
    origin = base["path"][-1]
    home = base["home"]
    target = destination(origin, home["bearing"], home["distance"]/1852)
    path = list(base["path"])
    count = int(t*4)
    for i in range(max(1, count-39), count+1):
        phase = i*.25*.32
        path.append((origin[0]+.00076*(1-cos(phase)), origin[1]+.0013*sin(phase)))
    east, north = east_north(path[-1], target)
    pack = base["battery"]["packs"][0]
    link = base["link"]
    return change(base, path=path[-40:],
                  home=change(home, distance=round(hypot(east, north), 2),
                              bearing=degrees(atan2(east, north)) % 360, relative_alt=round(home["relative_alt"]+6*sin(.6*t))),
                  attitude=change(base["attitude"], roll=round(14*sin(.45*t), 1), pitch=round(6*cos(.66*t), 1)),
                  link=change(link, age=[round(v+16*sin(3*t+i)) for i, v in enumerate(link["age"])],
                              rssi=[round(v+5*sin(.82*t+i)) for i, v in enumerate(link["rssi"])]),
                  battery=change(base["battery"], packs=[dict(pack, current=round(pack["current"]+2*cos(.82*t), 1),
                                                            remaining=max(0, pack["remaining"]-int(t)))]))


def source(code, base):
    if code in ("R12", "B06"):
        return (lambda t: _vision(code, base, t)), 16
    if code == "B14":
        return (lambda t: _hover(base, t)), 16
    return (lambda t: _vehicle(base, t)), 50
