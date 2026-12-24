# -*- coding: utf-8 -*-
"""图层的实时输入与宿主读数联动，手动选择的失效场景优先。"""

from datetime import timedelta
from math import cos, degrees, sin

from InstructionX_UIKit._instruments.geo import destination

from .motion import change


def instrument_driver(code, view, layer):
    """所有数据都从该窗口自己的示例取初值，保留使用者操作的指令与选中项。"""
    if code == "R03":
        tracks = layer.targets()

        def report(t):
            packets = []
            for batch in tracks.values():
                rows = []
                for i, row in enumerate(batch["tracks"]):
                    if row["state"] != "live":
                        rows.append(row)
                        continue
                    a = .24*t+i
                    along = row["speed"]*.045
                    point = destination(row["pos"], row["course"], along*sin(a))
                    point = destination(point, row["course"]+90, along*(1-cos(a)))
                    rows.append(dict(row, pos=point, course=(row["course"]+degrees(a)) % 360,
                                     age=int(t+i) % 4))
                packets.append(change(batch, tracks=rows))
            return packets

        def publish_reports(batches):
            for batch in batches:
                layer.set_targets(batch)

        return report, 32, publish_reports
    base = layer.data()
    if code == "A08":
        def pose(t):
            return dict(pitch=round(5+6*sin(.61*t), 1), roll=round(15+13*sin(.37*t), 1))

        def publish_pose(packet):
            view.set_data(packet)
            layer.set_data(change(layer.data(), **packet))

        return pose, 16, publish_pose
    if code == "A13":
        def airspeed(t):
            return change(base, mach=round(base["mach"]+.052*sin(t*.56), 3))

        return airspeed, 32, layer.set_data
    if code == "A18":
        def deviation(t):
            return change(base, lat_dots=1.48*sin(.57*t-.34), vert_dots=1.17*cos(.43*t+.55))

        return deviation, 16, layer.set_data
    if code == "A21":
        frame = view.frame()

        def approach(t):
            current = round(base["current"]-105*(1-cos(t*.35)))
            altitude = frame["baro_altitude"]["altitude"]+current-base["current"]
            updated = change(frame, baro_altitude=change(frame["baro_altitude"], altitude=altitude),
                             climb=change(frame["climb"], vertical_speed=round(-60*105*.35*sin(t*.35))))
            return updated, change(base, current=current, reached=current <= base["minimum"])

        def publish_approach(packet):
            view.set_frame(packet[0])
            layer.set_data(packet[1])

        return approach, 32, publish_approach
    if code == "M16":
        def location(t):
            point = destination(base["latest"], 75, .92*sin(.35*t))
            return change(base, latest=point, updated_at=base["updated_at"]+timedelta(seconds=int(t)))

        return location, 100, layer.set_data
    if code == "M37":
        def laylines(t):
            port, starboard = base["port"], base["starboard"]
            wind = sin(.47*t)
            elapsed = timedelta(seconds=int(t))
            return change(base, model_at=base["model_at"]+elapsed,
                          port=(port[0], destination(port[1], 25, .38*wind)),
                          starboard=(starboard[0], destination(starboard[1], 145, .38*wind)),
                          port_at=base["port_at"]+elapsed+timedelta(seconds=round(64*wind)),
                          starboard_at=base["starboard_at"]+elapsed-timedelta(seconds=round(64*wind)))

        return laylines, 50, layer.set_data
    if code == "R17":
        def trail(t):
            def position(age):
                when = t-age/15
                return destination(base["origin"], 52+4.35*when, 3.8+.4*sin(.42*when))

            points = tuple(position(age) for age in base["age"])
            return change(base, points=points)

        return trail, 32, layer.set_data
    if code == "R11":
        def lightning(t):
            now = int(t*15)
            # 每隔 30 个模拟秒新增一条报告，回看最多保留最近二十条。
            events = [dict(row, age=row["age"]+now) for row in base["events"]]
            for i in range(max(1, now//30-19), now//30+1):
                events.append(dict(id=f"L{5+i}", bearing=i*137 % 360, range=5+i*7 % 11,
                                   source="WX", age=now-30*i))
            return change(base, events=events)

        return lightning, 200, layer.set_data
    if code == "R08":
        def terrain(t):
            delta = round(650*sin(.52*t))
            heights = tuple(tuple(h-delta for h in row) for row in base["relative_height"].value)
            return change(base, relative_height=heights)

        return terrain, 100, layer.set_data
    if code == "C10":
        def compare(t):
            rows = [dict(row) for row in base["channels"]]
            for i in (0, 1):
                rows[i]["value"] = round(rows[i]["value"]+14*sin(t*.55-.66*i), 1)
            return change(base, channels=rows)

        return compare, 50, layer.set_data
    if code in ("C08", "R07"):
        data = view.data()

        def dial(t):
            if code == "C08":
                return change(data, altitude=round(data["altitude"]+93*sin(t*.32)))
            return change(data, vertical_speed=round(500+880*sin(t*.49)))

        return dial, 16, view.set_data
    return None


def attach(section, code, view, layer):
    from .live import LiveBar

    driver = instrument_driver(code, view, layer)
    if driver is None:
        return
    live = LiveBar(section, view, *driver)
    if code == "A21":
        frame = view.frame()
        live.stopped.connect(lambda: view.set_frame(frame) if live.manual else None)
    section.live = live
    section.layout().insertWidget(section.layout().indexOf(view), live)
