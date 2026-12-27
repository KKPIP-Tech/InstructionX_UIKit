# -*- coding: utf-8 -*-
"""飞行手册的连续读数。每个场景从同一不可变样本重建指定时刻的状态。"""

from math import cos, hypot, radians, sin

from .motion import change


def navigation(code, base, t):
    if code == "A09":
        # 按顺序演示预位、横向截获、双轴截获。
        phase = int(t/3) % 3
        return change(base, lateral="LOC" if phase else "HDG", lat_arm=None if phase else "LOC",
                      vertical="GS" if phase == 2 else "VS", vert_arm=None if phase == 2 else "GS")
    if code == "A11":
        return change(base, angle=round(7.5+4.7*sin(.72*t), 1))
    if code == "A12":
        return change(base, height=round(230+170*cos(.36*t)))
    if code == "A14":
        tas = 152+16*sin(.48*t)
        wind = 21+7*cos(.7*t)
        heading, direction = 82+24*sin(.33*t), (35+11*t) % 360
        angle = radians(heading-direction)
        gs = hypot(tas-wind*cos(angle), wind*sin(angle))
        return change(base, tas=round(tas, 1), gs=round(gs, 1), heading=round(heading, 1),
                      wind_from=round(direction, 1), wind_speed=round(wind, 1))
    if code == "A15":
        return change(base, normal_g=round(1+.68*sin(1.7*t)+.42*sin(.8*t), 2))
    if code == "A16":
        offset = 5*sin(.5*t)
        return change(base, oat=round(-18+offset, 1), sat=round(-20+offset, 1),
                      tat=round(-6+offset+2*sin(.8*t), 1))
    if code == "A17":
        return change(base, deviation=round(7.4*sin(.7*t), 2))
    if code == "A19":
        return change(base, heading=round(82+20*sin(.4*t), 1),
                      bearings=(round((46+8*t) % 360, 1), round(132+32*cos(.64*t), 1)))
    if code == "A20":
        # 一个往返段中，同一条距离曲线给出正负闭合速度。
        return change(base, slant=round(12.4-.83*sin(.084*t), 2), closing=round(251*cos(.084*t)))
    if code == "A22":
        return change(base, anp=round(.16+.13*sin(.72*t), 3))
    if code == "A29":
        # 24 秒循环为压缩的航段示例，ETA 保留示例时区。
        return change(base, remaining=round(base["total"]*(1-t%24/24), 2))
    if code == "A48":
        return change(base, age=(round(85+24*sin(1.4*t)), round(130+42*cos(.9*t))),
                      loss=(round(.45+.4*sin(.8*t), 2), round(1.5+.8*cos(1.4*t), 2)),
                      rssi=(round(-61+8*sin(.9*t)), round(-74+5*cos(1.1*t))))
    if code == "A49":
        return change(base, distance=round(640+160*sin(.32*t)), bearing=round((46+12*t) % 360, 1),
                      relative_alt=round(82+15*cos(.48*t)))
    if code == "A50":
        return change(base, rate=round(1.2+2.6*sin(.72*t), 2),
                      average=round(1.2+2.6*(cos(.72*(t-20))-cos(.72*t))/(20*.72), 2))
    raise KeyError(code)


