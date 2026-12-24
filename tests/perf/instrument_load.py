# -*- coding: utf-8 -*-
"""仪表性能测试的定长输入。以手册的完整样本为基础，对每个时刻产生独立观测。"""

from __future__ import annotations

from dataclasses import replace
from math import cos, sin

import numpy as np

from InstructionX_UIKit.components import EchoFrame
from demo.instruments.catalog import _ENTRIES
from demo.instruments.scans import marine, weather
from demo.manual.examples import lessons

CASES = ("B01", "B02", "B03", "B04", "B06", "B08", "B10", "B13", "B14",
         "R01", "R02", "R12", "R21", "R22", "R23")


def _change(packet, **fields):
    return type(packet)(dict(packet, **fields), meta=packet.meta)


def _flight(frame, t):
    r = sin(t)
    return dict(
        airspeed=_change(frame["airspeed"], ias=round(124+34*sin(t*.33), 1)),
        attitude=_change(frame["attitude"], pitch=11*cos(.62*t), roll=26*r),
        baro_altitude=_change(frame["baro_altitude"], altitude=round(4600+210*sin(.47*t))),
        turn=_change(frame["turn"], slip=.35*sin(2*t), turn_indication=r*.7, turn_rate=2*r),
        heading=_change(frame["heading"], heading=(359+13*r) % 360),
        climb=_change(frame["climb"], vertical_speed=round(780*cos(t*.47))),
    )


def _ship(frame, t):
    r = sin(t)
    return dict(
        heading=_change(frame["heading"], heading=84+10*r, course_over_ground=97+9*r),
        speed=_change(frame["speed"], speed_over_ground=round(8.4+1.3*cos(t), 2),
                      speed_through_water=round(7.1+1.1*cos(t), 2)),
        turn=_change(frame["turn"], rate_of_turn=12*cos(t)),
        rudder=_change(frame["rudder"], actual=12*sin(2*t), ordered=13*sin(2*t+.14)),
        depth=_change(frame["depth"], depth=round(4+1.4*cos(t), 2)),
        steering=_change(frame["steering"], active_target=round(90+8*cos(t))),
    )


class Load:
    """每轮保持相同的通道数、雷达格点和场景，全部数据仅驻留测试进程。"""

    def __init__(self, code):
        self.code = code
        self.view = lessons()[_ENTRIES[code][0]].build()
        self.changes = []
        self.expected = []
        if code in ("B08", "B10"):
            self.view.instrument("alerts").event_changed.connect(self._record)
        if code.startswith("B"):
            self.send = self.view.set_frame
            self.template = self.view.frame()
        elif code == "R12":
            self.send = self.view.set_view_state
            self.template = self.view.view_state()
        else:
            self.send = self.view.set_echo_frame
            self.template = self.view.echo_frame()
        self.radar = None
        if code in ("R01", "B04"):
            self.radar = weather()
            if code == "B04":
                self.radar.update(range=self.template["radar"]["range"])
        if code in ("R02", "B10"):
            self.radar = marine()
        if self.radar:
            # 缺测原因同样需要保留。使用与手册相同的完整扫描和遮挡输入。
            self.radar = EchoFrame(self.radar)
        if code in ("R21", "R22", "R23"):
            self.samples = {key: np.asarray(self.template[key]) for key in
                            ("strength", "bins", "port", "starboard", "covered", "valid")
                            if key in self.template}

    def _record(self, key, old, new):
        if key == "LOAD":
            self.changes.append((key, old, new))

    def _alerts(self, n):
        original = self.template["alerts"]
        state = "active" if n % 2 else "cleared"
        event = dict(original["events"][0], id="LOAD", state=state)
        event.pop("ack", None)
        if state == "cleared":
            event["cleared"] = event["raised"]
        else:
            event.pop("cleared", None)
        self.expected.append(("LOAD", self.expected[-1][-1] if self.expected else "", state))
        return _change(original, events=(*original["events"], event))

    def _sweep(self, n, heading=None):
        updates = dict(intensity=np.roll(self.radar["intensity"], n, axis=1))
        if heading is not None:
            updates["heading"] = heading
        return _change(self.radar, **updates)

    def payload(self, n):
        """固定序列，不根据运行速度减少样点或改变笔画。"""
        t = n/60
        a = sin(t)
        code = self.code
        base = self.template
        if code in ("B01", "B02"):
            fields = _flight(base, t)
        elif code == "B03":
            fields = _ship(base, t)
        elif code == "B04":
            fields = dict(radar=self._sweep(n), leg=_change(base["leg"], remaining=7+.6*a))
        elif code == "B06":
            fields = dict(attitude=_change(base["attitude"], pitch=3*cos(t), roll=5*a),
                          airspeed=_change(base["airspeed"], ias=round(120+12*a, 1)), vector=(a, 2*cos(t)))
        elif code == "B08":
            fields = dict(engines=_change(base["engines"], n1=(81+4*a, 80+5*a),
                                          egt=(684+round(31*a), 692+round(34*a))),
                          alerts=self._alerts(n))
        elif code == "B10":
            ship = _ship(base["conning"], t)
            heading = ship["heading"]["heading"]
            fields = dict(conning=_change(base["conning"], **ship), radar=self._sweep(n, heading),
                          chart=_change(base["chart"], heading=heading), alerts=self._alerts(n))
        elif code == "B13":
            fields = dict(attitude=_change(base["attitude"], pitch=3*cos(t), roll=6*a),
                          link=_change(base["link"], age=(60+n % 45, 84+n % 22)),
                          home=_change(base["home"], distance=580+round(30*a)))
        elif code == "B14":
            fields = dict(forward=1.1*a, right=.9*cos(t*2), rotor=_change(base["rotor"], nr=396+6*a),
                          controls=_change(base["controls"], collective=52+8*cos(t)))
        elif code in ("R01", "R02"):
            base = self._sweep(n, 84+10*a if code == "R02" else None)
            fields = {}
        elif code == "R12":
            fields = dict(pitch=3*cos(t), roll=5*a)
        elif code == "R21":
            fields = dict(strength=np.roll(self.samples["strength"], -n, axis=1), valid=self.samples["valid"])
        elif code == "R22":
            fields = dict(bins=np.roll(self.samples["bins"], -n, axis=1), covered=self.samples["covered"])
        elif code == "R23":
            fields = dict(port=np.roll(self.samples["port"], -n, axis=0),
                          starboard=np.roll(self.samples["starboard"], -n, axis=0), valid=self.samples["valid"])
        else:
            raise KeyError(code)
        updated = dict(base, **fields) if fields else base
        return type(base)(updated, meta=replace(base.meta, sequence=n))

    def verify(self, sequence):
        """确认有效图面和整帧顺序，避免以无图、清空或待机的成本冒充完整负载。"""
        view = self.view
        assert view._channels.packet.meta.sequence == sequence, self.code
        if self.code in ("R21", "R22", "R23"):
            assert view._scan is not None and not view.is_frozen()
        if self.radar:
            radar = view if self.code.startswith("R") else view.instrument("radar")
            assert radar.scan_state() == "echo", (self.code, radar.scan_state())
            assert radar._grid.cells.shape == self.radar["intensity"].shape
        if self.code == "B10":
            assert view._coincident() and view.instrument("chart").map_transform()
        if self.code == "B04":
            assert view._available("radar") and view.instrument("map_data").map_transform()
        if self.code == "B06":
            assert view.projection_ready()
        if self.code == "R12":
            assert view.is_registered()
        if self.code == "B13":
            assert view._map.map_transform() and view._home_point()
        assert self.expected == self.changes, (len(self.changes), len(self.expected))
        return len(self.changes)
