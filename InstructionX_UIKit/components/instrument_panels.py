# -*- coding: utf-8 -*-
"""使用真实子表和同帧只读输入的仪表组合。"""

from __future__ import annotations

from .._instruments.model import FlightFrame, VesselFrame
from .._instruments.panels import Mosaic
from .flight_instruments import Airspeed, Attitude, BaroAltitude, Heading, TurnCoordinator, VerticalSpeed


class SixPack(Mosaic):
    """三列两排经典六联表，放大前后使用同一组数据和实例。"""

    _title = "B01"
    _payload = FlightFrame
    _fields = {"airspeed": "A01", "attitude": "A02", "baro_altitude": "A03", "turn": "A04", "heading": "A05", "climb": "A06"}
    _defaults = {"show_labels": True, "zoomable": True}
    _instruments = {
        "airspeed": Airspeed, "attitude": Attitude, "baro_altitude": BaroAltitude,
        "turn": TurnCoordinator, "heading": Heading, "climb": VerticalSpeed,
    }