def engines(code, base, t):
    load = sin(.78*t)
    heat = sin(.78*t-.65)
    if code == "A10":
        oil = [None if value is None else round(value+4*load, 1) for value in base["oil"]]
        return change(base, n1=(round(82+7*load, 1), round(81.6+6*sin(.78*t-.14), 1)),
                      egt=tuple(round(v+39*heat) for v in base["egt"]), oil=oil)
    if code == "A28":
        target = 81+7*load
        return change(base, targets=(round(target),)*2,
                      actual=(round(81+7*sin(.78*t-.22), 1), round(81+7*sin(.78*t-.41), 1)))
    if code == "A31":
        return change(base, speeds=(round(83+9*load, 1), round(91+5*sin(.78*t-.21), 1)))
    if code == "A32":
        return change(base, temperature=round(642+84*heat))
    if code == "A33":
        return change(base, torque_nm=round(1680+280*load))
    if code == "A34":
        return change(base, speed=round(2340+275*load), map_inhg=round(24.6+3.3*sin(.78*t+.3), 1))
    if code == "A35":
        return change(base, cht=[round(v+9*sin(.68*t+.42*i)) for i, v in enumerate(base["cht"])],
                      egt=[round(v+13*sin(.85*t+.48*i)) for i, v in enumerate(base["egt"])])
    if code == "A36":
        return change(base, pressure=round(58+11*load, 1), temperature=round(87+8*heat, 1))
    if code == "A37":
        flow = [round(v+84*load, 1) for v in base["flow"]]
        used = [round(v+(f*t+84*(1-cos(.78*t))/.78)/3600, 2) for v, f in zip(base["used"], base["flow"])]
        return change(base, flow=flow, used=used, elapsed=base["elapsed"]+int(t))
    if code == "A46":
        return change(base, nr=round(378+23*load, 1), ne=round(3680+240*sin(.78*t+.78)))
    raise KeyError(code)


def systems(code, base, t):
    if code == "A30":
        return change(base, pitch=round(24*sin(.86*t), 1), roll=round(16*cos(.64*t), 1),
                      yaw=round(9*sin(1.1*t), 1))
    if code == "A38":
        # 压缩耗油过程，每段结束后重新开始。不可用的余量固定不变。
        consumption = t%40
        return change(base, **{k: tuple(round(v-consumption*f) for v, f in zip(base[k], (9.5, 8.5)))
                               for k in ("fuel", "usable")})
    if code == "A39":
        angle = 10-10*cos(.65*t)
        return change(base, handle="20" if sin(.65*t) >= 0 else "0",
                      flaps=(round(angle, 1), round(10-10*cos(.65*t-.1), 1)),
                      slats=(round(angle*.65, 1),)*2, moving=(abs(sin(.65*t)) > .03,)*4)
    if code == "A40":
        phase = t%12
        handle = "DOWN" if phase < 6 else "UP"
        previous = "UP" if phase < 6 else "DOWN"
        at = phase%6
        locks = tuple(previous if at < 1 else ("TRANSIT" if at < 2.6+i*.25 else handle) for i in range(3))
        return change(base, locks=locks, doors=("OPEN" if at < 3.7 else "SHUT",)*3, handle=handle)
    if code == "A41":
        def angles(s):
            offset = 14*sin(s)
            return tuple(round(v, 1) for v in (offset, -offset, 9*cos(s*.73), 18*max(0, sin(.47*s)))[:len(base["ids"])])
        return change(base, ordered=angles(t), actual=angles(t-.23))
    if code == "A42":
        return change(base, cabin_alt=round(6200+20*sin(.32*t)), cabin_rate=round(384*cos(.32*t)),
                      differential=round(6.8+.25*sin(.46*t), 2))
    if code == "A43":
        return change(base, pressure=(round(3010+128*sin(1.3*t)), round(2960+110*cos(1.4*t))))
    if code == "A44":
        return change(base, amps=(round(62+19*sin(.78*t)), round(57+16*cos(.75*t))),
                      volts=(round(115+1.5*sin(.96*t), 1), round(115+1.3*cos(1.12*t), 1)))
    if code == "A45":
        active = int(t/4) % 2 == 0
        return change(base, status=("CYCLE" if active else "ON", "ON", "ON", "HEAT"))
    if code == "A47":
        return change(base, collective=round(62+24*sin(.47*t)), lateral=round(49*sin(.8*t)),
                      forward=round(33*cos(.92*t)), pedals=round(-42*sin(.72*t)))
    raise KeyError(code)


NAVIGATION = ("A09", "A11", "A12", "A14", "A15", "A16", "A17", "A19", "A20", "A22", "A29", "A48", "A49", "A50")
ENGINES = ("A10", "A28", "A31", "A32", "A33", "A34", "A35", "A36", "A37", "A46")
SYSTEMS = ("A30", "A38", "A39", "A40", "A41", "A42", "A43", "A44", "A45", "A47")
