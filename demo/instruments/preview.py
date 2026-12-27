# -*- coding: utf-8 -*-
"""独立示例与手册共用模拟输入。每个窗口拥有自己的时钟、输入副本和回传状态。"""

from functools import lru_cache

from PySide6.QtWidgets import QVBoxLayout, QWidget

from InstructionX_UIKit.theme import T

from .live import LiveBar
from .live_layers import instrument_driver
from .motion import change, simulation


@lru_cache(maxsize=1)
def codes():
    from .catalog import _ENTRIES
    from .overlays import MOUNTS

    return {**{value[0]: code for code, value in _ENTRIES.items()},
            **{value[1]: code for code, value in MOUNTS.items()}}


def _vehicle_input(view, build):
    """切换期间不发布前一架的帧。收到新数据后从新载具的起点开始。"""
    vehicle = view.selected_vehicle()
    start = 0.

    def sample(t):
        nonlocal build, vehicle, start
        if view.frame() is None:
            vehicle = None
            return None
        if view.selected_vehicle() != vehicle:
            vehicle = view.selected_vehicle()
            build, _ = simulation("B13", view.frame())
            start = t
        if t < start:
            start = 0.
        return build(t-start)

    return sample


def _steering(view, build):
    rudder = view.data()["rudder_id"]
    has_order = "ordered" in view.data()

    def sample(t):
        nonlocal build, rudder, has_order
        if view.data()["rudder_id"] != rudder:
            rudder = view.data()["rudder_id"]
            has_order = "ordered" in view.data()
            build, _ = simulation("M04", view.data())
        packet = build(t)
        if not has_order:
            packet = change(packet, ordered=None)
        return packet

    return sample


def _driver(code, view):
    from .overlays import MOUNTS

    if code in MOUNTS:
        return instrument_driver(code, view, view.layers()[-1])
    if code in ("R01", "R02"):
        from .scans import marine, weather

        view.set_echo_frame(weather() if code == "R01" else marine())
    if code == "R06":
        base, publish = view.targets()["TCAS"], view.set_targets
    else:
        port = next(k for k in ("frame", "data", "echo_frame", "view_state") if hasattr(view, "set_"+k))
        base, publish = getattr(view, port)(), getattr(view, "set_"+port)
    driver = simulation(code, base)
    if driver is None:
        return None
    build, interval = driver
    if code == "R01":
        def slices(packet):
            view.set_slice("horizontal", packet[0])
            view.set_slice("vertical", packet[1])

        publish = slices
    elif code == "B13":
        build = _vehicle_input(view, build)
    elif code == "M04":
        build = _steering(view, build)
    return build, interval, publish


def window(key, view, *, parent=None):
    """只给连续数据示例加控制栏，保留录入与请求确认示例原有的焦点行为。"""
    code = codes()[key]
    driver = _driver(code, view)
    if not driver:
        return view
    build, interval, publish = driver
    host = QWidget(parent)
    body = QVBoxLayout(host)
    gap = T("layout.gutter")
    pad = gap if parent is None else 0
    body.setContentsMargins(pad, pad, pad, pad)
    body.setSpacing(gap)
    width, height = view.width(), view.height()
    view.setParent(host)
    if code in ("R01", "R02"):
        from .sweep import Sweep

        sweep = Sweep(view)
        deliver = publish

        def publish(packet):
            deliver(packet)
            sweep.advance(live.seconds)
    if code != "M30" and hasattr(view, "set_reduced_motion"):
        view.set_reduced_motion(True)
    live = LiveBar(host, view, build, interval, publish, history=code == "R10")
    live._flow = code == "M30"
    body.addWidget(view, 1)
    body.insertWidget(0 if parent is None else 1, live)
    if parent is None:
        host.resize(max(560, width)+2*pad, height+3*pad+live.sizeHint().height())
    return host
