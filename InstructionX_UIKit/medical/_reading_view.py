# -*- coding: utf-8 -*-
"""按源代次订阅读数，共用输入验证、冻结和活动期处理。"""

from math import isfinite

from ._readings import Readings
from ._render.controls import ActionView
from .source import MedicalError


OK = ("valid", "intermittent")


def number(value):
    return type(value) is float and isfinite(value) or type(value) is int and value.bit_length() < 1024


def reading(event):
    v = event.values
    value = v.get("value")
    if value is not None and not number(value) and (not isinstance(value, str) or not value or len(value) > 256):
        raise MedicalError("reading.value")
    for key in ("unit", "source", "stamp", "name", "label", "note"):
        if key in v and (not isinstance(v[key], str) or len(v[key]) > 1024):
            raise MedicalError("reading.text")
    bits = v.get("quality_bits")
    if bits is not None and not (type(bits) is int and bits.bit_length() <= 128
                                 or isinstance(bits, str) and len(bits) <= 256):
        raise MedicalError("reading.quality")


def display(event, state):
    fields = event.values if event is not None else {}
    return dict(value=fields.get("value") if state in OK else None,
                unit=fields.get("unit", "") if state in OK and fields.get("value") is not None else "",
                source=fields.get("source", ""),
                stamp=fields.get("stamp", ""), quality_bits=fields.get("quality_bits"))


class ReadingView(ActionView):
    """一组稳定键共享一个有界收件箱，每键一个有效期。"""

    def __init__(self, parent, validate, *, backend, clock, capacity):
        super().__init__(parent, backend=backend)
        self._readings = Readings(self, validate, clock=clock, capacity=capacity)
        self._readings.changed.connect(self._changed)

    def _changed(self):
        if self._running():
            self._refresh()

    def on_ui_activated(self):
        super().on_ui_activated()
        self._readings.set_active(True)

    def on_ui_deactivated(self):
        self._readings.set_active(False)
        super().on_ui_deactivated()

    def bind_source(self):
        """返回可跨线程调用的快照入口，旧入口在换源或销毁时失效。"""
        return self._readings.receive

    def apply_event(self, event):
        return bool(self._readings.update_events((event,)))

    def disconnect_source(self, key=None):
        self._readings.disconnect_source(key)

    def freeze(self):
        self._readings.freeze()

    def follow_latest(self):
        self._readings.follow_latest()

    def _quality(self, state):
        return self._text("rd" + state.capitalize())

    def _times(self, event):
        if event is None:
            return "", ""
        stamp = event.values.get("stamp", "")
        start = event.timestamp_ns
        end = event.expires_ns
        if start is None:
            return stamp, ""
        if not stamp:
            ago = (self._readings.clock()-start)/1e9
            if ago >= 0:
                stamp = self._text("rdAgo", seconds=f"{ago:.1f}")
        ttl = "" if end is None else self._text("rdExpires", seconds=f"{(end-start)/1e9:g}")
        return stamp, ttl
