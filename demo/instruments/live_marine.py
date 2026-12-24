# -*- coding: utf-8 -*-
"""靠泊与机舱示例。测点、指令、反馈和压缩时间都由 Demo 提供。"""

from datetime import timedelta
from math import atan2, cos, degrees, hypot, pi, sin

from InstructionX_UIKit._instruments.geo import destination
from .motion import change, number, vessel


def docking(code, base, t):
    if code == "M17":
        return change(base, surge=round(18*cos(.56*t)), bow=round(12*sin(.64*t)),
                      stern=round(-8*cos(.64*t)))
    if code == "M18":
        return change(base, bow_gap=round(8.4-.7*sin(.36*t), 2), stern_gap=round(10.2-.65*sin(.36*t-1), 2),
                      bow_rate=round(25.2*cos(.36*t)), stern_rate=round(23.4*cos(.36*t-1)))
    if code == "M19":
        units = [dict(row, ordered=round(52*sin(.62*t+i*2)), actual=round(48*sin(.62*t-.36+i*2)))
                 for i, row in enumerate(base["units"])]
        return change(base, units=units)
    if code == "M20":
        east, north = 3.3*cos(.72*t), 2.6*sin(1.12*t)
        pos = destination(base["target"], degrees(atan2(east, north)), hypot(east, north)/1852)
        return change(base, east=round(east, 2), north=round(north, 2), position=pos,
                      heading=round(32+12*sin(.86*t), 1))
    if code == "M21":
        lines = [dict(row, load=round(row["peak"]-13+12*sin(.95*t+i*.7), 1))
                 for i, row in enumerate(base["lines"])]
        return change(base, lines=lines)
    if code == "M23":
        return change(base, ordered=round(64*sin(.69*t)), actual=round(59*sin(.69*t-.37)))
    if code == "M24":
        return change(base, ordered=round((15+42*sin(.52*t)) % 360, 1),
                      actual=round((15+40*sin(.52*t-.4)) % 360, 1), thrust=round(65+19*cos(.88*t)))
    if code == "B11":
        return change(base, motion=docking("M17", base["motion"], t), berth=docking("M18", base["berth"], t),
                      thrusters=docking("M19", base["thrusters"], t), rudder=vessel("M04", base["rudder"], t))
    raise KeyError(code)


def engine(code, base, t):
    if code == "M11":
        shafts = [dict(row, speed=round(row["speed"]*(1+.18*sin(.75*t+i*.3))))
                  for i, row in enumerate(base["shafts"])]
        return change(base, shafts=shafts)
    if code == "M22":
        # 正车、慢车、停车与应答滞后只演示独立报告。
        steps = ("HALF", "FULL", "HALF", "SLOW", "STOP", "SLOW")
        index = int(t/4)
        ack = index if t%4 >= 1.25 else index-1
        return change(base, order=steps[index % len(steps)], reply=steps[ack % len(steps)],
                      ordered_at=base["ordered_at"]+timedelta(seconds=4*index),
                      replied_at=base["ordered_at"]+timedelta(seconds=4*ack+1.25))
    if code == "M25":
        speed, torque = round(120+18*sin(.7*t)), round(42.5+9*sin(.7*t+.42), 1)
        return change(base, speed=speed, torque=torque, power=round(pi*speed*torque/30))
    if code == "M26":
        channels = [change(row, value=round(number(row, "value")+(row["high"]-row["low"])*.13*sin(.72*t+i), 1))
                    for i, row in enumerate(base["channels"])]
        return change(base, channels=channels)
    if code == "M27":
        flow = round(120+31*sin(.54*t), 1)
        available = 3600-(t%120)*2
        hours = available/flow
        return change(base, flow=flow, available=round(available, 1), hours=round(hours, 2),
                      range_nm=round(hours*9, 1))
    if code == "M28":
        generators = [dict(row, power=round(row["power"]*(1+.18*sin(.86*t+i))))
                      for i, row in enumerate(base["generators"])]
        buses = [dict(row, volts=round(row["volts"]+5*cos(.68*t+i)),
                      frequency=round(row["frequency"]+.21*sin(.7*t+i), 2))
                 for i, row in enumerate(base["buses"])]
        return change(base, generators=generators, buses=buses)
    if code == "M29":
        tanks = []
        for i, row in enumerate(base["tanks"]):
            volume = row["volume"]+2.4*sin(.54*t+i//2)*(-1)**i
            levels = {"level": round(row["level"]*volume/row["volume"], 2)} if "level" in row else {}
            tanks.append(dict(row, volume=round(volume, 2), **levels))
        return change(base, tanks=tanks)
    if code == "M30":
        flow = round(70+27*sin(.9*t))
        return change(base, pipes=[dict(row, flow=flow) for row in base["pipes"]])
    if code == "M31":
        depth = round(31+13*cos(.5*t), 1)
        return change(base, level=depth, pump="running" if sin(.5*t) > 0 else "stopped", high=depth >= 40)
    if code == "B12":
        return change(base, propulsion=engine("M11", base["propulsion"], t),
                      engine=engine("M26", base["engine"], t), power=engine("M28", base["power"], t),
                      tanks=engine("M29", base["tanks"], t), bus_load=round(63+11*sin(.86*t)))
    raise KeyError(code)


def watch(code, base, t):
    if code == "M41":
        phase = ("dormant", "visual", "stage1", "stage2", "stage3")
        return change(base, phase=phase[int(t/6) % len(phase)], remaining=6-int(t%6))
    if code == "M42":
        step = int(t)
        channels = []
        for row in base["channels"]:
            states = row["samples"]
            offset = step % len(states)
            channels.append(dict(row, samples=states[offset:]+states[:offset]))
        return change(base, channels=channels, written_at=base["written_at"]+timedelta(seconds=5*step))
    if code == "M45":
        # 顺序显示尾灯的接通指令、收到反馈和断开过程。
        stage = int(t/2) % 4
        lamps = [dict(row, ordered=stage in (0, 1), actual=stage in (1, 2))
                 if row["location"] == "stern" else row for row in base["lamps"]]
        return change(base, lamps=lamps)
    raise KeyError(code)


DOCKING = ("M17", "M18", "M19", "M20", "M21", "M23", "M24", "B11")
ENGINE = ("M11", "M22", "M25", "M26", "M27", "M28", "M29", "M30", "M31", "B12")
WATCH = ("M41", "M42", "M45")
