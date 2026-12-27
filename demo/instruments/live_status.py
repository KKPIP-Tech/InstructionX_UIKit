# -*- coding: utf-8 -*-
"""卫星可见性、信号时龄和电池遥测的手册输入。"""

from datetime import timedelta
from math import sin

from .motion import change


def position(base, t):
    """加速天球运动，同一颗卫星的身份、参与解算标志始终稳定。"""
    satellites = tuple(
        dict(row, az=(row["az"]+(1.4+.3*(i % 4))*t) % 360,
             el=max(2., min(89., row["el"]+6*(sin(t*.14+i)-sin(i)))))
        for i, row in enumerate(base["satellites"]))
    return change(base, satellites=satellites, accuracy=round(base["accuracy"]+.45*sin(t*.83), 2))


def channels(base, t):
    """模拟航向源间歇丢包和恢复，其他来源按各自的周期更新。"""
    records = []
    for i, row in enumerate(base["channels"]):
        phase = t+row["age"]
        if i == 0:
            cycle = phase % 10
            age = cycle if cycle < 5.5 else (cycle-5.5) % .5
        else:
            age = phase % (1.4, 1.9, .8)[i-1]
        age = round(age, 2)
        stale = age >= row["ttl"]
        records.append(dict(row, age=age, state="stale" if stale else "valid",
                            reason=row.get("reason", "") if stale else ""))
    return change(base, channels=records)


def battery(base, t):
    """保留充放电方向，展示负载变化对功率及来源剩余时间预测的影响。"""
    packs = []
    for i, row in enumerate(base["packs"]):
        current = round(row["current"]*(1+.22*sin(t*.67+i)-.04*sin(t*1.7)), 1)
        voltage = round(row["voltage"]+.4*sin(.53*t+i), 1)
        pack = dict(row, voltage=voltage, current=current, power=round(voltage*current/1000, 2),
                    temp=round(row["temp"]+1.5*sin(.18*t+i), 1))
        if row["remaining"] is not None:
            adjustment = round(95*sin(.24*t)-42*sin(t*.67))
            pack["remaining"] += adjustment
            pack["estimated"] += timedelta(seconds=int(t)+adjustment)
        packs.append(pack)
    return change(base, packs=packs)


MONITORS = {"C03": (position, 50), "C04": (channels, 100), "C06": (battery, 250)}
