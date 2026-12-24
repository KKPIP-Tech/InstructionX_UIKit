# -*- coding: utf-8 -*-
"""图层的实时输入与宿主读数联动，手动选择的失效场景优先。"""

from math import cos, sin

from .motion import change


def instrument_driver(code, view, layer):
    """所有数据都从该窗口自己的示例取初值，保留使用者操作的指令与选中项。"""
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
