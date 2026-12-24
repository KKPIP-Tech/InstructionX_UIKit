# -*- coding: utf-8 -*-
"""使用真实子表和同帧只读输入的仪表组合。"""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt

from .._instruments.model import FlightFrame, VesselFrame
from .._instruments.panels import Mosaic
from .flight_instruments import Airspeed, Attitude, BaroAltitude, Heading, TurnCoordinator, VerticalSpeed
from .marine_instruments import Depth, MarineHeading, MarineSpeed, RateOfTurn, RudderAngle, SteeringMode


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


class ConningDisplay(Mosaic):
    """模式、航向、速度、水深与操舵状态。定位超时不会影响独立的传感器。"""

    _title = "B03"
    _payload = VesselFrame
    _fields = {"heading": "M01", "speed": "M02", "turn": "M03", "rudder": "M04", "depth": "M05", "steering": "M06"}
    _instruments = {
        "heading": MarineHeading, "speed": MarineSpeed, "turn": RateOfTurn,
        "rudder": RudderAngle, "depth": Depth, "steering": SteeringMode,
    }
    _defaults = {"orientation": "heading_up", "show_order": True}
    _choices = {"orientation": ("heading_up", "north_up")}

    def __init__(self, parent=None, *, clock=None):
        super().__init__(parent, clock=clock)
        self._parts["steering"].set_config(compact_bar=True)

    def _configured(self, previous):
        super()._configured(previous)
        heading = self._config["orientation"] == "heading_up"
        self._parts["heading"].set_config(card_up="heading" if heading else "north")
        self._parts["rudder"].set_config(show_order=self._config["show_order"])

    def _move_focus(self, key):
        if key in (Qt.Key_Left, Qt.Key_Right):
            self.set_focus_instrument("heading")
            self._parts["heading"]._select("heading" if key == Qt.Key_Left else "course_over_ground")
            self._accessible()
        else:
            keys = tuple(self._parts)
            offset = 1 if key == Qt.Key_Down else -1
            self.set_focus_instrument(keys[(keys.index(self._current) + offset) % len(keys)])

    def _rects(self):
        w, h = self.width(), self.height()
        head = 54 if w >= 640 else 84
        lower = min(196, h//3)
        middle = h-head-lower
        split = round(w * .53)
        yield "steering", QRect(0, 0, w, head)
        yield "heading", QRect(0, head, split, middle)
        yield "speed", QRect(split, head, w-split, round(middle*.56))
        yield "depth", QRect(split, head+round(middle*.56), w-split, middle-round(middle*.56))
        if w >= 720:
            yield "turn", QRect(0, head+middle, w//2, lower)
            yield "rudder", QRect(w//2, head+middle, w-w//2, lower)
        else:
            yield "turn", QRect(0, head+middle, w, lower//2)
            yield "rudder", QRect(0, head+middle+lower//2, w, lower-lower//2)
