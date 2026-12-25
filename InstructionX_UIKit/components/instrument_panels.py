# -*- coding: utf-8 -*-
"""使用真实子表和同帧只读输入的仪表组合。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timezone
from math import atan2, degrees, floor, hypot, log10, radians, tan

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPolygonF, QRegion, QTransform

from .._instruments.model import FlightFrame, FrameMeta, VesselFrame, TargetBatch, ViewState
from .._instruments.base import DataInstrument, PanelInstrument
from .._instruments.indexed import IndexedSelection
from .._instruments.axis import AxisSelection
from .._instruments.intent import IntentEditor
from .._instruments.channels import finite, interval, member, sequence
from .._instruments.scales import gauge, rail
from .._instruments.composite import Composite
from .._instruments.systems import breaker, tank, valve
from .._instruments.echo import PolarView
from .._instruments.radar import EchoViewport
from .._instruments.geo import coordinates, destination, east_north
from .._instruments.maps import MapView
from .._instruments.projection import MapTransform
from .._instruments.vectors import aircraft, vector
from .._instruments.panels import CanvasPanel, Mosaic
from .._instruments.layers import Layer, LayerHost
from .._instruments.drawing import arc, clipped, delta, disc, ink, label, marker, pen, polar, ticks
from ..theme import T
from .flight_instruments import Airspeed, Attitude, BaroAltitude, Heading, TurnCoordinator, VerticalSpeed
from .flight_instruments import EngineCluster, FlightDirector, FlightLegProgress
from .flight_instruments import (AircraftElectrical, AircraftFuelSystem, AircraftHydraulics,
                                 CabinPressure, FlightControlSurfaces)
from .instrument_controls import AlertList, BatteryMonitor, GnssStatus
from .flight_instruments import DroneLinkStatus, HomeVector
from .flight_instruments import RadioAltimeter, RotorControlPositions, RotorTachometer, ShaftTorque
from .combo_box import ComboBox
from .button import Button
from .line_edit import LineEdit
from .radar import MarineRadar, WeatherRadar
from .situational_displays import AviationMapView, NauticalChartView, SyntheticVisionView
from .marine_instruments import Depth, MarineHeading, MarineSpeed, RateOfTurn, RudderAngle, SteeringMode
from .marine_instruments import BerthApproach, DockingVelocity, TunnelThruster
from .marine_instruments import MarineEngineVitals, MarineSwitchboard, PropulsionMonitor, TankLevelBank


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


class PrimaryFlightDisplay(LayerHost, Mosaic):
    """与经典六联表共享 FlightFrame。中间为姿态，两侧独立滚动，下方显示航向带。"""

    _title = "B02"
    _payload = FlightFrame
    _fields = SixPack._fields
    _instruments = SixPack._instruments
    _defaults = {"show_slip": True, "heading_span": 100, "show_pressure": True}
    _limits = {"heading_span": (20, 360)}

    def __init__(self, parent=None, *, clock=None):
        self._inspecting = False
        super().__init__(parent, clock=clock)

    def _arrange(self):
        for child in self._parts.values():
            child.hide()
        gap = T("layout.inline.gap")
        rect = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        h = rect.height()
        tape = max(74, rect.width()*.155)
        rate = max(74, rect.width()*.105)
        base = rect.adjusted(0, 0, 0, -min(64, h*.17))
        face = base.adjusted(tape + gap, 0, -tape-rate-gap*2, 0)
        self._slots = {
            "airspeed": QRectF(base.x(), base.y(), tape, base.height()),
            "attitude": face,
            "turn": QRectF(face.x(), face.bottom()-34, face.width(), 34),
            "baro_altitude": QRectF(face.right()+gap, base.y(), tape, base.height()),
            "climb": QRectF(base.right()-rate, base.y(), rate, base.height()),
            "heading": QRectF(rect.x(), base.bottom()+gap, rect.width(), rect.bottom()-base.bottom()-gap),
        }
        self.update()

    def _sync(self, now, previous, published):
        super()._sync(now, previous, published)
        self._schedule(now)
        self.update()

    def _schedule(self, now):
        ends = [c._channels.deadline for c in self._parts.values() if c._channels.deadline is not None]
        if self._channels.deadline is not None:
            ends.append(self._channels.deadline)
        self._channels.deadline = min(ends, default=None)
        super()._schedule(now)

    def mousePressEvent(self, event):
        if self._compact():
            return super().mousePressEvent(event)
        if event.button() == Qt.LeftButton:
            for key, rect in reversed(self._slots.items()):
                if rect.contains(event.position()):
                    self.set_focus_instrument(key)
                    self._inspecting = True
                    self.update()
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if self._compact():
            return super().keyPressEvent(event)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            self._inspecting = not self._inspecting and event.key() != Qt.Key_Escape
            self.update()
        else:
            super().keyPressEvent(event)

    def _tape(self, p, key, field, step, caption):
        part = self._parts[key]
        box = self._slots[key]
        value = part._value(field)
        label(p, QRectF(box.x(), box.y(), box.width(), 24),
              self._text(caption)+"  "+part._unit(field), "text.secondary", "sm", weight="medium")
        tape = box.adjusted(0, 28, 0, -34)
        if tape.isEmpty():
            return
        p.fillRect(tape, ink("bg.muted"))
        if value is None:
            label(p, tape, self._text(part.quality(field)), "text.secondary")
        else:
            tick = max(26, tape.height()/7)
            center = tape.center().y()
            with clipped(p, tape):
                for n in range(-5, 6):
                    v = (floor(value/step)+n) * step
                    if key == "airspeed" and v < 0:
                        continue
                    y = center + (value-v)/step*tick
                    p.setPen(pen("text.secondary"))
                    x = tape.right() if key == "airspeed" else tape.left()
                    p.drawLine(QPointF(x, y), QPointF(x+(-12 if key == "airspeed" else 12), y))
                    label(p, QRectF(tape.left()+10, y-12, tape.width()-20, 24), f"{v:g}",
                          "text.secondary", "md", weight="medium")
            self._window(p, QRectF(box.x(), center-18, box.width(), 36), f"{value:g}")
        if key == "baro_altitude" and self._config["show_pressure"]:
            text = part._format("pressure_mode")+" "+part._format("pressure_setting")
            label(p, QRectF(box.x()-6, box.bottom()-32, box.width()+12, 28), text, scale="sm")

    def _window(self, p, box, text):
        p.setBrush(ink("bg.elevated"))
        p.setPen(pen("text.primary", 1.5))
        p.drawRoundedRect(box, T("radius.sm"), T("radius.sm"))
        label(p, box, text, "text.primary", "title.md", weight="semibold")

    def _guidance_area(self):
        minimum = any(layer._title == "A21" and layer.is_visible() for layer in self.layers())
        return self._slots["attitude"].adjusted(0, 0, -60 if minimum else 0, 0)

    def _flight_face(self):
        rect = self._guidance_area().adjusted(0, 24, 0, -4)
        if any(v._title == "A18" and v.is_visible() for v in self.layers()):
            rect = rect.adjusted(0, 0, -42, -38)
        return disc(rect.center(), min(rect.width(), rect.height())/2)

    def _attitude(self, p):
        part = self._parts["attitude"]
        box = self._guidance_area()
        pitch, roll = [part._value(k, trusted=True) for k in ("pitch", "roll")]
        label(p, QRectF(box.x(), box.y(), box.width(), 23),
              self._text("pitch")+" "+part._format("pitch")+"     "+self._text("bank")+" "+part._format("roll"),
              "text.secondary", "sm", weight="medium")
        face = self._flight_face()
        if face.width() <= 8:
            return
        path = QPainterPath()
        path.addEllipse(face)
        with clipped(p, path):
            if pitch is None or roll is None:
                p.fillRect(face, ink("bg.muted"))
                label(p, face, self._text(part.quality("pitch" if pitch is None else "roll")))
            else:
                part._horizon(p, face, pitch, roll, circular=True)
        if self._config["show_slip"]:
            turn = self._parts["turn"]
            slip = turn._fraction("slip", "slip_span")
            track = QRectF(face.center().x()-48, face.bottom()-38, 96, 22)
            p.setPen(pen("text.secondary"))
            p.setBrush(ink("bg.base"))
            p.drawRoundedRect(track, 9, 9)
            if slip is not None:
                p.setBrush(ink("instrument.actual"))
                p.drawEllipse(disc(track.center()+QPointF(slip*39, 0), 6))
            else:
                label(p, track, self._text(turn.quality("slip")), scale="sm")

    def _rate(self, p):
        part = self._parts["climb"]
        box = self._slots["climb"]
        label(p, QRectF(box.x(), box.y(), box.width(), 24), self._text("vs"), "text.secondary", "sm")
        half = box.height()/2-48
        center = QPointF(box.x()+18, box.center().y()-14)
        span = part.config()["span"]
        if half < 12:
            return
        p.setPen(pen("instrument.grid", 1.5))
        p.drawLine(center-QPointF(0, half), center+QPointF(0, half))
        for i in range(-4, 5):
            y = center.y()-half*i/4
            p.setPen(pen("text.secondary"))
            p.drawLine(QPointF(center.x(), y), QPointF(center.x()+10, y))
            if i % 2 == 0:
                label(p, QRectF(center.x()+10, y-10, box.width()-28, 20), f"{i*span/4:g}",
                      "text.secondary", "xs")
        value = part._value("vertical_speed")
        if value is not None:
            y = center.y()-half * max(-1, min(1, value/span))
            marker(p, QPointF(center.x(), y), 270, 1, 6)
        text = part._number(value) if value is not None else self._text(part.quality("vertical_speed"))
        label(p, QRectF(box.x(), box.bottom()-52, box.width(), 24), text,
              "instrument.actual", "title.sm", weight="medium")
        label(p, QRectF(box.x(), box.bottom()-28, box.width(), 22), part._unit("vertical_speed"),
              "text.secondary", "sm")

    def _heading(self, p):
        box = self._slots["heading"]
        p.fillRect(box, ink("bg.muted"))
        part = self._parts["heading"]
        value = part._value("heading")
        if value is None:
            label(p, box, self._text(part.quality("heading")))
            return
        span = self._config["heading_span"]
        step = 10 if span <= 120 else 30
        with clipped(p, box):
            for i in range(-8, 9):
                angle = (floor(value/step) + i)*step
                x = box.center().x()+(angle-value)*box.width()/span
                p.setPen(pen("text.secondary"))
                p.drawLine(QPointF(x, box.y()), QPointF(x, box.y()+8))
                label(p, QRectF(x-24, box.center().y()-5, 48, 18), f"{angle%360:03d}",
                      "text.secondary", "sm")
        self._window(p, QRectF(box.center().x()-55, box.center().y()-18, 110, 36), part._format("heading"))

    def _draw(self, p, area):
        if self._compact():
            rows = sum(v.is_visible() and (v._title in ("A18", "A21") or
                       v._title == "R07" and v.is_active()) for v in self.layers())
            self._draw_compact(p, area.adjusted(0, 0, 0, -32*min(3, rows)))
            return
        self._tape(p, "airspeed", "ias", 10, "ias")
        self._tape(p, "baro_altitude", "altitude", self._parts["baro_altitude"].config()["tick_ft"], "alt")
        self._attitude(p)
        self._rate(p)
        self._heading(p)
        if self.hasFocus():
            p.setPen(pen("focus", 1.4, True))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self._slots[self._current])
        if self._inspecting:
            rect = QRectF(8, area.height()-66, area.width()-16, 58)
            p.fillRect(rect, ink("bg.elevated"))
            label(p, rect, self._summary(), "text.primary", "md", weight="medium")


class _TrafficInput(DataInstrument):
    """单个组合帧的 R06 交通报告。"""

    _payload = TargetBatch
    _title = "R06"
    _fields = {"source":"str","traffic":"record[]"}

    def _rows(self):
        source = self._value("source",trusted=True)
        if not source or self.data().meta.source not in ("",source):
            return
        for row in sequence(self._value("traffic",trusted=True)):
            if isinstance(row,Mapping):
                now = self._now()
                get = lambda k,t: member(row.get(k),t,now,trusted=True)[0]
                identifier = get("id","str")
                if identifier:
                    yield (identifier,get("bearing","deg"),get("range","nm"),get("relative_alt","ft"),
                           get("trend","str"),get("state","str"))


class _NavigationMap(EchoViewport, AviationMapView):
    """弧形视口与外部图源共用同一个中心，截取以本机为原点的前方扇面。"""

    _background_key = _background = None

    def _face(self):
        r = self._radius()
        y = self.height()*.83
        return QRectF(0,round(y-r),self.width(),2*r)

    def _radius(self):
        return max(1,round(min(self.width()*.46,self.height()*.72)))

    def _scale(self):
        return self._config["range_nm"]*1852/self._radius()

    def _direction(self):
        if self._config["orientation"]=="heading":
            panel = self.parent()
            if not isinstance(panel,NavigationDisplay) or not panel._aligned("map_data","heading"):
                return None
            return panel._true_heading()
        return super()._direction()

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            panel = self.parent()
            panel.setFocus(Qt.MouseFocusReason)
            nearby = []
            for i,pt in enumerate(self._route):
                out = self.project(pt)
                if out is not None and hypot(*(out-self._face().center()).toTuple())<=self._radius():
                    nearby.append(((out-event.position()).manhattanLength(),i))
            if nearby and min(nearby)[0]<=self._hit_size():
                panel._select(min(nearby)[1])
            return
        super().mousePressEvent(event)

    def wheelEvent(self,event):
        self.parent().wheelEvent(event)

    def _marks_key(self):
        panel = self.parent()
        if not panel._available("radar"):
            return None
        traffic = tuple(panel.instrument("traffic")._rows()) if panel._available("traffic") else ()
        return (self._direction(), panel._true_heading(), self._route, self._value("active_leg", trusted=True),
                panel._waypoint, panel._ids, traffic, self._surface_status,
                self._surface.cacheKey() if self._surface is not None else None)

    def _weather_axis(self, center, radius, angle):
        panel = self.parent()
        wx = panel.instrument("radar")
        if angle is None or not panel._available("radar"):
            return None
        sector = wx._value("sector", trusted=True)
        extent = wx._extent()
        return PolarView(center, radius*extent/self._config["range_nm"], extent,
                         panel._true_heading()-angle, False, float(sector[0]), float(sector[1]))

    def _backdrop(self, p, area, center, radius):
        p.fillRect(area, ink("instrument.scope"))
        if self._registration:
            path = QPainterPath()
            path.addEllipse(disc(center, radius))
            with clipped(p, path), clipped(p, self._coverage):
                p.setOpacity(.58)
                p.drawImage(self._face(), self._surface)

    def _surface_changed(self):
        self._background_key = self._background = self._painted_key = None
        super()._surface_changed()

    def _echo_layer(self):
        from .._instruments.echo_rhi import EchoLayer
        if self._details:
            return None
        center, radius = self._face().center(), self._radius()
        axis = self._weather_axis(center, radius, self._direction())
        if axis is None:
            return None
        dpr = self.devicePixelRatioF()
        key = (self.size(), dpr, self.isEnabled(), T("color.bg.base"), T("color.instrument.scope"),
               self._surface.cacheKey() if self._surface is not None else None)
        if key != self._background_key:
            image = QImage(self.size() * dpr, QImage.Format_RGBA8888_Premultiplied)
            if image.isNull():
                raise RuntimeError("无法分配导航图层")
            image.setDevicePixelRatio(dpr)
            image.fill(ink("bg.base"))
            with QPainter(image) as p:
                p.setRenderHint(QPainter.Antialiasing)
                if not self.isEnabled():
                    p.setOpacity(.6)
                area = QRectF(self.rect())
                with clipped(p, area.adjusted(2, 2, -2, -2)):
                    self._backdrop(p, area, center, radius)
            self._background_key, self._background = key, image
        wx = self.parent().instrument("radar")
        return EchoLayer(wx._grid, axis, QRectF(self.rect()), radius, self._background)

    def _weather(self, p, axis):
        wx = self.parent().instrument("radar")
        box = QRectF(self.rect())
        image = wx._grid.image(axis, box, self.devicePixelRatioF(), transparent_zero=True)
        p.save()
        p.setOpacity(.85)
        p.drawImage(box.topLeft(), image)
        p.restore()

    def _traffic(self,p,center,radius,angle):
        panel = self.parent()
        if not panel._available("traffic"):
            return
        for name,bearing,distance,alt,trend,state in panel.instrument("traffic")._rows():
            if bearing is None or distance is None or not 0<=distance<=self._config["range_nm"]:
                continue
            pos = polar(center,radius*distance/self._config["range_nm"],bearing+panel._true_heading()-angle)
            role = "instrument.draft" if state in ("RA","TA","warning") else "instrument.actual"
            p.setPen(pen(role,2))
            p.setBrush(ink("bg.elevated"))
            if state in ("TA","RA"):
                p.drawRect(disc(pos,6))
            else:
                marker(p,pos,0,-8,8,hollow=True,role=role)
            tag = self._text("blank") if alt is None else f"{round(alt/100):+03d}"
            tag += {"up":" ↑","down":" ↓","climb":" ↑","descend":" ↓"}.get(trend,"")
            label(p,QRectF(pos.x()+10,pos.y()-12,74,24),tag,role,"sm",align=Qt.AlignLeft,weight="semibold")

    def _path(self,p):
        panel = self.parent()
        current = self._value("active_leg",trusted=True)
        points = [self._screen(pt) for pt in self._route]
        for i,(a,b) in enumerate(zip(points,points[1:])):
            if a is not None and b is not None:
                p.setPen(pen("instrument.selected" if current==i else "text.secondary",
                             3 if current==i else 1.6))
                p.drawLine(a,b)
        for i,pos in enumerate(points):
            if pos is None:
                continue
            chosen = i==panel._waypoint
            role = "instrument.selected" if current is not None and i==current+1 else "text.primary"
            marker(p,pos,0,-6,6,hollow=True,role=role)
            if chosen:
                p.setPen(pen("focus",2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pos,10))
            label(p,QRectF(pos.x()+10,pos.y()-22,88,22),panel._key(i),role,"sm",align=Qt.AlignLeft,weight="medium")

    def _draw(self,p,area):
        panel = self.parent()
        center,r = self._face().center(),self._radius()
        angle = self._direction()
        main = self._config["range_nm"]
        if angle is None:
            p.fillRect(area, ink("instrument.scope"))
            label(p,area,self._text("map_no_direction"),"text.primary","title.sm")
            return
        weather = self._weather_axis(center, r, angle)
        if self._viewport is None or weather is None:
            self._backdrop(p, area, center, r)
        path = QPainterPath()
        path.addEllipse(disc(center,r))
        with clipped(p,path):
            if self._viewport is None and weather is not None:
                self._weather(p, weather)
            p.setPen(pen("instrument.grid",1,True))
            p.drawLine(center,polar(center,r,0))
            arc(p,center,r*.5,-90,180,"instrument.grid",1.2)
            label(p,disc(polar(center,r*.5,-74),20),f"{main/2:g}","text.primary","sm")
            if self._registration:
                with clipped(p,self._coverage):
                    self._path(p)
            self._traffic(p,center,r,angle)
            heading = panel._true_heading()
            if heading is not None:
                aircraft(p,center,15,heading-angle)
            else:
                p.setBrush(ink("bg.base"))
                p.setPen(pen("text.primary",2))
                p.drawEllipse(disc(center,5))
        arc(p,center,r,-80,160,"text.secondary",1.6)
        for mark in range(0,360,5):
            a = (mark-angle+180)%360-180
            if abs(a)>80:
                continue
            p.setPen(pen("text.secondary",1.4))
            p.drawLine(polar(center,r,a),polar(center,r-(11 if mark%20==0 else 5),a))
            if not mark%(20 if r>=156 else 40) and abs(a)>9:
                point = polar(center, r+14, a)
                point.setX(max(19, min(area.right()-19, point.x())))
                label(p,disc(point,17),f"{mark:03d}","text.primary","sm")
        label(p,QRectF(center.x()-62,1,124,29),f"{round(angle)%360:03d}"+self._text("unit.deg","°")+" "+
              self._text("ref.T","T"),"instrument.actual","title.md",weight="semibold")
        foot = area.adjusted(10,area.height()-30,-10,-4)
        label(p,foot,self._text("map_"+self._config["orientation"]),"text.secondary","sm",align=Qt.AlignLeft)
        label(p,foot,f"{main:g} "+self._text("unit.range","NM"),"text.primary","sm",align=Qt.AlignRight)
        if not self._registration or self._surface_status=="partial":
            label(p,foot.adjusted(86,0,-72,0),self._status(),"instrument.draft","sm",weight="medium")


class NavigationDisplay(Composite):
    """弧形导航显示。图面、航段、机载气象与交通各自判定基准和时效。"""

    waypoint_selected = Signal(str,arguments=["key"])
    _title = "B04"
    _fields = {"map_data":"R24","leg":"A29","heading":"A05","radar":"R01?","traffic":"R06?",
               "waypoint_ids":"str[]?"}
    _parts_spec = {"heading":Heading,"leg":FlightLegProgress,"radar":WeatherRadar,
                   "traffic":_TrafficInput,"map_data":_NavigationMap}
    _defaults = {"orientation":"heading_up","range_nm":40,"show_traffic":True,"show_weather":True,
                 "max_skew_ms":500}
    _choices = {"orientation":("heading_up","track_up","north_up")}
    _limits = {"range_nm":(.05,2048),"max_skew_ms":(0,86400000)}
    _preferred = (888,432)

    def __init__(self,parent=None,*,clock=None):
        self._waypoint = self._route_key = self._bearing = None
        self._ids = ()
        self._expanded = False
        super().__init__(parent,clock=clock)
        self._map_options()

    def set_provider(self,provider) -> None:
        """为内嵌航空移动地图设置图源，不改变气象、交通和活动航段。"""
        self._parts["map_data"].set_provider(provider)

    def _map_options(self):
        self._parts["map_data"].set_config(orientation=self._config["orientation"].removesuffix("_up"),
                                          range_nm=self._config["range_nm"],max_skew_ms=self._config["max_skew_ms"])

    def _configured(self,previous):
        self._map_options()
        super()._configured(previous)

    def _layout_parts(self):
        area = self.rect().adjusted(4,4,-4,-4)
        if self.width()>=626:
            area.setRight(area.right()-min(276,round(area.width()*.32)))
        else:
            area.setBottom(area.bottom()-(102 if self._expanded else 50))
        chart = self._parts["map_data"]
        chart.setGeometry(area)
        chart.show()
        chart.update()

    def _true_heading(self):
        part = self._parts.get("heading")
        if part and part._ref("heading")=="T" and self._aligned("heading"):
            value = self._field("heading","heading")
            if value is not None:
                return value%360

    def _available(self,key):
        if not self._config["show_weather" if key=="radar" else "show_traffic"]:
            return False
        if (self._true_heading() is None or not self._aligned("heading",key) or
                self.quality("map_data")=="valid" and not self._aligned("map_data",key)):
            return False
        if self._config["orientation"]=="track_up" and not self._aligned("map_data",key):
            return False
        if key=="radar":
            return self._parts[key]._grid is not None
        return self._field(key,"traffic") is not None

    def _after_sync(self):
        chart = self._parts["map_data"]
        ids = sequence(self._value("waypoint_ids",trusted=True))
        self._ids = tuple(member(v,"str",self._now(),trusted=True)[0] for v in ids)
        if (len(self._ids)!=len(chart._route) or not all(self._ids) or
                len(set(self._ids))!=len(self._ids)):
            self._ids = ()
        route = (chart._route,self._ids,self._field("map_data","surface_id"),self._field("map_data","cycle"))
        if self._route_key!=route:
            self._route_key = route
            self._waypoint = None
            self._expanded = False
            self._layout_parts()
        heading = self._true_heading()
        if self._bearing!=heading and chart.isVisible() and chart._config["orientation"]=="heading":
            if (chart._request_state is not None and chart._request_state.get("bearing")!=chart._direction()
                    or chart._request_state is None and chart.surface_status()=="map_no_direction" and heading is not None):
                chart.refresh_surface()
        self._bearing = heading
        chart.update()

    def _update_data(self):
        if self._updating_parts:
            return
        if self._details or self._layers or self.width() < 626:
            self.update()
            return
        # 图面由独立视口更新。右侧最多显示 8.7 行，每行上限 44，再留出边距。
        start = self._parts["map_data"].geometry().right()+1
        self.update(start, 0, self.width()-start, min(self.height(), 8+9*44))

    def _key(self,index):
        return self._ids[index] if self._ids else f"{index+1:02d}"

    def selected_waypoint(self) -> str | None:
        """正在查看的稳定航点键。未提供编号时使用从 01 开始的显示序号。"""
        return self._key(self._waypoint) if self._waypoint is not None else None

    def _select(self,index):
        if self._waypoint!=index:
            self._waypoint = index
            self._accessible()
            self.update()
            self._parts["map_data"].update()
            if index is not None:
                self.waypoint_selected.emit(self._key(index))

    def _gain(self,step):
        limits = self._limits["range_nm"]
        self.set_config(range_nm=min(limits[1],max(limits[0],self._config["range_nm"]*2**step)))

    def wheelEvent(self,event):
        if self.hasFocus() and event.angleDelta().y():
            self._gain(-1 if event.angleDelta().y()>0 else 1)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self,event):
        key = event.key()
        if key in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down):
            ids = [i for i,point in enumerate(self._parts["map_data"]._route) if point is not None]
            if ids:
                step = 1 if key in (Qt.Key_Right,Qt.Key_Down) else -1
                index = ids.index(self._waypoint)+step if self._waypoint in ids else (0 if step>0 else -1)
                self._select(ids[index%len(ids)])
        elif key in (Qt.Key_H,Qt.Key_N,Qt.Key_T):
            self.set_config(orientation={Qt.Key_H:"heading_up",Qt.Key_T:"track_up",Qt.Key_N:"north_up"}[key])
        elif key in (Qt.Key_Plus,Qt.Key_Equal,Qt.Key_Minus):
            self._gain(1 if key==Qt.Key_Minus else -1)
        elif key in (Qt.Key_Return,Qt.Key_Enter) and not event.isAutoRepeat():
            self._expanded = not self._expanded
            self._layout_parts()
            self._accessible()
            self.update()
        elif key==Qt.Key_Escape:
            if not self._expanded:
                self._select(None)
            self._expanded = False
            self._layout_parts()
            self.update()
        else:
            super().keyPressEvent(event)

    def _summary(self):
        return " · ".join(filter(None,(self.selected_waypoint(),super()._summary())))

    def _layer_text(self,key):
        child = self._parts[key]
        if self.quality(key)!="valid":
            return self._text(self.quality(key))
        if key=="map_data":
            return self._source(key) or child._format("surface_id")
        if not self._available(key):
            if not self._config["show_weather" if key=="radar" else "show_traffic"]:
                return self._text("off")
            if self._true_heading() is None:
                return self._text("map_no_direction")
            if key=="radar" and child._grid is None:
                return child._status()
            if key=="traffic" and self._field(key,"traffic") is None:
                return self._text(child.quality("traffic"))
            return self._text("time_skew")
        return self._source(key) or child._format("scan_id" if key=="radar" else "source")

    def _draw(self,p,area):
        chart = self._parts["map_data"]
        leg = self._parts["leg"]
        side = self.width()>=626
        box = area.adjusted(chart.width()+18,8,-12,-8) if side else area.adjusted(10,chart.height()+6,-10,-4)
        end = leg._format("end")
        remaining = leg._format("remaining")
        h = min(44,box.height()*.14) if side else 36
        def line(i,n=1):
            return QRectF(box.x(),box.y()+i*h,box.width(),h*n)
        if not side:
            if self._waypoint is not None and not self._expanded:
                end += "  /  "+self._key(self._waypoint)
            label(p,line(0),"  ·  ".join((self._name("leg"),end,remaining)),"instrument.selected",
                  "md",weight="semibold")
        else:
            label(p,line(0),self._name("leg"),"text.secondary","sm",align=Qt.AlignLeft)
            label(p,line(.8),end,"instrument.selected","title.lg",align=Qt.AlignLeft,weight="semibold")
            label(p,line(2),leg._name("remaining"),"text.secondary","sm",align=Qt.AlignLeft)
            label(p,line(2.8),remaining,"text.primary","title.lg",align=Qt.AlignLeft,weight="semibold")
            p.setPen(pen("border"))
            p.drawLine(line(4).topLeft(),line(4).topRight())
            for i,key in enumerate(("map_data","radar","traffic")):
                row = line(4+i*.85,.85)
                label(p,row.adjusted(0,0,-row.width()*.59,0),self._name(key),"text.secondary","sm",align=Qt.AlignLeft)
                label(p,row.adjusted(row.width()*.41,0,0,0),self._layer_text(key),
                      "text.primary","sm",weight="medium",align=Qt.AlignRight)
        if (side and self._waypoint is not None) or self._expanded:
            n = self._waypoint
            if n is None:
                n = self._field("map_data","active_leg")
                n = (n+1 if n is not None else 0)
            pos = chart._route[n] if 0<=n<len(chart._route) else None
            detail = "   ".join(coordinates(self,pos,"dm")) if pos else self._text("missing")
            name = self._key(n) if pos else self._text("blank")
            if side:
                y = line(6.7).y()
                rect = QRectF(box.x(),y,box.width(),min(2*h,box.bottom()-y))
            else:
                rect = line(1,1.5) if self._expanded else line(0)
            p.fillRect(rect,ink("primary.subtle"))
            label(p,rect.adjusted(4,0,-4,-rect.height()*.5 if self._expanded else 0),
                  self._text("nd_waypoint")+" · "+name,"text.primary","sm",weight="medium")
            if self._expanded:
                label(p,rect.adjusted(4,rect.height()*.50,-4,0),detail,"text.primary","sm")
        elif side:
            for name,bearing,_,_,_,state in self._parts["traffic"]._rows():
                if bearing is None and self._config["show_traffic"]:
                    label(p,line(6.6),name+" · "+self._text("no_bearing")+" · "+(state or ""),
                          "instrument.draft","sm",align=Qt.AlignLeft)
                    break


class EngineAlertDisplay(CanvasPanel, Composite):
    """按发动机编号查看配置的两个量尺。告警沿用集中列表的外部事件和确认记录。"""

    alert_selected = Signal(str,arguments=["event_id"])
    _title = "B08"
    _fields = {"engines": "A10", "phase": "str", "alerts": "C02"}
    _parts_spec = {"engines":EngineCluster,"alerts":AlertList}
    _defaults = {"engine_count":2,"primary":"N1","secondary":"EGT","limits":{},
                 "ranges":{"n1":(0,110),"egt":(0,1000),"oil":(0,150)}}
    _choices = {"primary":("N1","EGT","OIL"),"secondary":("N1","EGT","OIL")}
    _limits = {"engine_count":(1,16)}
    _preferred = (864,368)
    _minimum = (304,348)

    def __init__(self,parent=None,*,clock=None):
        self._open_event = self._open_engine = None
        super().__init__(parent,clock=clock)
        self._init_surface()

    def _validate_config(self,candidate):
        if type(candidate["engine_count"]) is not int or candidate["primary"]==candidate["secondary"]:
            raise ValueError("发动机数量为整数，主次通道须不同")
        for name in ("limits","ranges"):
            values = candidate[name]
            if not isinstance(values,Mapping) or values.keys()-{"n1","egt","oil"} or not all(
                    interval(item) for item in values.values()):
                raise ValueError("需要各通道的递增区间")
        if any(candidate[key].lower() not in candidate["ranges"] for key in ("primary","secondary")):
            raise ValueError("显示通道须有量程")

    def _configured(self,previous):
        self._parts["engines"].set_config(limits=self._config["limits"],columns=self._config["engine_count"])
        super()._configured(previous)

    def _after_sync(self):
        if self._open_engine not in self._parts["engines"]._index:
            self._open_engine = None
        if self._open_event not in self._parts["alerts"]._index:
            self._open_event = None

    def selected_alert(self) -> str | None:
        """返回正在查看的事件号。它不表示事件已确认。"""
        return self._parts["alerts"].selected_id()

    def selected_engine(self) -> str | None:
        """返回当前发动机编号。列重排时按编号保留选择。"""
        return self._parts["engines"].selected_id()

    def _event(self,key):
        part = self._parts["alerts"]
        if key in part._index:
            part.set_selected_id(key)
            self._open_event = key
            self._accessible()
            self.update()
            self.alert_selected.emit(key)

    def keyPressEvent(self,event):
        key = event.key()
        alerts,engines = self._parts["alerts"],self._parts["engines"]
        if key in (Qt.Key_Up,Qt.Key_Down):
            alerts._step(1 if key==Qt.Key_Down else -1)
            self._open_event = None
        elif key in (Qt.Key_Left,Qt.Key_Right):
            engines._step(1 if key==Qt.Key_Right else -1)
            self._open_engine = engines.selected_id() if self._open_engine else None
        elif key in (Qt.Key_Return,Qt.Key_Enter) and not event.isAutoRepeat():
            self._event(alerts.selected_id())
            return
        elif key in (Qt.Key_Space,Qt.Key_F2) and not event.isAutoRepeat():
            self._open_engine = engines.selected_id() if not self._open_engine else None
        elif key==Qt.Key_Escape:
            self._open_event = self._open_engine = None
        else:
            return super().keyPressEvent(event)
        self._accessible()
        self.update()

    def _layout(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap,gap,-gap,-gap)
        if area.width()<610:
            h = min(184,area.height()*.39)
            return area.adjusted(0,h+gap,0,0),area.adjusted(0,0,0,h-area.height())
        x = area.width()*.56
        return area.adjusted(0,0,x-area.width()-gap,0),area.adjusted(x,0,0,0)

    def _columns(self,area):
        engines = self._parts["engines"]
        keys = tuple(engines._index)
        if not keys:
            return {}
        count = max(1,min(len(keys),int(area.width()/148),self._config["engine_count"]))
        index = keys.index(engines.selected_id())
        start = min(len(keys)-count,index//count*count)
        w = area.width()/count
        return {key:QRectF(area.left()+w*i+2,area.top(),w-4,area.height()-30)
                for i,key in enumerate(keys[start:start+count])}

    def _rows(self,area):
        alerts = self._parts["alerts"]
        keys = alerts._ordered()
        if not keys:
            return {}
        line = min(32,area.height()*.22)
        available = area.height()-line
        capacity = min(len(keys),max(2,int(available/56)))
        selected = keys.index(alerts.selected_id())
        first = max(1,min(len(keys)-capacity+1,selected-capacity+2))
        visible = keys[:1]+keys[first:first+capacity-1]
        h = min(88,available/len(visible))
        return {key:QRectF(area.left(),area.top()+line+h*i,area.width(),h) for i,key in enumerate(visible)}

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            engines,alerts = self._layout()
            for key,box in self._columns(engines).items():
                if box.contains(event.position()):
                    self._parts["engines"].set_selected_id(key)
                    self._open_engine = None if self._open_engine==key else key
                    self._accessible()
                    self.update()
                    return
            if (len(self._columns(engines))<len(self._parts["engines"]._index)
                    and engines.contains(event.position()) and event.position().y()>=engines.bottom()-30):
                self._parts["engines"]._step(-1 if event.position().x()<engines.center().x() else 1)
                self._open_engine = None
                self._accessible()
                self.update()
                return
            part = self._parts["alerts"]
            if (len(part._index)>len(self._rows(alerts)) and alerts.contains(event.position())
                    and event.position().y()<alerts.top()+min(32,alerts.height()*.22)):
                part._step(-1 if event.position().x()<alerts.right()-52 else 1)
                self._open_event = None
                self._accessible()
                self.update()
                return
            for key,box in self._rows(alerts).items():
                if box.contains(event.position()):
                    self._event(key)
                    return
        super().mousePressEvent(event)

    @staticmethod
    def _gauge_geometry(box):
        radius = max(1, min(box.width()*.42, (box.height()-86)*.56))
        center = QPointF(box.center().x(), box.top()+35+(box.height()-84)*.60)
        return center, radius

    def _update_data(self):
        if self._updating_parts:
            return
        engine, alerts = self._layout()
        columns = self._columns(engine)
        if not columns or self._open_engine or engine.height() < 320 or self.width() < 680:
            self._update_marks(None)
            return
        # 弧表、二级量尺、阶段和当前告警行随输入变化。编号、页码或选中列变化时整页重画。
        boxes = [engine.adjusted(0, engine.height()-90, 0, 2)]
        for box in columns.values():
            center, r = self._gauge_geometry(box)
            boxes.append(disc(center, r+10))
            boxes.append(QRectF(box.x(), center.y()-20, box.width(), 52))
        rows = self._rows(alerts)
        if rows:
            bottom = max(row.bottom() for row in rows.values())
            boxes.append(QRectF(alerts.left()-2, alerts.top()-2, alerts.width()+4, bottom-alerts.top()+6))
        else:
            boxes.append(alerts)
        block = self._parts["engines"]
        self._update_marks((tuple(columns), block.selected_id(), len(block._index)), *boxes)

    def _display_engine(self,p,box,key):
        engine = self._parts["engines"]
        w,h = box.width(),box.height()
        active = engine.selected_id()==key
        p.setBrush(ink("bg.muted" if active else "bg.base"))
        p.setPen(pen("instrument.actual" if active else "border",1.5 if active else 1))
        p.drawRoundedRect(box,T("radius.md"),T("radius.md"))
        title = self._text("engine")+" "+key
        label(p,QRectF(box.left(),box.top(),w,28),title,"text.primary","md",weight="semibold")
        if self._open_engine==key:
            height = (h-30)/3
            for i,field in enumerate(("n1","egt","oil")):
                a = self._config["limits"].get(field)
                limits = f"{a[0]:g} – {a[1]:g}" if a else self._text("blank")
                row = QRectF(box.x()+2,box.y()+28+i*height,w-4,height/2)
                label(p,row,engine._name(field)+" · "+limits,"text.secondary","sm")
                label(p,row.translated(0,height/2),engine._reading(key,field),"text.primary","sm",weight="semibold")
            return
        first,second = (self._config[k].lower() for k in ("primary","secondary"))
        def trusted(field):
            value,state = engine._at(key,field)
            return value if state=="valid" else None
        def limit(field):
            return self._config["limits"].get(field,(None,None))[1]
        center, r = self._gauge_geometry(box)
        gauge(p,center,r,trusted(first),*self._config["ranges"][first],limit=limit(first),start=-118,
              sweep=236,count=20,major=4,zone=True)
        label(p,QRectF(box.x(),center.y()-15,w,26),engine._reading(key,first),"text.primary",
              "title.lg" if r>80 else "md",weight="semibold")
        label(p,QRectF(box.x(),center.y()+9,w,18),self._text("channel."+first,first.upper()),"text.secondary","sm")
        row = QRectF(box.left()+12,box.bottom()-49,w-24,24)
        label(p,row.adjusted(0,0,-(w-24)*.66,0),self._text("channel."+second,second.upper()),
              "text.secondary","sm",align=Qt.AlignLeft)
        label(p,row.adjusted((w-24)*.34,0,0,0),engine._reading(key,second),"text.primary",
              "sm",align=Qt.AlignRight,weight="medium")
        rail(p,QRectF(row.left(),box.bottom()-19,row.width(),7),trusted(second),
             *self._config["ranges"][second],filled=True,limit=limit(second))

    def _draw(self,p,area):
        engine,alerts = self._layout()
        block = self._parts["engines"]
        if not block._index:
            label(p,engine,self._text(self.quality("engines") if self.quality("engines")!="valid" else "empty"),
                  "text.secondary")
        for key,box in self._columns(engine).items():
            self._display_engine(p,box,key)
        phase = self._name("phase")+"   "+self._format("phase")
        if len(block._index)!=self._config["engine_count"]:
            phase += f'   ·   {len(block._index)} / {self._config["engine_count"]}'
        if len(self._columns(engine))<len(block._index):
            index = tuple(block._index).index(block.selected_id())+1
            phase = f"‹      {phase}   ·   {index}/{len(block._index)}      ›"
        label(p,QRectF(engine.left(),engine.bottom()-30,engine.width(),30),phase,"text.secondary","sm")
        a = self._parts["alerts"]
        title = QRectF(alerts.left(),alerts.top(),alerts.width(),min(32,alerts.height()*.22))
        label(p,title,self._name("alerts")+"   "+str(len(a._index)),"text.primary","md",align=Qt.AlignLeft,
              weight="semibold")
        if not a._index:
            state = a._summary() if self.quality("alerts")=="valid" else self._text(self.quality("alerts"))
            label(p,alerts,state,"text.secondary")
        for key,row in self._rows(alerts).items():
            if key==a.selected_id():
                p.fillRect(row,ink("primary.subtle"))
            if self._open_event==key:
                row = row.adjusted(8,0,-8,0)
                top = row.adjusted(0,0,0,-row.height()/2)
                label(p,top," · ".join((key,a._row_text(key,"source"),a._row_text(key,"title"))),
                      "text.primary","sm",align=Qt.AlignLeft,weight="medium")
                stamps = (a._timestamp(key,"raised"),a._timestamp(key,"ack"),a._timestamp(key,"cleared"))
                label(p,top.translated(0,top.height()),"  ·  ".join(stamps),"text.secondary","sm",align=Qt.AlignLeft)
            else:
                a._draw_row(p,row.adjusted(3,0,-4,0),key,key==a.selected_id())
        if len(a._index)>len(self._rows(alerts)):
            idx = a._ordered().index(a.selected_id())+1
            label(p,title,f"‹  {idx}/{len(a._index)}  ›","text.secondary","sm",align=Qt.AlignRight)


class _BridgeTargets(DataInstrument):
    """面板一帧内的一组 R03。复合键始终带来源，重复编号不能作为联动依据。"""

    _title = "R03"
    _payload = TargetBatch
    _fields = {"tracks":"record[]","source":"str"}

    def __init__(self,parent=None,*,clock=None):
        self.rows = {}
        super().__init__(parent,clock=clock)

    def _changed(self,previous):
        self.rows = {}
        source = self._value("source",trusted=True)
        if not source or self.data().meta.source not in ("",source):
            return
        duplicate = set()
        for item in sequence(self._value("tracks",trusted=True)):
            if not isinstance(item,Mapping):
                continue
            identifier = member(item.get("id"),"str",self._now(),trusted=True)[0]
            key = (source,identifier)
            if key in self.rows:
                duplicate.add(key)
            if identifier:
                self.rows[key] = item
        for key in duplicate:
            self.rows.pop(key,None)

    def point(self,key):
        row = self.rows.get(key)
        if not row or self._channels.readings["tracks"].reference not in ("","WGS84"):
            return None
        at = row.get("pos")
        if getattr(at,"reference","") in ("","WGS84"):
            return member(at,"point",self._now(),trusted=True)[0]


class _BridgeMarks(Layer):
    """雷达和海图由各自的视口执行相同地理位置的投影。"""

    _hosts = ("R02","R14")

    def __init__(self,key):
        super().__init__()
        self.key = key

    def _symbols(self):
        host = self._host()
        panel = host.parent()
        if not isinstance(panel, BridgeDisplay):
            return
        axis = panel._track_axis(self.key)
        if axis is None:
            return
        if self.key == "radar":
            origin, factor = -axis.angle, axis.radius/axis.extent
        else:
            origin, factor = axis.bearing, 1852/axis.meters_per_pixel
        minutes = panel._config["vector_minutes"]
        now = self._now()
        for key, entry in panel.instrument("tracks").rows.items():
            pos = panel._target_at(self.key, key, axis)
            if pos is None:
                continue
            selected = panel._marked(self.key, key)
            lost = entry.get("state") in ("lost", "sleeping")
            course = member(entry.get("course"), "deg", now, trusted=True)[0]
            speed = member(entry.get("speed"), "kt", now, trusted=True)[0]
            rotation = course-origin if course is not None else 0
            length = None
            if course is not None and speed is not None and 0 <= speed <= 1.e5 and not lost:
                length = min(host.width(), factor*speed*minutes/60)
            yield key, pos, selected, lost, rotation, length

    def _paint_key(self):
        # 以实际屏幕符号为准。大目标集直接重绘，不维护第二份无界列表。
        panel = self._host().parent()
        if not isinstance(panel, BridgeDisplay) or len(panel.instrument("tracks").rows) > 64:
            return None
        return tuple(self._symbols())

    def _paint(self, p):
        host = self._host()
        for key, pos, selected, lost, rotation, length in self._symbols():
            role = "text.secondary" if lost else "instrument.actual" if key[0].upper() == "AIS" else "text.primary"
            p.setPen(pen(role, 2, lost))
            p.setBrush(ink("bg.base", .92))
            if length is not None:
                p.drawLine(pos, polar(pos, length, rotation))
            if key[0].upper()=="AIS":
                from PySide6.QtGui import QPolygonF
                p.drawPolygon(QPolygonF([polar(pos,10,rotation+a) for a in (0,140,220)]))
            else:
                p.drawEllipse(disc(pos,6))
            if lost:
                p.drawLine(pos-QPointF(6,6),pos+QPointF(6,6))
            if selected:
                p.setPen(pen("instrument.draft",2.5))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pos,13))
            if selected or host.width()>=300:
                x = pos.x()+14 if pos.x()<host.width()-84 else pos.x()-84
                tag = QRectF(x,max(36,min(host.height()-60,pos.y()-20)),70,22)
                p.fillRect(tag,ink("bg.base",.88))
                label(p,tag,key[1],"instrument.draft" if selected else role,"sm",weight="medium")

    def _input(self,event):
        if event.type()!=QEvent.MouseButtonPress or event.button()!=Qt.LeftButton:
            return False
        host = self._host()
        panel = host.parent()
        if not isinstance(panel,BridgeDisplay):
            return False
        axis = panel._track_axis(self.key)
        if axis is None:
            return False
        nearest = None
        for key in panel.instrument("tracks").rows:
            pos = panel._target_at(self.key, key, axis)
            if pos is not None:
                hit = hypot(*(pos-event.position()).toTuple()), key
                if nearest is None or hit < nearest:
                    nearest = hit
        if nearest and nearest[0] <= host._hit_size()/2:
            panel._select(nearest[1],self.key)
            return True
        return False


class BridgeDisplay(Composite):
    """以同一面板时钟组合船舶雷达、外部海图、来源目标、操船和告警。"""

    target_selected = Signal(str,str,arguments=["source","track_id"])
    _title = "B10"
    _fields = {"conning": "B03", "radar": "R02?", "tracks": "R03", "chart": "R14?", "selected": "str?", "alerts": "C02"}
    _parts_spec = {"conning":ConningDisplay,"radar":MarineRadar,"chart":NauticalChartView,
                   "tracks":_BridgeTargets,"alerts":AlertList}
    _defaults = {"layout":"split","link_targets":True,"show_heading":True,
                 "max_skew_ms":500,"max_position_delta_m":100,"vector_minutes":6}
    _choices = {"layout":("split","radar","chart")}
    _limits = {"max_skew_ms":(0,86400000),"max_position_delta_m":(0,1.e6),"vector_minutes":(0,1440)}
    _preferred = (1040,496)
    _minimum = (338,352)

    def __init__(self,parent=None,*,clock=None):
        self._selection = self._selection_side = self._previous_request = None
        self._active_view = "radar"
        self._inspecting = False
        super().__init__(parent,clock=clock)
        for key in ("radar","chart"):
            self._parts[key].add_layer(_BridgeMarks(key))

    def set_provider(self,provider) -> None:
        """接入海图图源。无图时仍能独立查看雷达、目标、船舶读数和事件。"""
        self._parts["chart"].set_provider(provider)

    def active_view(self) -> str:
        """返回当前单图模式显示的视口或双图模式的键盘目标。"""
        return self._active_view

    def set_active_view(self,key: str) -> None:
        """切换单图视口，双图下只选择当前操作对象。"""
        self._check_thread()
        if key not in ("radar","chart"):
            raise ValueError("未知视图")
        self._active_view = key
        self._layout_parts()
        self.update()

    def _split(self):
        return self._config["layout"]=="split" and self.width()>=772

    def _layout_parts(self):
        margin = T("layout.inline.gap")
        narrow = self.width()<574
        head = 76 if narrow else 48
        width = self.width()-2*margin
        side = not narrow and (not self._split() or self.width()>=884)
        h = self.height()-head-margin-(0 if side else 54)
        info = min(236,max(168,round(width*.21))) if side else 0
        self._info_box = (QRectF(self.width()-margin-info,head,info,h) if side else
                          QRectF(margin,head+h,width,54))
        w = width-info-(margin if side else 0)
        if self._split():
            w = (w-margin)//2
        for i,key in enumerate(("radar","chart")):
            part = self._parts[key]
            show = self._split() or self._active_view==key
            if show:
                x = margin+i*(w+margin) if self._split() else margin
                part.setGeometry(x,head,max(1,w),max(1,h))
            part.setVisible(show)
            part.update()

    def _configured(self,previous):
        if previous["layout"]!=self._config["layout"] and self._config["layout"]!="split":
            self._active_view = self._config["layout"]
        super()._configured(previous)

    def _deliver(self, key, child, payload):
        if key not in ("radar", "chart"):
            return super()._deliver(key, child, payload)
        # 目标和航迹可能排在图面之后。保留质量事件，同一帧只在选中项确定后做一次符号投影。
        previous = child._defer_data_update
        child._defer_data_update = True
        try:
            super()._deliver(key, child, payload)
        finally:
            child._defer_data_update = previous

    def _update_data(self):
        if self._updating_parts:
            return
        box = self._info_box
        if self._details or self._layers or box.height() < 100 or not self._running():
            self._last_data_region = None
            self.update()
            return
        previous = self._last_data_region
        alert, rows = self._alert_line(), self._readouts()
        current = self._panel_content(alert, rows)
        self._last_data_region = current
        if previous is None or previous[0] != current[0]:
            self.update()
            return
        # 告警事件仍全部交付。只在可见文字有变化时重画对应栏位，避免与雷达合成整块屏幕。
        dirty = QRegion()
        if alert != previous[1]:
            dirty |= QRegion(222, 3, self.width()-228, 40)
        h = min(92, box.height()/len(rows))
        for i, row in enumerate(rows):
            if row != previous[2][i]:
                dirty |= QRectF(box.x(), box.y()+h*i-2, box.width(), h+4).toAlignedRect()
        if not dirty.isEmpty():
            self.update(dirty)

    def _panel_content(self, alert, rows):
        layout = self.size(), self.devicePixelRatioF(), self._info_box, self._active_view, len(rows)
        return layout, alert, rows

    def _after_sync(self):
        rows = self._parts["tracks"].rows
        supplied = self._value("selected",trusted=True)
        source = self._field("tracks","source")
        req = (source,supplied,any(":".join(key)==supplied for key in rows))
        if req!=self._previous_request:
            self._selection = None
        if self._selection not in rows:
            self._selection = None
            if supplied and req!=self._previous_request:
                matches = [key for key in rows if ":".join(key)==supplied]
                if len(matches)==1:
                    self._selection = matches[0]
                    self._selection_side = self._active_view
        self._previous_request = req
        self._parts["radar"].update()
        self._parts["chart"]._update_data()

    def selected_target(self) -> tuple | None:
        """返回来源和目标编号的复合键。未匹配或已取消时为空。"""
        return self._selection

    def _select(self,key,side):
        changed = key!=self._selection or side!=self._selection_side
        self._selection,self._selection_side = key,side
        self._active_view = side
        self._accessible()
        for name in ("radar","chart"):
            self._parts[name].update()
        self.update()
        if changed and key is not None:
            self.target_selected.emit(*key)

    def _coincident(self):
        if not self._aligned("radar","chart","tracks"):
            return False
        radar,chart = self._parts["radar"],self._parts["chart"]
        a,b = radar._own(),chart._own()
        if (not a or not b or not radar.geographic_available() or
                (not chart.isHidden() and not chart.map_transform()) or
                radar._channels.readings["own"].reference not in ("","WGS84")):
            return False
        diff = east_north(a,b)
        return diff is not None and hypot(*diff)<=self._config["max_position_delta_m"]

    def _marked(self,view,key):
        if key!=self._selection:
            return False
        if view==self._selection_side:
            return True
        return self._config["link_targets"] and self._coincident()

    def target_position(self,view: str,source: str,track_id: str) -> QPointF | None:
        """返回指定子视口中的逻辑像素坐标。无覆盖、错时、基准不同均返回空。"""
        if view not in ("radar","chart"):
            raise ValueError("未知视图")
        axis = self._track_axis(view)
        if axis is not None:
            return self._target_at(view, (source, track_id), axis)

    def _track_axis(self, view):
        """绘制和拾取各自校验本批目标，不跨帧缓存时效和坐标。"""
        if not self._aligned("tracks", view):
            return None
        part = self._parts[view]
        if view == "chart":
            return part.map_transform()
        if part._channels.readings["own"].reference in ("", "WGS84") and part.geographic_available():
            return part._axis()

    def _target_at(self, view, key, axis):
        part = self._parts[view]
        point = self._parts["tracks"].point(key)
        if point is None:
            return None
        if view=="chart":
            return part.project(point)
        pos = part._project_position(point, axis)
        if hypot(*(pos-axis.center).toTuple()) <= axis.radius:
            return pos

    def _tabs(self):
        line = self._hit_size()
        return {name:QRectF(8+i*100,3,96,line) for i,name in enumerate(("radar","chart"))}

    def eventFilter(self,obj,event):
        if event.type()==QEvent.MouseButtonPress:
            for key in ("radar","chart"):
                if obj is self._parts.get(key):
                    self._active_view = key
                    self.setFocus(Qt.MouseFocusReason)
                    self.update()
                    break
        return super().eventFilter(obj,event)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            for key,box in self._tabs().items():
                if box.contains(event.position()):
                    self.set_active_view(key)
                    return
            if self._info_box.contains(event.position()):
                self._inspecting = not self._inspecting
                self.update()
                return
        super().mousePressEvent(event)

    def keyPressEvent(self,event):
        key = event.key()
        if key in (Qt.Key_Up,Qt.Key_Down):
            ids = tuple(self._parts["tracks"].rows)
            if ids:
                step = -1 if key==Qt.Key_Up else 1
                i = ids.index(self._selection)+step if self._selection in ids else (0 if step>0 else -1)
                self._select(ids[i%len(ids)],self._active_view)
        elif key in (Qt.Key_Left,Qt.Key_Right):
            self.set_active_view("radar" if key==Qt.Key_Left else "chart")
        elif key==Qt.Key_Escape:
            self._inspecting = False
            self._select(None,self._active_view)
        elif key in (Qt.Key_Enter,Qt.Key_Return):
            self._inspecting = not self._inspecting
            self.update()
        elif key in (Qt.Key_Plus,Qt.Key_Equal,Qt.Key_Minus,Qt.Key_Home):
            self._parts[self._active_view].keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def _alert_line(self):
        alerts = self._parts["alerts"]
        keys = alerts._ordered()
        if self.quality("alerts")!="valid":
            return self._name("alerts")+" · "+self._text(self.quality("alerts"))
        if not keys:
            return self._name("alerts")+" · "+alerts._summary()
        count = sum(alerts._at(k,"ack","datetime")[1]=="missing" for k in keys)
        k = keys[0]
        return "  ·  ".join((f'{count} '+self._text("ack_needed"),alerts._level(k),alerts._row_text(k,"title")))

    def _measure(self):
        if self._selection is None:
            return self._text("blank")
        point = self._parts["tracks"].point(self._selection)
        side = self._selection_side
        own = self._parts[side]._own()
        if (not own or not point or not self._aligned("tracks",side) or
                self._parts[side]._channels.readings["own"].reference not in ("","WGS84")):
            return self._text("blank")
        v = east_north(own,point)
        if not v:
            return self._text("blank")
        angle = f'{round(degrees(atan2(*v)))%360:03d}'+self._text("unit.deg","°")+" "+self._text("ref.T")
        return (angle if hypot(*v)>.001 else self._text("blank"))+f'   {hypot(*v)/1852:.2f} '+self._text("unit.NM")

    def _readouts(self):
        conning = self._parts["conning"]
        if self._selection:
            name = " · ".join(self._selection)
        else:
            name = self._text("blank")
        values = [(self._name("selected"),name),(self._text("bridge_bearing"),self._measure())]
        fields = [("speed","speed_over_ground")]
        if self._config["show_heading"]:
            fields.insert(0,("heading","heading"))
        if self._inspecting:
            fields += [("turn","rate_of_turn"),("rudder","actual"),("depth","depth")]
        for part,field in fields:
            child = conning.instrument(part)
            text = child._format(field)
            if part=="heading" and child._value("heading",trusted=True) is not None:
                text = f'{round(child._value("heading"))%360:03d}'+child._unit("heading")+" "+child._ref(field)
            values.append((child._name(field),text))
        return values

    def _summary(self):
        if not self._parts:
            return ""
        return self._alert_line()+" · "+" · ".join(" ".join(item) for item in self._readouts())

    def _draw(self,p,area):
        tabs = self._tabs()
        for key,box in tabs.items():
            chosen = key==self._active_view
            p.setBrush(ink("primary.subtle" if chosen else "bg.muted"))
            p.setPen(pen("focus" if chosen else "border"))
            p.drawRoundedRect(box,T("radius.sm"),T("radius.sm"))
            label(p,box,self._name(key),"text.primary","sm",weight="medium")
        rect = (QRectF(8,44,area.width()-16,28) if area.width()<574
                else QRectF(224,5,area.width()-232,36))
        p.fillRect(rect,ink("bg.muted"))
        alert = self._alert_line()
        label(p,rect.adjusted(6,0,-6,0),alert,"instrument.draft","sm",
              align=Qt.AlignRight,weight="medium")
        box = self._info_box
        rows = self._readouts()
        self._last_data_region = self._panel_content(alert, rows)
        if box.height()<100:
            first = "  ·  ".join(v for _,v in rows[:2])
            rest = "  ·  ".join(v for _,v in rows[2:])
            label(p,box.adjusted(0,0,0,-26),first,"instrument.draft","sm",weight="semibold")
            label(p,box.adjusted(0,26,0,0),rest,"text.primary","sm")
        else:
            h = min(92,box.height()/len(rows))
            for i,(name,value) in enumerate(rows):
                row = QRectF(box.x()+4,box.top()+h*i,box.width()-8,h)
                p.setPen(pen("border"))
                p.drawLine(row.bottomLeft(),row.bottomRight())
                label(p,row.adjusted(0,0,0,-h*.54),name,"text.secondary","sm",align=Qt.AlignLeft)
                label(p,row.adjusted(0,h*.4,0,0),value,"instrument.draft" if not i else "text.primary",
                      "title.sm" if h>=58 else "sm",align=Qt.AlignLeft,weight="semibold")


class AircraftSystemsDisplay(Composite):
    """燃油、液压、电气、飞控和增压的只读系统总览。页面和选择不改变设备状态。"""

    device_selected = Signal(str, arguments=["device_id"])
    _title = "B09"
    _fields = {"page": "str", "fuel": "A38?", "controls": "A41?", "pressure": "A42?", "hydraulic": "A43?", "electric": "A44?", "focus": "str?", "load": "pct?", "faults": "str[]?"}
    _parts_spec = {"fuel": AircraftFuelSystem, "hydraulic": AircraftHydraulics,
                   "electric": AircraftElectrical, "controls": FlightControlSurfaces,
                   "pressure": CabinPressure}
    _pages = {"FUEL": "fuel", "HYD": "hydraulic", "ELEC": "electric",
              "FCTL": "controls", "PRESS": "pressure"}
    _defaults = {"show_bus_labels": True, "highlight_path": True}
    _preferred = (916, 436)
    _minimum = (326, 350)

    def __init__(self, parent=None, *, clock=None):
        self._page = "FUEL"
        self._focus_request = None
        self._inspect = self._bus = False
        super().__init__(parent, clock=clock)
        for part in self._parts.values():
            if hasattr(part, "selection_changed"):
                part.selection_changed.connect(self._device)

    def active_page(self) -> str:
        """当前系统页键。"""
        return self._page

    def set_active_page(self, key: str) -> None:
        """切换系统页。每个子系统保留自己的设备选择。"""
        self._check_thread()
        if key not in self._pages:
            raise KeyError(key)
        if self._page != key:
            self._page = key
            self._bus = self._inspect = False
            self._layout_parts()
            self._accessible()
            self.update()

    def _part(self):
        return self._parts.get(self._pages[self._page])

    def selected_device(self) -> str | None:
        """当前选中设备或母线的编号。"""
        part = self._part()
        if part is None or not hasattr(part, "selected_id"):
            return None
        key = part.selected_id()
        if key and self._bus and self._page == "ELEC":
            ids = part.config()["bus_ids"]
            i = part._index[key]
            if i < len(ids):
                return ids[i]
        return key

    def _device(self, key):
        if self.sender() is self._part():
            self._accessible()
            self.update()
            self.device_selected.emit(self.selected_device() or key)

    def _after_sync(self):
        request = (self._value("page", trusted=True), self._value("focus", trusted=True))
        if self.frame() is None:
            self._bus = self._inspect = False
            self._focus_request = None
        elif request != self._focus_request:
            self._focus_request = request
            page, key = request
            if page in self._pages:
                self.set_active_page(page)
                part = self._part()
                self._bus = False
                if key in getattr(part, "_index", {}):
                    part.set_selected_id(key)
                elif key and page == "ELEC":
                    buses = part.config()["bus_ids"]
                    if key in buses:
                        for source, i in part._index.items():
                            if i == buses.index(key):
                                self._bus = True
                                part.set_selected_id(source)
                                break
        self._layout_parts()

    def _tabs(self):
        gap = T("layout.inline.gap")
        step = (self.width()-2*gap)/len(self._pages)
        return {k: QRectF(gap+i*step, 4, step, 36) for i, k in enumerate(self._pages)}

    def _layout_parts(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, 48, -gap, -gap)
        side = self.width() >= 682
        if side:
            w = min(300, area.width()*.32)
            self._info_box = QRectF(area.right()-w, area.top(), w, area.height())
            self._diagram = area.adjusted(0, 0, -w-gap, 0)
        else:
            h = 114 if self._inspect else 66
            self._info_box = QRectF(area.x(), area.bottom()-h, area.width(), h)
            self._diagram = area.adjusted(0, 0, 0, -h-gap)
        for name, part in self._parts.items():
            show = name == self._pages[self._page] and name != "electric"
            if show:
                part.setGeometry(self._diagram.toRect())
            part.setVisible(show)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and obj is self._part():
            self.setFocus(Qt.MouseFocusReason)
        return super().eventFilter(obj, event)

    def _branches(self):
        part = self._parts["electric"]
        keys = tuple(part._index)
        if not keys:
            return {}
        count = min(len(keys), max(1, int(self._diagram.width()/210)))
        start = min(len(keys)-count, keys.index(part.selected_id())//count*count)
        w = self._diagram.width()/count
        return {k: QRectF(self._diagram.x()+i*w, self._diagram.y(), w, self._diagram.height())
                for i, k in enumerate(keys[start:start+count])}

    def _select_electric(self, key, bus):
        part = self._parts["electric"]
        bus = bus and part._index[key] < len(part.config()["bus_ids"])
        before = self.selected_device()
        self._bus = bus
        if key != part.selected_id():
            part.set_selected_id(key)
        elif self.selected_device() != before:
            self._accessible()
            self.update()
            self.device_selected.emit(self.selected_device())

    def _toggle_info(self):
        self._inspect = not self._inspect
        self._layout_parts()
        self._accessible()
        self.update()

    def keyPressEvent(self, event):
        key = event.key()
        part = self._part()
        if key in (Qt.Key_PageDown, Qt.Key_PageUp):
            pages = tuple(self._pages)
            step = 1 if key == Qt.Key_PageDown else -1
            self.set_active_page(pages[(pages.index(self._page)+step) % len(pages)])
        elif key in (Qt.Key_Return, Qt.Key_Enter) or (key == Qt.Key_Escape and self._inspect):
            self._toggle_info()
        elif key in (Qt.Key_Up, Qt.Key_Down) and self._page == "ELEC" and part.selected_id():
            self._select_electric(part.selected_id(), key == Qt.Key_Down)
        elif key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right) and hasattr(part, "_step"):
            part._step(1 if key in (Qt.Key_Right, Qt.Key_Down) else -1)
        elif key != Qt.Key_Escape:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            point = event.position()
            for key, box in self._tabs().items():
                if box.contains(point):
                    self.set_active_page(key)
                    return
            if self._info_box.contains(point):
                self._toggle_info()
                return
            if self._page == "ELEC":
                for key, box in self._branches().items():
                    if box.contains(point):
                        self._select_electric(key, point.y() >= box.y()+box.height()*.5)
                        return
        super().mousePressEvent(event)

    def _faults(self):
        selected = self.selected_device()
        notes = []
        for record in sequence(self._value("faults", trusted=True)):
            text = member(record, "str", self._now(), trusted=True)[0]
            if text and (":" not in text or text.partition(":")[0] == selected):
                notes.append(text)
        return " · ".join(notes)

    def _information(self):
        part = self._part()
        name = self._pages[self._page]
        key = self.selected_device()
        lines = [key or self._name(name)]
        if self.quality(name) != "valid":
            lines.append(self._text(self.quality(name)))
        elif name == "electric" and key:
            source = part.selected_id()
            lines.extend([part._name(k)+"   "+part._cell(source, k) for k in ("volts", "amps")])
            if part._type(source) == "ac":
                lines.append(part._name("freq")+"   "+part._cell(source, "freq"))
            if self._value("load", trusted=True) is not None:
                lines.append(self._name("load")+"   "+self._format("load"))
            else:
                lines.append(self._describe("load"))
        elif part is not None:
            lines.extend(item for item in part._summary().split(" · ") if item != lines[0])
        return lines

    def _origin(self):
        return self._text("source")+"  "+(self._source(self._pages[self._page]) or self._text("unknown"))

    def _summary(self):
        if not self._parts:
            return self._title_text()
        return " · ".join(filter(None, (self._name(self._pages[self._page]), *self._information(),
                                         self._origin(), self._faults())))

    def _power_network(self, p):
        part = self._parts["electric"]
        boxes = self._branches()
        if not boxes:
            state = self.quality("electric")
            label(p, self._diagram, self._text("empty" if state == "valid" else state))
            return
        for key, box in boxes.items():
            x, y, w, h = box.getRect()
            cx = box.center().x()
            top = QPointF(cx, y+h*.18)
            r = min(38, h*.13, w*.20)
            selected = key == part.selected_id()
            actual = part._contact(key)
            role = "instrument.actual" if actual is True else "text.secondary"
            accent = "instrument.selected" if selected else role
            bus_y = y+h*.64
            p.setPen(pen(accent if not self._bus else role, 3 if selected and not self._bus else 1.5))
            p.setBrush(ink("primary.subtle" if selected and not self._bus else "bg.muted"))
            p.drawEllipse(disc(top, r))
            label(p, disc(top, r-4), key, accent, "title.sm", weight="semibold")
            a = QPointF(cx, y+h*.45-12)
            b = a+QPointF(0, 24)
            if selected and self._config["highlight_path"]:
                p.setPen(pen("instrument.selected", 9, dashed=actual is None, opacity=.22))
                p.drawLine(top+QPointF(0, r), a)
                p.drawLine(b, QPointF(cx, bus_y))
            p.setPen(pen(role, 2, actual is None))
            p.drawLine(top+QPointF(0, r), a)
            p.drawLine(b, QPointF(cx, bus_y))
            breaker(p, a, b, actual, role)
            label(p, QRectF(x+4, a.y(), w*.5-26, 24), part._observed(key, "contacts"),
                  "text.secondary", "sm", align=Qt.AlignRight)
            observed, state = part._at(key, "buses")
            bus_role = "instrument.actual" if state == "valid" and observed.upper() == "ON" else "text.secondary"
            p.setPen(pen(bus_role, 5, state != "valid"))
            p.drawLine(QPointF(x+w*.10, bus_y), QPointF(x+w*.90, bus_y))
            text = part._observed(key, "buses")
            if self._config["show_bus_labels"]:
                text = part._bus(key)+"   "+text
            bus = QRectF(x+8, bus_y+6, w-16, h*.16)
            if selected and self._bus:
                p.fillRect(bus, ink("primary.subtle"))
            label(p, bus, text, accent if selected and self._bus else bus_role, weight="medium")
            label(p, bus.translated(0, h*.16), "   ".join(part._measurements(key)[1:]),
                  "text.secondary", "sm")
        if len(boxes) == len(part._index) == 2:
            left, right = boxes.values()
            breaker(p, QPointF(left.right()-left.width()*.10, bus_y),
                    QPointF(right.x()+right.width()*.10, bus_y), part._contact(None), "text.primary")
            label(p, QRectF(left.center().x()+18, bus_y-58, left.width()-36, 30),
                  part._name("tie")+" "+part._format("tie"), "text.secondary", "sm")

    def _draw(self, p, area):
        for key, box in self._tabs().items():
            selected = self._page == key
            if selected:
                p.fillRect(box.adjusted(0, box.height()-3, 0, 0), ink("instrument.actual"))
            label(p, box, self._name(self._pages[key]), "instrument.actual" if selected else "text.secondary",
                  weight="semibold" if selected else "regular")
        if self._page == "ELEC":
            self._power_network(p)
        info = self._info_box
        p.fillRect(info, ink("bg.muted"))
        lines = self._information()
        note = self._faults()
        if self.width() < 682:
            text = ["   ".join(lines[:3]), note or "   ".join(lines[3:])]
            if self._inspect:
                text = ["   ".join(lines[:3]), "   ".join(lines[3:]), self._origin(), note]
        else:
            text = lines[:max(2, int(info.height()/34)-2)]
            if (self._inspect or self._source(self._pages[self._page])) and self._origin() not in text:
                text.append(self._origin())
            if note:
                text.append(note)
        step = min(46, (info.height()-8)/len(text))
        for i, item in enumerate(text):
            box = QRectF(info.x()+10, info.y()+4+i*step, info.width()-20, step)
            role = "instrument.actual" if i == 0 else "warning" if item and item == note else "text.primary"
            label(p, box, item, role, "title.md" if i == 0 and step >= 34 else "md",
                  weight="semibold" if i == 0 else "regular", align=Qt.AlignLeft)


class _AlertHistory(AlertList):
    """多功能显示只查看事件。确认入口保留在独立的告警列表。"""

    def _heading(self):
        return self._text("mfd_log")+" · "+self._text("unit.UTC", "UTC")

    def _sync_ack(self):
        if self._ack is not None:
            self._ack.hide()
            self._ack.setEnabled(False)

    def _draw_footer(self, p, box):
        label(p, box, self._summary(), "text.secondary", "sm", align=Qt.AlignLeft)


class MultiFunctionDisplay(Composite):
    """多功能显示。各页独立保存导航缩放、系统焦点与设备选择，公共告警跨页可达。"""

    page_changed = Signal(str, arguments=["key"])
    _title = "B05"
    _fields = {"page": "str", "layout": "str", "navigation": "B04?", "engine": "B08?", "systems": "B09?", "alerts": "C02"}
    _parts_spec = {"navigation": NavigationDisplay, "engine": EngineAlertDisplay,
                   "systems": AircraftSystemsDisplay, "alerts": _AlertHistory}
    _pages = {"NAV": "navigation", "ENG": "engine", "SYS": "systems"}
    _defaults = {"show_softkeys": True, "side_ratio": .32}
    _limits = {"side_ratio": (.18, .5)}
    _preferred = (1040, 504)
    _minimum = (336, 418)

    def __init__(self, parent=None, *, clock=None):
        self._page = "NAV"
        self._alert_open = self._split = False
        self._request = None
        self._reset_range = None
        super().__init__(parent, clock=clock)
        for part in self._parts.values():
            part.setFocusProxy(self)
        self._parts["navigation"].waypoint_selected.connect(self._selection)
        self._parts["engine"].instrument("engines").selection_changed.connect(self._selection)
        self._parts["systems"].device_selected.connect(self._selection)
        self._parts["alerts"].event_selected.connect(self._selection)

    def _selection(self, key):
        self._accessible()
        self.update()

    def set_provider(self, provider) -> None:
        """接入外部导航底图服务，关闭导航页时自动取消该图面的请求。"""
        self._parts["navigation"].set_provider(provider)

    def active_page(self) -> str:
        """当前主视图页键。告警记录展开时保留原页。"""
        return self._page

    def set_active_page(self, key: str) -> None:
        """在 NAV、ENG 与 SYS 页之间切换，保留各页内部视图设置。"""
        self._check_thread()
        if key not in self._pages:
            raise KeyError(key)
        changed = self._page != key
        self._page = key
        self._alert_open = False
        self._refresh_page()
        if changed:
            self.page_changed.emit(key)

    def show_alerts(self, visible: bool = True) -> None:
        """展开或收起只读公共告警记录，不提交确认请求。"""
        self._check_thread()
        self._alert_open = bool(visible)
        self._refresh_page()

    def _refresh_page(self):
        self._layout_parts()
        self._accessible()
        self.update()

    def _current_part(self):
        return "alerts" if self._alert_open else self._pages[self._page]

    def _after_sync(self):
        page, layout = self._value("page", trusted=True), self._value("layout", trusted=True)
        if self.frame() is None:
            self._request = None
            self._alert_open = self._split = False
            self._reset_range = None
        else:
            if self._reset_range is None:
                self._reset_range = self._parts["navigation"].config()["range_nm"]
            if self._request is None or self._request[1] != layout:
                self._split = layout == "split"
            if page in self._pages and (self._request is None or self._request[0] != page):
                self._page = page
            self._request = (page, layout)
        self._layout_parts()

    def _layout_parts(self):
        gap = T("layout.inline.gap")
        body = QRectF(self.rect()).adjusted(gap, 50, -gap, -52 if self._config["show_softkeys"] else -gap)
        active = self._current_part()
        split = self._split and body.width() >= 728 and not self._alert_open
        side = min(round(body.width()*self._config["side_ratio"]), body.width()-418) if split else 0
        self._aside = QRectF(body.right()-side, body.top(), side, body.height())
        main = body.adjusted(0, 0, -side-gap if side else 0, 0)
        for name, part in self._parts.items():
            show = name == active
            if show:
                part.setGeometry(main.toRect())
            part.setVisible(show)

    def _buttons(self):
        gap = T("layout.inline.gap")
        width = self.width()-2*gap
        n = min(width*.37, 330)
        w = (width-n-gap)/3
        return {**{key: QRectF(gap+i*w, 5, w, 37) for i, key in enumerate(self._pages)},
                "alerts": QRectF(self.width()-gap-n, 5, n, 37)}

    def _softkeys(self):
        if not self._config["show_softkeys"]:
            return {}
        context = {"navigation": ("mfd_layers", "range"), "engine": ("mfd_engine", "details"),
                   "systems": ("mfd_next", "details"), "alerts": ("mfd_next", "mfd_back")}
        actions = list(context[self._current_part()])
        if self.width() >= 744 and not self._alert_open:
            actions.append("mfd_split")
        if not self._alert_open:
            actions.append("mfd_log")
        actions.append("mfd_reset")
        gap = T("layout.inline.gap")
        step = (self.width()-gap)/len(actions)
        return {k: QRectF(gap+i*step, self.height()-46, step-gap, 38) for i, k in enumerate(actions)}

    def _action(self, key):
        part = self._parts[self._current_part()]
        if key == "mfd_log":
            self.show_alerts()
        elif key == "mfd_back":
            self.show_alerts(False)
        elif key == "mfd_split":
            self._split = not self._split
        elif key == "mfd_layers":
            part.set_config(show_traffic=not part.config()["show_traffic"])
        elif key == "range":
            if part.config()["range_nm"] <= part._limits["range_nm"][0]:
                part.set_config(range_nm=self._reset_range or part._defaults["range_nm"])
            else:
                part._gain(-1)
        elif key == "mfd_engine":
            part.instrument("engines")._step(1)
        elif key == "mfd_next":
            if self._alert_open:
                part._step(1)
            else:
                keys = tuple(part._pages)
                part.set_active_page(keys[(keys.index(part.active_page())+1) % len(keys)])
        elif key == "details":
            if self._page == "SYS":
                part._toggle_info()
            else:
                part._open_engine = None if part._open_engine else part.selected_engine()
                part.update()
        elif key == "mfd_reset":
            if self._alert_open:
                rows = part._ordered()
                if rows:
                    part.set_selected_id(rows[0])
            elif self._page == "NAV":
                part.set_config(range_nm=self._reset_range or part._defaults["range_nm"], show_traffic=True)
                part._expanded = False
                part._select(None)
                part._layout_parts()
            elif self._page == "ENG":
                part._open_engine = part._open_event = None
                part.update()
            else:
                if part._inspect:
                    part._toggle_info()
                page = part._value("page", trusted=True)
                if page in part._pages:
                    part.set_active_page(page)
        self._refresh_page()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress:
            self.setFocus(Qt.MouseFocusReason)
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, box in self._buttons().items():
                if box.contains(event.position()):
                    if key == "alerts":
                        self.show_alerts(not self._alert_open)
                    else:
                        self.set_active_page(key)
                    return
            for key, box in self._softkeys().items():
                if box.contains(event.position()):
                    self._action(key)
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right) and not event.modifiers():
            keys = tuple(self._pages)
            step = 1 if key == Qt.Key_Right else -1
            self.set_active_page(keys[(keys.index(self._page)+step) % len(keys)])
        elif (key == Qt.Key_A and not event.modifiers()) or (key == Qt.Key_Escape and self._alert_open):
            self.show_alerts(not self._alert_open)
        elif Qt.Key_F1 <= key <= Qt.Key_F5 and key-Qt.Key_F1 < len(self._softkeys()):
            self._action(tuple(self._softkeys())[key-Qt.Key_F1])
        elif key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Plus, Qt.Key_Minus, Qt.Key_Equal, Qt.Key_Enter,
                     Qt.Key_Return, Qt.Key_Space, Qt.Key_Escape, Qt.Key_PageUp, Qt.Key_PageDown,
                     Qt.Key_H, Qt.Key_N, Qt.Key_T, Qt.Key_Left, Qt.Key_Right):
            self._parts[self._current_part()].keyPressEvent(event)
            self._accessible()
            self.update()
        else:
            super().keyPressEvent(event)

    def _banner(self):
        alerts = self._parts["alerts"]
        keys = [k for k in alerts._ordered() if alerts._at(k, "cleared", "datetime")[1] == "missing"
                and alerts._row_text(k, "state") != "cleared"]
        if alerts.quality("events") != "valid":
            return self._name("alerts")+" · "+self._text(alerts.quality("events"))
        title = alerts._row_text(keys[0], "title") if keys else ""
        return f"{self._name('alerts')} {len(keys)}  {title}".strip()

    def _summary(self):
        if not self._parts:
            return self._title_text()
        active = self._current_part()
        return " · ".join((self._name(active), self._banner(), self._parts[active]._summary()))

    def _draw_aside(self, p):
        p.fillRect(self._aside, ink("bg.muted"))
        area = self._aside.adjusted(12, 10, -12, -10)
        if self._page == "ENG":
            nav = self._parts["navigation"]
            leg = nav.instrument("leg")
            lines = [self._name("navigation"), nav._name("leg"), leg._format("end"),
                     leg._name("remaining"), leg._format("remaining"), nav._layer_text("map_data")]
            for i, item in enumerate(lines):
                h = min(54, area.height()/len(lines))
                label(p, QRectF(area.x(), area.y()+h*i, area.width(), h), item,
                      "instrument.selected" if i in (2, 4) else "text.primary",
                      "title.md" if i in (2, 4) else "md", align=Qt.AlignLeft, weight="medium")
            return
        engine = self._parts["engine"].instrument("engines")
        title = QRectF(area.x(), area.y(), area.width(), 40)
        label(p, title, self._name("engine")+" · "+engine._name("n1"), weight="semibold",
              align=Qt.AlignLeft)
        keys = tuple(engine._index)
        if not keys:
            label(p, area, self._text("missing"), "text.secondary")
            return
        count = max(1, min(len(keys), int((area.height()-44)/60)))
        start = min(len(keys)-count, keys.index(engine.selected_id())//count*count)
        h = min(84, (area.height()-44)/count)
        for i, key in enumerate(keys[start:start+count]):
            box = QRectF(area.x(), title.bottom()+h*i, area.width(), h*.58)
            label(p, box.adjusted(0, 0, -box.width()*.58, 0), key, align=Qt.AlignLeft, weight="medium")
            label(p, box.adjusted(box.width()*.42, 0, 0, 0), engine._cell(key, "n1"),
                  "instrument.actual", "title.sm", align=Qt.AlignRight, weight="medium")
            value, state = engine._at(key, "n1")
            rail(p, QRectF(area.x(), box.bottom(), area.width(), 8), value if state == "valid" else None,
                 *self._parts["engine"].config()["ranges"]["n1"], filled=True)

    def _draw(self, p, area):
        for key, box in self._buttons().items():
            if key == "alerts":
                p.fillRect(box, ink("primary.subtle" if self._alert_open else "warning.subtle"))
                label(p, box.adjusted(6, 0, -6, 0), self._banner(), "text.primary",
                      "sm" if self.width() < 540 else "md", weight="medium")
            else:
                if key == self._page:
                    p.fillRect(box.adjusted(0, box.height()-3, 0, 0), ink("instrument.actual"))
                label(p, box, self._name(self._pages[key]),
                      "instrument.actual" if key == self._page else "text.secondary", weight="medium")
        if not self._aside.isEmpty():
            self._draw_aside(p)
        for key, box in self._softkeys().items():
            active = (key == "mfd_split" and self._split or key == "mfd_layers"
                      and self._parts["navigation"].config()["show_traffic"])
            p.setPen(Qt.NoPen)
            p.setBrush(ink("primary.subtle" if active else "bg.muted"))
            p.drawRoundedRect(box, T("radius.sm"), T("radius.sm"))
            label(p, box, self._text(key), "instrument.actual" if active else "text.primary",
                  "md" if box.width() > 94 else "sm", weight="medium")


class FlightManagementPanel(IntentEditor, IndexedSelection, PanelInstrument):
    """飞行管理行选面板。暂存、提交、校验与权威航路帧分离。"""

    draft_submitted = Signal(str, str, int, arguments=["key", "text", "revision"])
    _title = "B07"
    _fields = {"page": "str", "rows": "record[]", "scratch": "str", "revision": "int", "status": "str"}
    _defaults = {"row_count": 5, "show_line_keys": True, "read_only": False}
    _limits = {"row_count": (1, 32)}
    _record_key = "key"
    _id_column = "rows"
    _preferred = (796, 386)
    _minimum = (314, 310)

    def __init__(self, parent=None, *, clock=None):
        self._column = "left"
        self._editor = self._submit = None
        super().__init__(parent, clock=clock)
        self._editor = LineEdit(parent=self)
        self._editor.textEdited.connect(self._edit_text)
        self._editor.installEventFilter(self)
        self._submit = Button(variant="primary", parent=self)
        self._submit.clicked.connect(self.submit)
        self._retranslate()
        self._arrange()

    def _validate_config(self, candidate):
        if type(candidate["row_count"]) is not int:
            raise ValueError("显示行数必须为整数")

    def _retranslate(self):
        if self._editor is not None:
            self._editor.setAccessibleName(self._name("scratch"))
            self._editor.setPlaceholderText(self._name("scratch"))
            self._submit.setText(self._text("submit_route"))
            self._submit.setAccessibleName(self._submit.text())
            self._arrange()
        super()._retranslate()

    def _context_fields(self):
        return ("page", "rows", "revision", "scratch")

    def _context(self):
        context = super()._context()
        return (*context, self._selected, self._column) if context else None

    def _available(self):
        version = self._value("revision", trusted=True)
        return bool(self._selected in self._index and self._value("page", trusted=True)
                    and self._value("status", trusted=True) and version is not None
                    and 0 <= version <= 2147483647 and self.quality("scratch") == "valid"
                    and self._at(self._selected, self._column, "str")[1] == "valid")

    def _matches_applied(self, field):
        rev = field("revision")
        if (type(rev) is not int or rev <= self._submitted_version or not field("status")
                or not isinstance(field("scratch"), str) or field("page") != self._submitted_page):
            return False
        rows = [row for row in sequence(field("rows")) if isinstance(row, Mapping)
                and member(row.get("key"), "str", self._now(), trusted=True)[0] == self._selected]
        return (len(rows) == 1 and member(rows[0].get(self._column), "str", self._now(), trusted=True)[0]
                == self._draft)

    def selected_field(self) -> str:
        """当前行选键对应的 left 或 right 列。提交信号中可同步读取。"""
        return self._column

    def select_field(self, key: str, column: str = "left") -> None:
        """定位到唯一行号对应的列。等待回执期间锁定提交对象。"""
        self._check_thread()
        if column not in ("left", "right"):
            raise ValueError(column)
        if key not in self._index:
            raise KeyError(key)
        if self._pending or (key, column) == (self._selected, self._column):
            return
        self.cancel_edit()
        self._selected, self._column = key, column
        self._accessible()
        self.update()

    def set_selected_id(self, key) -> None:
        """移动到指定行并保留行选键的左右方向。"""
        self.select_field(key, self._column)

    def _edit_text(self, text):
        self._stage(text)

    def edit(self, text: str) -> None:
        """替换暂存区草稿，不修改已生效的航路。"""
        self._check_thread()
        if not isinstance(text, str) or len(text) > self._editor.maxLength():
            raise ValueError("草稿应为可在暂存区显示的字符串")
        self._stage(text)

    def submit(self) -> None:
        """提交暂存区及其行键和快照版本，等待宿主校验。"""
        self._check_thread()
        if self._draft is None:
            text = self._value("scratch", trusted=True)
            if not text:
                return
            self.edit(text)
        super().submit()

    def _send(self, text):
        self._submitted_version = self._value("revision", trusted=True)
        self._submitted_page = self._value("page", trusted=True)
        self.draft_submitted.emit(self._selected, text, self._submitted_version)

    def _accessible(self):
        if self._editor is not None:
            text = self._draft if self._draft is not None else self._value("scratch", trusted=True) or ""
            if self._editor.text() != text:
                self._editor.setText(text)
            self._editor.setReadOnly(not self._can_edit())
            self._submit.setEnabled(self._can_edit() and (self._draft is not None or bool(text)))
        super()._accessible()

    def _changed(self, previous):
        super()._changed(previous)
        self._accessible()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.EnabledChange and self._editor is not None:
            self._accessible()

    def _summary(self):
        row = self._selected
        text = self._cell(row, self._column, "str") if row in self._index else self._text("empty")
        return " · ".join(filter(None, (self._format("page"), self._describe("revision"), self._format("status"),
                                        row, self._text("route_"+self._column), text,
                                        self._draft if self._draft is not None else self._format("scratch"),
                                        self._status())))

    def _wide(self):
        return self.width() >= 634

    def _width(self):
        return self.width()-min(244, int(self.width()*.29)) if self._wide() else self.width()

    def _arrange(self):
        gap = T("layout.inline.gap")
        w = self._width()
        button = min(w//2, max(116, self._submit.sizeHint().width()))
        y = self.height()-gap-max(self._editor.height(), self._submit.height())
        self._editor.setGeometry(gap, y, w-gap*3-button, self._editor.height())
        self._submit.setGeometry(w-button-gap, y, button, self._submit.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _boxes(self):
        keys = tuple(self._index)
        if not keys:
            return {}
        gap = T("layout.inline.gap")
        area = QRectF(gap, 46, self._width()-gap*2, self._editor.y()-52-(0 if self._wide() else 36))
        count = min(len(keys), self._config["row_count"], max(1, int(area.height()/self._hit_size())))
        start = min(len(keys)-count, keys.index(self._selected)//count*count)
        step = area.height()/count
        return {k: QRectF(area.x(), area.y()+i*step, area.width(), step)
                for i, k in enumerate(keys[start:start+count])}

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, box in self._boxes().items():
                if box.contains(event.position()):
                    self.select_field(key, "left" if event.position().x() < box.center().x() else "right")
                    self._editor.setFocus(Qt.MouseFocusReason)
                    self._editor.selectAll()
                    return
        PanelInstrument.mousePressEvent(self, event)

    def _operation(self, event):
        key = event.key()
        if key in (Qt.Key_Down, Qt.Key_Up):
            self._step(1 if key == Qt.Key_Down else -1)
        elif key == Qt.Key_Escape:
            self.cancel_edit()
            self.setFocus(Qt.OtherFocusReason)
        elif key in (Qt.Key_Enter, Qt.Key_Return):
            if not event.isAutoRepeat():
                self.submit()
        else:
            return False
        return True

    def eventFilter(self, obj, event):
        if obj is self._editor and event.type() == QEvent.KeyPress and self._operation(event):
            return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if self._operation(event):
            return
        if self._selected and event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.select_field(self._selected, "left" if event.key() == Qt.Key_Left else "right")
        elif event.key() == Qt.Key_F2:
            self._editor.setFocus()
            self._editor.selectAll()
        elif event.text().isprintable() and event.text() and self._can_edit() and not (
                event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)):
            self._editor.setFocus()
            self._editor.selectAll()
            self._editor.insert(event.text())
        else:
            super().keyPressEvent(event)

    def _draw(self, p, area):
        gap = T("layout.inline.gap")
        w = self._width()
        head = QRectF(gap, 4, w-2*gap, 38)
        label(p, head.adjusted(0, 0, -head.width()*.5, 0), self._format("page"), "text.primary",
              "title.sm", align=Qt.AlignLeft, weight="semibold")
        version = self._name("revision")+"  "+self._format("revision")
        label(p, head.adjusted(head.width()*.5, 0, 0, 0), version, "text.secondary", align=Qt.AlignRight)
        boxes = self._boxes()
        if not boxes:
            state = self.quality("rows")
            label(p, QRectF(0, 48, w, self._editor.y()-96), self._text("empty" if state == "valid" else state))
        for k, box in boxes.items():
            for index, col in enumerate(("left", "right")):
                cell = QRectF(box.x()+index*box.width()/2, box.y()+2, box.width()/2, box.height()-4)
                selected = k == self._selected and col == self._column
                if selected:
                    p.fillRect(cell, ink("primary.subtle"))
                    p.fillRect(QRectF(cell.left() if index == 0 else cell.right()-3, cell.y(),
                                      3, cell.height()), ink("instrument.actual"))
                key_width = min(42, cell.width()*.24) if self._config["show_line_keys"] else 0
                role = "instrument.actual" if selected else "text.primary"
                if key_width:
                    rect = QRectF(cell.x()+6 if index == 0 else cell.right()-key_width+2,
                                  cell.center().y()-13, key_width-8, 26)
                    p.setBrush(ink("bg.muted"))
                    p.setPen(pen("focus" if selected else "border.strong"))
                    p.drawRoundedRect(rect, T("radius.sm"), T("radius.sm"))
                    label(p, rect, "—", role)
                content = cell.adjusted(4 if index else key_width+6, 0, -key_width-6 if index else -4, 0)
                label(p, content, self._cell(k, col, "str"), role, "title.sm" if w > 500 else "md",
                      align=Qt.AlignRight if index else Qt.AlignLeft, weight="medium")
        if self._wide():
            info = area.adjusted(w+gap, gap, -gap, -gap)
            p.fillRect(info, ink("bg.muted"))
            items = [self._name("revision"), self._format("revision"), self._name("status"),
                     self._format("status"), self._selected or self._text("empty"), self._status()]
            step = min(58, info.height()/len(items))
            for i, value in enumerate(items):
                box = QRectF(info.x()+10, info.y()+step*i, info.width()-20, step)
                label(p, box, value, "instrument.actual" if i == 5 else "text.secondary" if i in (0, 2)
                      else "text.primary", "title.md" if i in (1, 4) else "md", align=Qt.AlignLeft)
        else:
            label(p, QRectF(gap, self._editor.y()-36, w-2*gap, 32),
                  self._format("status")+"  ·  "+self._status(), "instrument.actual", "sm")


class DockingDisplay(Composite):
    """靠泊示意图。仅按已知船体坐标展示，横距放大，拖动只改变视图。"""

    point_selected = Signal(str, arguments=["key"])
    _title = "B11"
    _fields = {"length": "m", "beam": "m", "motion": "M17", "berth": "M18", "thrusters": "M19?", "rudder": "M04?"}
    _parts_spec = {"motion": DockingVelocity, "berth": BerthApproach,
                   "thrusters": TunnelThruster, "rudder": RudderAngle}
    _defaults = {"bow_up": True, "show_offsets": True, "view_scale": 1.}
    _limits = {"view_scale": (.35, 4)}
    _preferred = (954, 414)
    _minimum = (300, 360)

    def __init__(self, parent=None, *, clock=None):
        self._station = "bow"
        self._drag = None
        self._offset = QPointF()
        super().__init__(parent, clock=clock)

    def _layout_parts(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        self._wide = self.width() >= 628
        if self._wide:
            w = min(360, area.width()*.38)
            self._face = area.adjusted(0, 0, -w-gap, 0)
            self._side = area.adjusted(area.width()-w, 0, 0, 0)
        else:
            self._face = area.adjusted(0, 0, 0, -144)
            self._side = area.adjusted(0, area.height()-140, 0, 0)
        self._offset = self._clamp(self._offset)

    def _clamp(self, pos):
        w, h = self._face.width()*.45, self._face.height()*.45
        return QPointF(max(-w, min(w, pos.x())), max(-h, min(h, pos.y())))

    def _after_sync(self):
        if self.frame() is None:
            self._station, self._drag, self._offset = "bow", None, QPointF()

    def selected_point(self) -> str:
        """返回当前查看的艏或艉测点键。"""
        return self._station

    def set_selected_point(self, key: str) -> None:
        """按 bow 或 stern 切换检查位置，不改变船体朝向。"""
        self._check_thread()
        if key not in ("bow", "stern"):
            raise KeyError(key)
        if self._station != key:
            self._station = key
            self._accessible()
            self.update()
            self.point_selected.emit(key)

    def reset_view(self) -> None:
        """恢复图面平移，保留配置的显示倍率和所有输入。"""
        self._check_thread()
        self._offset = QPointF()
        self._drag = None
        self.update()

    def _geometry(self):
        f = self._face
        length, beam = (self._value(k, trusted=True) for k in ("length", "beam"))
        if length is None or beam is None or not 0 < beam <= length:
            return None
        direction = 1 if self._config["bow_up"] else -1
        sign = self._parts["berth"]._sign()
        side = sign*direction if sign else 0
        r = f.height()*.39*self._config["view_scale"]
        width = min(f.width()*.14, max(16, r*beam/length))
        c = f.center()+self._offset-QPointF(side*f.width()*.10, 0)
        return c, r, width, direction, side

    def _stations(self):
        geometry = self._geometry()
        if not geometry:
            return {}
        c, r, width, direction, side = geometry
        return {k: c+QPointF(side*width, direction*r*y) for k, y in (("bow", -.6), ("stern", .76))}

    def _quay(self):
        geometry = self._geometry()
        if not geometry or not self._config["show_offsets"]:
            return {}
        side = geometry[-1]
        if not side:
            return {}
        part = self._parts["berth"]
        points = self._stations()
        gaps = {k: part._gap(k) for k in points if part._gap(k) is not None}
        scale = (self._face.width()*.49-geometry[2])/max(1, max(gaps.values(), default=1))
        return {k: points[k]+QPointF(side*g*scale, 0) for k, g in gaps.items()}

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Up, Qt.Key_Down):
            bow = (event.key() == Qt.Key_Up) == self._config["bow_up"]
            self.set_selected_point("bow" if bow else "stern")
        elif event.key() in (Qt.Key_Left, Qt.Key_Right):
            self._parts["thrusters"]._step(1 if event.key() == Qt.Key_Right else -1)
            self._accessible()
            self.update()
        elif event.key() in (Qt.Key_Escape, Qt.Key_Home):
            self.reset_view()
        elif event.key() not in (Qt.Key_Enter, Qt.Key_Return):
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            point = event.position()
            if self._face.contains(point):
                for k, pos in self._stations().items():
                    if (point-pos).manhattanLength() <= self._hit_size()*.65:
                        self.set_selected_point(k)
                        return
                self._drag = point-self._offset
                return
            for key, box in self._rows().items():
                if box.contains(point):
                    self.set_selected_point(key)
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self._offset = self._clamp(event.position()-self._drag)
            self.update()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = None
        super().mouseReleaseEvent(event)

    def _suspend(self):
        self._drag = None
        super()._suspend()

    def _gap_text(self, key):
        berth = self._parts["berth"]
        gap = berth._gap(key)
        if gap is None:
            state = berth.quality(key+"_gap")
            return self._text(state if state != "valid" else "invalid")
        return f"{gap:.{berth.config()['digits']}f} "+berth._unit(key+"_gap")

    def _speed(self, key):
        motion = self._parts["motion"]
        value = motion._velocity(key)
        return motion._direction(key)+(f" {abs(value):g} "+motion._unit(key) if value is not None else "")

    def _rows(self):
        step = min(52, self._side.height()/8) if self._wide else 30
        return {k: QRectF(self._side.x(), self._side.y()+step*i, self._side.width(), step)
                for i, k in enumerate(("bow", "stern"), 1)}

    def _summary(self):
        if not self._parts:
            return self._title_text()
        return " · ".join((self._text("station_"+self._station), self._gap_text(self._station),
                           self._speed(self._station), self._provenance("berth", self._station+"_gap"),
                           self._provenance("motion", self._station), super()._summary()))

    def _ship(self, p):
        face = self._face
        p.fillRect(face, ink("instrument.scope"))
        geometry = self._geometry()
        if geometry is None:
            label(p, face, self._text("dock_no_dimensions"), "text.secondary")
            return
        c, r, w, direction, side = geometry
        def point(x, y):
            return c+QPointF(w*x, direction*r*y)
        p.setPen(pen("text.primary", 2))
        p.setBrush(ink("bg.base"))
        p.drawPolygon(QPolygonF([point(x, y) for x, y in
                       ((0, -1), (1, -.73), (1, .91), (.8, 1), (-.8, 1), (-1, .91), (-1, -.73))]))
        p.setPen(pen("instrument.grid", 1, True))
        p.drawLine(point(0, -.88), point(0, .88))
        p.setBrush(ink("bg.muted"))
        p.setPen(pen("text.secondary"))
        for i in range(3):
            p.drawRect(QRectF(point(-.68, -.4+i*.28), point(.68, -.19+i*.28)).normalized())
        quay = self._quay()
        if len(quay) == 2:
            a, b = quay.values()
            axis = b-a
            a, b = a-axis*.36, b+axis*.36
            end = face.right() if side > 0 else face.left()
            p.setPen(Qt.NoPen)
            p.setBrush(ink("instrument.grid", .38))
            p.drawPolygon(QPolygonF([a, b, QPointF(end, b.y()), QPointF(end, a.y())]))
            p.setPen(pen("text.secondary", 2))
            p.drawLine(a, b)
        motion = self._parts["motion"]
        for key, pos in self._stations().items():
            selected = key == self._station
            role = "instrument.actual" if selected else "text.primary"
            p.setPen(pen(role, 2 if selected else 1))
            p.setBrush(ink(role) if selected else ink("bg.base"))
            p.drawEllipse(disc(pos, 5))
            if key in quay:
                dest = quay[key]
                p.drawLine(pos, dest)
                p.drawLine(dest+QPointF(0, -4), dest-QPointF(0, 4))
                x = pos.x()+8 if side > 0 else pos.x()-108
                label(p, QRectF(x, pos.y()-26, 100, 24), self._gap_text(key), role,
                      "sm" if face.width() < 400 else "md", align=Qt.AlignLeft if side > 0 else Qt.AlignRight,
                      weight="medium")
            v = motion._velocity(key)
            if v:
                sign = direction*(1 if v > 0 else -1)
                start = QPointF(c.x(), pos.y()+15)
                length = min(face.width()*.25, max(10, abs(v)*motion.config()["vector_scale"]))
                vector(p, start, w+4, w+4+length, 90 if sign > 0 else 270, r*.6, "instrument.actual")
        surge = motion._velocity("surge")
        x = face.right()-54 if side < 0 else face.left()+54
        if surge:
            vector(p, QPointF(x, face.center().y()), 0, min(face.height()*.22, 15+abs(surge)*2),
                   0 if surge*direction > 0 else 180, 110, "text.primary")
        y = face.center().y()+8 if surge is None or surge*direction >= 0 else face.center().y()-36
        label(p, QRectF(x-50, y, 100, 28), self._speed("surge"), "text.primary", "sm", weight="medium")
        if quay and face.height() >= 240:
            label(p, QRectF(face.x()+6, face.bottom()-27, face.width()-12, 25),
                  self._text("dock_not_scale"), "text.secondary", "sm",
                  align=Qt.AlignRight if side > 0 else Qt.AlignLeft)

    def _draw(self, p, area):
        berth = self._parts["berth"]
        with clipped(p, self._face):
            self._ship(p)
        rows = self._rows()
        step = rows["bow"].height()
        side = self._text("berth_"+berth._value("side")) if berth._sign() else self._text("unknown")
        head = rows["bow"].translated(0, -step)
        width = 0 if self._wide else head.width()*.38
        label(p, head.adjusted(0, 0, -width, 0),
              side+"   ·   "+self._format("length")+" × "+self._format("beam"),
              weight="semibold", align=Qt.AlignLeft)
        if width:
            rudder = self._parts["rudder"]
            label(p, head.adjusted(head.width()-width, 0, 0, 0),
                  self._name("rudder")+" "+rudder._format("actual"), "text.secondary", "sm", align=Qt.AlignRight)
        for k, row in rows.items():
            if self._station == k:
                p.fillRect(row.adjusted(0, 1, 0, -1), ink("primary.subtle"))
            label(p, row.adjusted(6, 0, -row.width()*.53, 0), self._text("station_"+k)+"   "+self._gap_text(k),
                  align=Qt.AlignLeft, weight="medium")
            label(p, row.adjusted(row.width()*.47, 0, -6, 0), self._speed(k),
                  "instrument.actual", align=Qt.AlignRight, weight="medium")
        if self._wide:
            t = self._parts["thrusters"]
            current = t.selected_id()
            feedback = current+"   "+t._number(current, "actual") if current else self._text("missing")
            rudder = self._parts["rudder"]
            extensions = [self._name("thrusters")+"   "+feedback,
                          self._name("rudder")+"   "+rudder._format("actual")]
            for i, text in enumerate(extensions):
                row = head.translated(0, step*(3+i))
                label(p, row.adjusted(6, 0, -6, -16), text, align=Qt.AlignLeft)
                bar = QRectF(row.x()+6, row.bottom()-6, row.width()-12, 4)
                if i == 0:
                    value = t._signed(current, "actual") if current else None
                    rail(p, bar, value, -100, 100)
                else:
                    rail(p, bar, rudder._value("actual", trusted=True),
                         -rudder.config()["port_limit"], rudder.config()["starboard_limit"])
            key = self._station
            rate = berth._rate(key)
            text = berth._motion(key)+(f"   {abs(rate):g} "+berth._unit(key+"_rate") if rate is not None else "")
            label(p, head.translated(0, step*5), text, "text.primary", weight="medium", align=Qt.AlignLeft)
        for i, (part, field) in enumerate((("berth", self._station+"_gap"), ("motion", self._station))):
            h = step if self._wide else 24
            y = head.y()+step*6+i*h if self._wide else rows["stern"].bottom()+i*h
            label(p, QRectF(head.x(), y, head.width(), h), self._name(part)+"   "+self._provenance(part, field),
                  "text.secondary", "sm", align=Qt.AlignLeft)


class EngineRoomDisplay(Composite):
    """读取消费设备、油路与电站的独立状态。选中泵、阀或连接线不会发出执行命令。"""

    device_selected = Signal(str, arguments=["device_id"])
    _title = "B12"
    _fields = {"propulsion": "M11", "engine": "M26", "power": "M28", "tanks": "M29",
               "fuel_path": "record[]", "bus_load": "pct?"}
    _parts_spec = {"propulsion": PropulsionMonitor, "engine": MarineEngineVitals,
                   "power": MarineSwitchboard, "tanks": TankLevelBank}
    _defaults = {"show_topology": True, "show_sources": True, "shaft_links": {}}
    _systems = ("tanks", "fuel_path", "engine", "propulsion", "power")
    _preferred = (1004, 446)
    _minimum = (328, 340)

    def __init__(self, parent=None, *, clock=None):
        self._devices = dict.fromkeys(self._systems, ())
        self._routes = {}
        self._selected = None
        self._system = "engine"
        self._last = dict.fromkeys(self._systems)
        super().__init__(parent, clock=clock)

    def _validate_config(self, candidate):
        links = candidate["shaft_links"]
        if not isinstance(links, Mapping) or not all(isinstance(v, str) and v for v in (*links, *links.values())):
            raise ValueError("请使用主机号到轴号的映射")

    def _after_sync(self):
        routes = {}
        repeated = set()
        for row in sequence(self._value("fuel_path", trusted=True)):
            if not isinstance(row, Mapping):
                continue
            key = member(row.get("pump"), "str", self._now(), trusted=True)[0]
            if key:
                if key in routes:
                    repeated.add(key)
                routes[key] = row
        self._routes = {k: v for k, v in routes.items() if k not in repeated}
        engine = self._field("engine", "engine_id")
        self._devices = {"tanks": tuple(self._parts["tanks"]._index),
                         "fuel_path": tuple(self._routes), "engine": (engine,) if engine else (),
                         "propulsion": tuple(self._parts["propulsion"]._index),
                         "power": self._parts["power"]._ordered()}
        if self.frame() is None:
            self._system, self._selected, self._last = "engine", None, {}
        for name, keys in self._devices.items():
            if self._last.get(name) not in keys:
                self._last[name] = next(iter(keys), None)
        self._selected = self._last[self._system]

    def selected_device(self) -> str | None:
        """当前系统内的唯一设备号，线路以泵号标识。"""
        return self._selected

    def active_system(self) -> str:
        """当前设备所属的面板字段名。"""
        return self._system

    def select_device(self, system: str, key: str | None = None) -> None:
        """按系统字段和设备号定位。省略编号时恢复该系统上次选择。"""
        self._check_thread()
        if system not in self._systems or key is not None and key not in self._devices.get(system, ()):
            raise KeyError((system, key))
        key = key or self._last.get(system)
        if (self._system, self._selected) != (system, key):
            self._system = system
            self._selected = self._last[system] = key
            self._accessible()
            self.update()
            if key:
                self.device_selected.emit(key)

    def _route(self, key):
        row = self._routes[key]
        def read(name, kind):
            return member(row.get(name), kind, self._now(), trusted=True)[0]
        return read("tank", "str"), read("engine", "str"), read("running", "bool"), read("valve_open", "bool")

    def _linked(self, step):
        key = self._selected
        name = self._system
        links = self._config["shaft_links"]
        if name == "fuel_path":
            src, dst, _, _ = self._route(key)
            return ("engine", dst) if step > 0 else ("tanks", src)
        if (name == "engine" and step < 0) or (name == "tanks" and step > 0):
            records = [k for k in self._routes if self._route(k)[int(name == "engine")] == key]
            last = self._last.get("fuel_path")
            return "fuel_path", last if last in records else next(iter(records), None)
        if name == "engine" and step > 0:
            return "propulsion", links.get(key)
        if name == "propulsion" and step < 0:
            engine = self._field("engine", "engine_id")
            return "engine", engine if links.get(engine) == key else None
        if name == "power":
            part = self._parts["power"]
            bus = part._bus_id(key)
            if bus and bus != key:
                return name, bus
            return name, next(iter(part._topology().get(bus, ())), None)
        return name, None

    def keyPressEvent(self, event):
        key = event.key()
        items = self._devices.get(self._system, ())
        if key in (Qt.Key_PageUp, Qt.Key_PageDown):
            step = 1 if key == Qt.Key_PageDown else -1
            self.select_device(self._systems[(self._systems.index(self._system)+step) % len(self._systems)])
        elif key in (Qt.Key_Left, Qt.Key_Right) and self._selected:
            name, target = self._linked(1 if key == Qt.Key_Right else -1)
            if target in self._devices[name]:
                self.select_device(name, target)
        elif key in (Qt.Key_Up, Qt.Key_Down) and items:
            step = 1 if key == Qt.Key_Down else -1
            self.select_device(self._system, items[(items.index(self._selected)+step) % len(items)])
        elif key in (Qt.Key_Enter, Qt.Key_Return) and self._system == "engine":
            self._parts["engine"]._step(1)
            self._accessible()
            self.update()
        elif key not in (Qt.Key_Enter, Qt.Key_Return):
            super().keyPressEvent(event)

    def _tabs(self):
        gap = T("layout.inline.gap")
        step = (self.width()-2*gap)/5
        return {k: QRectF(gap+i*step, 4, step, 36) for i, k in enumerate(self._systems)}

    def _layout_parts(self):
        gap = T("layout.inline.gap")
        body = QRectF(self.rect()).adjusted(gap, 48, -gap, -gap)
        self._wide = self._config["show_topology"] and self.width() >= 742
        if self._wide:
            aside = min(336, body.width()*.31)
            self._details_box = body.adjusted(body.width()-aside, 0, 0, 0)
            self._diagram = body.adjusted(0, 0, -aside-gap, 0)
        else:
            h = min(178, body.height()*.58)
            self._details_box = body.adjusted(0, body.height()-h, 0, 0)
            self._diagram = body.adjusted(0, 0, 0, -h-gap)

    def _boxes(self):
        items = self._devices.get(self._system, ())
        if not items:
            return {}
        count = min(len(items), max(1, int(self._diagram.height()/44)))
        step = min(62, self._diagram.height()/count)
        start = min(len(items)-count, items.index(self._selected)//count*count)
        return {(self._system, k): QRectF(self._diagram.x(), self._diagram.y()+i*step,
                                         self._diagram.width(), step) for i, k in enumerate(items[start:start+count])}

    def _paths(self):
        # 按泵号保留每条支路。缺少的端点留空，不能借用别的油柜或主机。
        routes = list(self._routes)
        count = min(len(routes), max(1, int(self._diagram.height()*.65/84)))
        if not count:
            return []
        key = self._last["fuel_path"]
        if self._system == "tanks":
            key = next((k for k in routes if self._route(k)[0] == self._selected), key)
        start = min(len(routes)-count, routes.index(key)//count*count)
        return routes[start:start+count]

    def _network(self):
        boxes = {}
        x, y, w, h = self._diagram.getRect()
        routes = self._paths()
        for i, key in enumerate(routes):
            cy = y+h*.64*(i+.5)/len(routes)
            tank_id = self._route(key)[0]
            if tank_id in self._devices["tanks"]:
                boxes.setdefault(("tanks", tank_id), QRectF(x+6, cy-23, w*.18, 53))
            boxes["fuel_path", key] = QRectF(x+w*.25, cy-28, w*.22, 56)
        if self._field("engine", "engine_id"):
            boxes["engine", self._field("engine", "engine_id")] = QRectF(x+w*.53, y+h*.32-47, w*.23, 94)
        shaft = self._last["propulsion"]
        if shaft:
            boxes["propulsion", shaft] = QRectF(x+w*.79, y+h*.32-47, w*.21, 94)
        power = self._devices["power"]
        if power:
            count = max(1, min(len(power), int(w/114)))
            start = min(len(power)-count, power.index(self._last["power"])//count*count)
            for i, key in enumerate(power[start:start+count]):
                boxes["power", key] = QRectF(x+w*i/count+4, y+h*.70, w/count-8, h*.3)
        return boxes

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for key, box in self._tabs().items():
                if box.contains(event.position()):
                    self.select_device(key)
                    return
            for node, box in (self._network() if self._wide else self._boxes()).items():
                if box.contains(event.position()):
                    self.select_device(*node)
                    return
        super().mousePressEvent(event)

    def _data(self, name, key):
        if not key:
            return [self._text(self.quality(name) if self.quality(name) != "valid" else "missing")]
        if name == "fuel_path":
            start, end, pump, opened = self._route(key)
            status = self._text("unknown" if pump is None else "pump_running" if pump else "pump_stopped")
            position = self._text("unknown" if opened is None else "on" if opened else "off")
            return [status, self._text("engine_valve")+"  "+position,
                    (start or self._text("unknown"))+"  →  "+(end or self._text("unknown"))]
        part = self._parts[name]
        if name == "power":
            return [part._metrics(key), part._heading()]
        if name == "propulsion":
            return [part._feedback(key)[1], part._cell(key, "order", "str"), part._cell(key, "rotation", "str")]
        if name == "tanks":
            return [part._volumes(key), part._level(key), part._row_text(key, "source")]
        keys = tuple(part._index)
        if not keys:
            return [self._text("missing")]
        i = keys.index(part.selected_id())
        return [k+"    "+part._reading(k)[1] for k in keys[i:]+keys[:i]]

    def _origin(self):
        name, key = self._system, self._selected
        if not key or not self._config["show_sources"]:
            return ""
        if name == "fuel_path":
            return self._provenance("", name, self._routes[key].get("running"))
        part = self._parts[name]
        if name == "power":
            field, i = part._index[key]
            row = part._value(field)[i]
            return self._provenance(name, field, row.get("volts" if field == "buses" else "power"))
        if name == "engine":
            channel = part.selected_id()
            value = part._entry(channel).get("value") if channel else None
            return self._provenance(name, "channels", value)
        field, value = ("shafts", "speed") if name == "propulsion" else ("tanks", "volume")
        row = part._value(field)[part._index[key]]
        return self._provenance(name, field, row.get(value))

    def _summary(self):
        if not self._parts:
            return self._title_text()
        return " · ".join(filter(None, (self._name(self._system), self._selected,
                           *self._data(self._system, self._selected), self._describe("bus_load"), self._origin())))

    def _topology(self, p):
        boxes = self._network()
        selected = self._system, self._selected
        engine = self._field("engine", "engine_id")
        block = boxes.get(("engine", engine))
        shaft = self._last["propulsion"]
        if not self._routes:
            half = self._diagram.adjusted(0, 0, -self._diagram.width()*.5, -self._diagram.height()*.36)
            label(p, half.adjusted(0, 0, 0, -half.height()*.65),
                  self._text("fuel_path_missing"), "text.secondary")
            if self._last["tanks"]:
                item = self._last["tanks"]
                tank_box = half.adjusted(half.width()*.22, half.height()*.52, -half.width()*.22, -8)
                boxes["tanks", item] = tank_box
        if block and shaft and self._config["shaft_links"].get(engine) == shaft:
            p.setPen(pen("text.secondary", 6))
            p.drawLine(block.center(), boxes["propulsion", shaft].center())
        for key in self._paths():
            src, dst, pump, opened = self._route(key)
            box = boxes["fuel_path", key]
            a = box.center()-QPointF(box.width()*.26, 0)
            b = box.center()+QPointF(box.width()*.26, 0)
            role = "instrument.actual" if pump is True else "text.secondary"
            if selected == ("fuel_path", key):
                p.fillRect(box, ink("primary.subtle"))
            p.setPen(pen(role, 2, pump is None))
            if ("tanks", src) in boxes:
                t = boxes["tanks", src]
                p.drawLine(t.center(), QPointF(t.right()+9, t.center().y()))
                p.drawLine(QPointF(t.right()+9, t.center().y()), QPointF(t.right()+9, a.y()))
                p.drawLine(QPointF(t.right()+9, a.y()), a)
            p.drawLine(a, b)
            if block and engine == dst:
                p.setPen(pen("instrument.grid", 2, dashed=opened is None))
                corner = QPointF(block.x()-12, b.y())
                p.drawLine(b, corner)
                p.drawLine(corner, QPointF(corner.x(), block.center().y()))
                p.drawLine(QPointF(corner.x(), block.center().y()), block.center())
            p.setPen(pen(role, 2, pump is None))
            p.setBrush(ink("bg.base"))
            p.drawEllipse(disc(a, 14))
            if pump is None:
                label(p, disc(a, 12), "?", role)
            elif pump:
                marker(p, a+QPointF(5, 0), 270, 0, 6, role=role)
            else:
                p.fillRect(disc(a, 5), ink(role))
            valve(p, b, opened, 12)
            label(p, box.adjusted(0, 42, 0, 8), key, role, "sm", weight="medium")
        for (name, key), rect in boxes.items():
            if name == "fuel_path":
                continue
            active = selected == (name, key)
            role = "instrument.actual" if active else "text.primary"
            if name == "tanks":
                level = self._parts["tanks"]._numbers(key)[3]
                tank(p, rect, level, role="primary.subtle")
                text = f"{level:.0%}" if level is not None else self._text("blank")
                label(p, rect.adjusted(0, -22, 0, -rect.height()), key, role, "sm", weight="semibold")
                label(p, rect, text, weight="semibold")
            else:
                p.setPen(pen(role if active else "border.strong", 2))
                p.setBrush(ink("primary.subtle" if active else "bg.muted"))
                p.drawRoundedRect(rect.adjusted(1, 2, -1, -2), T("radius.md"), T("radius.md"))
                top = rect.adjusted(4, 0, -4, -rect.height()*.52)
                label(p, top, key, role, "title.sm", weight="semibold")
                what = self._name(name) if name == "engine" else self._data(name, key)[0]
                label(p, rect.adjusted(4, rect.height()*.46, -4, -2), what, "text.primary", "sm")
            if active:
                p.fillRect(QRectF(rect.x()+6, rect.bottom()-5, rect.width()-12, 3), ink("focus"))
        gap = self._diagram.height()*.66
        bar = QRectF(self._diagram.x()+6, self._diagram.y()+gap, self._diagram.width()-12, 4)
        load = self._value("bus_load", trusted=True)
        rail(p, bar, load, 0, 100, filled=True)

    def _draw(self, p, area):
        for name, box in self._tabs().items():
            selected = self._system == name
            if selected:
                p.fillRect(box.adjusted(0, box.height()-3, 0, 0), ink("instrument.actual"))
            label(p, box, self._name(name), "instrument.actual" if selected else "text.secondary",
                  weight="medium")
        if self._wide:
            with clipped(p, self._diagram):
                self._topology(p)
        else:
            for (name, key), box in self._boxes().items():
                if key == self._selected:
                    p.fillRect(box.adjusted(0, 2, 0, -2), ink("primary.subtle"))
                label(p, box.adjusted(8, 0, -box.width()*.64, 0), key, align=Qt.AlignLeft, weight="medium")
                label(p, box.adjusted(box.width()*.36, 0, -8, 0),
                      self._data(name, key)[0], align=Qt.AlignRight)
        box = self._details_box
        p.fillRect(box, ink("bg.muted"))
        title = self._name(self._system)+"   "+(self._selected or self._text("missing"))
        text = self._data(self._system, self._selected)
        foot = self._origin()
        lines = [title, *text[:max(2, int(box.height()/32)-3)], self._name("bus_load")+"   "+self._format("bus_load")]
        if foot:
            lines.append(foot)
        step = min(64, (box.height()-8)/len(lines))
        for i, value in enumerate(lines):
            line = QRectF(box.x()+10, box.y()+4+i*step, box.width()-20, step)
            role = "instrument.actual" if i == 0 else "text.secondary" if value == foot else "text.primary"
            label(p, line, value, role, "title.md" if i == 0 and step > 42 else "md",
                  weight="semibold" if i == 0 else "regular", align=Qt.AlignLeft)


class _GuidanceInput(DataInstrument):
    """组合帧中的飞行指引通道，独立使用图层的字段与时效约定。"""

    _title = "A08"
    _fields = FlightDirector._fields


class _HeadUpScene(SyntheticVisionView):
    """视景与符号共用一个原生绘制表面。由面板统一接收键盘和鼠标。"""

    def _layout_scene(self):
        return QRectF(self.rect()), (), True

    def _surface_changed(self):
        super()._surface_changed()
        if not self._refreshing_scene and getattr(self.parent(), "_scene", None) is self:
            self.parent()._accessible()

    def _scene_tint(self):
        return ink("instrument.outline", .68)

    def _marks_key(self):
        panel = self.parent()
        if self._projected_scene() is None or not panel.projection_ready():
            return None
        pitch, roll = self._pose()
        fov = self._value("fov")
        # 有配准视景时，符号以同一份位姿投影。另存标题和两侧读数的可见状态。
        controls = (panel._config["density"], panel._config["show_ladder"])
        origin = panel._channels.readings["calibrated"].source or panel.frame().meta.source
        top = panel._field("heading", "heading"), panel._field("heading", "reference")
        sides = []
        for key, field in (("airspeed", "ias"), ("altitude", "altitude")):
            part = panel._parts[key]
            sides.append((part.quality(field), panel._field(key, field), part._unit(field)))
        return (controls, top, sides[0], sides[1], (panel._hover or panel._inspect, origin, fov),
                (pitch, roll, fov, panel._vector(), panel._director()))

    def _marks_damage(self, before, after):
        if before[0] != after[0]:
            return None
        w, h = self.width(), self.height()
        dirty = QRegion()
        if before[1] != after[1]:
            dirty |= QRegion(0, 0, w, 52)
        for i, x in enumerate((0, w-160), start=2):
            if before[i] != after[i] or after[0][0] == "full" and before[5] != after[5]:
                dirty |= QRegion(x, h//2-66, 160, 132)
        if before[4] != after[4]:
            dirty |= QRegion(0, h-42, w, 42)
        if before[5] != after[5]:
            area = QRectF(self.rect())
            center = area.center()
            clip = self.parent()._ladder_clip(area).adjusted(-2, -2, 2, 2).toAlignedRect()
            symbols = QRegion()
            for pitch, roll, fov, vector, director in (before[5], after[5]):
                focal = w*.5/tan(radians(fov*.5))
                if after[0][1] and after[0][0] != "minimal":
                    # 覆盖最长水平线、数字和抗锯齿边界，横滚时同时清除上一次的位置。
                    limit = hypot(w, h)*.55+16
                    transform = QTransform().translate(w*.5, h*.5).rotate(-float(roll % 360))
                    bounds = transform.mapRect(QRectF(-136, -limit, 272, 2*limit))
                    symbols |= QRegion(bounds.toAlignedRect())
                if vector is not None:
                    pt = center+QPointF(focal*tan(radians(vector[0])), -focal*tan(radians(vector[1])))
                    if area.contains(pt):
                        symbols |= QRegion(disc(pt, 25).toAlignedRect())
                if director is not None and abs(director[1]) < 89:
                    y = -focal*tan(radians(director[1]))
                    if abs(y) < h*.5:
                        symbols |= QRegion(disc(center+QPointF(0, y), 50).toAlignedRect())
            dirty |= symbols & QRegion(clip)
        return dirty & QRegion(self.rect())

    def _draw(self, p, area):
        self._draw_visible(p, area, QRegion(self.rect()))

    def _draw_visible(self, p, area, region):
        if self.is_registered():
            tint = self._paint_scene(p, area)
        else:
            p.fillRect(area, ink("instrument.scope"))
            tint = True
        if tint:
            p.fillRect(area, self._scene_tint())
        self.parent()._draw_hud(p, area, region)


class HeadUpDisplay(Composite):
    """用于模拟的平视显示。外部视景和姿态共用水平视场，失配时只显示独立读数。"""

    density_changed = Signal(str, arguments=["level"])
    _title = "B06"
    _fields = {"scene_id": "str", "fov": "deg", "calibrated": "bool", "attitude": "A02", "airspeed": "A01", "altitude": "A03", "heading": "A05", "vector": "point?", "director": "A08?"}
    _parts_spec = {"attitude": Attitude, "airspeed": Airspeed, "altitude": BaroAltitude,
                   "heading": Heading, "director": _GuidanceInput}
    _defaults = {"density": "normal", "show_ladder": True, "show_director": True, "max_skew_ms": 100}
    _levels = ("normal", "minimal", "full")
    _choices = {"density": _levels}
    _limits = {"max_skew_ms": (0, 86400000)}
    _preferred, _minimum = (836, 402), (310, 234)

    def __init__(self, parent=None, *, clock=None):
        self._scene = None
        self._inspect = self._hover = False
        self._external = False
        super().__init__(parent, clock=clock)

    def _layout_parts(self):
        if self._scene is None:
            self._scene = _HeadUpScene(self, clock=self._clock)
            self._scene.setAttribute(Qt.WA_TransparentForMouseEvents)
            self._scene.setFocusPolicy(Qt.NoFocus)
        self._scene.setGeometry(self.rect().adjusted(3, 3, -3, -3))
        self._scene.show()
        self._scene.update()

    def set_provider(self, provider) -> None:
        """绑定可选的合成视景图源，沿用 SyntheticVisionView 的请求和返回约定。"""
        self._check_thread()
        self._scene.set_provider(provider)
        self._external = provider is not None
        self._send_pose()
        self._accessible()

    def surface_status(self) -> str:
        """读取外部画面状态，未提供视景时独立显示飞行读数。"""
        return self._scene.surface_status()

    def _configured(self, previous):
        super()._configured(previous)
        if self._config["max_skew_ms"] != previous["max_skew_ms"]:
            self._scene.set_config(max_skew_ms=self._config["max_skew_ms"])
            self._send_pose()
        if self._config["density"] != previous["density"]:
            self.density_changed.emit(self._config["density"])

    def _invalidate(self, *args):
        super()._invalidate(*args)
        if self._scene:
            self._scene._invalidate()

    def on_ui_deactivated(self):
        """页面休眠时取消视景请求，保留最近一次宿主输入。"""
        super().on_ui_deactivated()
        self._scene.on_ui_deactivated()

    def on_ui_activated(self):
        """重新校验通道时效与外景配准。"""
        super().on_ui_activated()
        self._scene.on_ui_activated()

    def _after_sync(self):
        self._send_pose()

    def _stamps(self, key):
        stamp = self.frame().meta.sampled_at if self.frame() else None
        stamps = [stamp, self._channels.readings[key].sampled_at]
        child = self._parts.get(key)
        if child and child.data():
            stamps.append(child.data().meta.sampled_at)
            stamps.extend(r.sampled_at for r in child._channels.readings.values())
        return tuple(t.astimezone(timezone.utc) for t in stamps if t is not None)

    def _synchronized(self, *keys):
        stamps = [s for k in ("attitude", "scene_id", "calibrated", "fov", *keys) for s in self._stamps(k)]
        return (not stamps or
                (max(stamps)-min(stamps)).total_seconds()*1000 <= self._config["max_skew_ms"])

    def _calibrated(self):
        pitch, roll = self._field("attitude", "pitch"), self._field("attitude", "roll")
        fov = self._value("fov", trusted=True)
        return bool(self._value("calibrated", trusted=True) and self._value("scene_id", trusted=True)
                    and fov is not None and 1 <= fov < 180 and pitch is not None and abs(pitch) <= 90
                    and roll is not None and self._synchronized())

    def _send_pose(self):
        scene = self._scene
        stamps = self._stamps("attitude")
        if self._calibrated() and stamps:
            pose = dict(surface_id=self._value("scene_id"), pitch=self._field("attitude", "pitch"),
                        roll=self._field("attitude", "roll"), fov=self._value("fov"),
                        registered=True, pose_at=stamps[-1])
        else:
            pose = None
        if pose != scene.view_state():
            scene.set_view_state(pose)
        else:
            scene.update()

    def _update_data(self):
        # 背景边框与输入无关。视景控件在所有通道同步后一次更新符号和图源。
        pass

    def projection_ready(self) -> bool:
        """视场相关的俯仰梯、航迹矢量和飞行指引是否可用。"""
        return self._calibrated() and self._scene is not None and (
            not self._external or self._scene.is_registered())

    def _status(self):
        if not self._calibrated():
            return self._text("uncalibrated" if self._synchronized() else "time_skew")
        if not self._external:
            return self._text("hud_symbols")
        if not self._stamps("attitude"):
            return self._text("time_skew")
        return self._text("hud_calibrated") if self.projection_ready() else self._scene._status()

    def _summary(self):
        return "   ·   ".join((self._text("hud_sim"), self._status(), self._text("hud_"+self._config["density"]),
                               self._describe("calibrated"), super()._summary()))

    def mouseMoveEvent(self, event):
        active = self.rect().contains(event.position().toPoint())
        if active != self._hover:
            self._hover = active
            self._scene.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self._scene.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_D, Qt.Key_Space) and not event.isAutoRepeat():
            self.set_config(density=self._levels[(self._levels.index(self._config["density"])+1)%len(self._levels)])
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            self._inspect = key != Qt.Key_Escape and not self._inspect
            self._scene.update()
        else:
            super().keyPressEvent(event)

    def _director(self):
        if not self.projection_ready() or not self._config["show_director"] or not self._synchronized("director"):
            return None
        if not self._field("director", "active") or not self._field("director", "mode"):
            return None
        pitch, roll, target, bank = (self._field("director", key)
                                     for key in ("pitch", "roll", "pitch_cmd", "roll_cmd"))
        if (None in (pitch, roll, target, bank) or abs(target) > 90
                or abs(pitch-self._field("attitude", "pitch")) > .01
                or abs(delta(roll, self._field("attitude", "roll"))) > .01):
            return None
        return delta(bank, roll), target-pitch

    def _vector(self):
        if self.projection_ready() and self._synchronized("vector"):
            pair = self._value("vector", trusted=True)
            if pair and max(map(abs, pair)) < 90:
                return pair

    def _draw(self, p, area):
        p.fillRect(area, ink("instrument.outline"))

    def _draw_details(self, p, area):
        self._draw(p, area)

    def _draw_heading(self, p, area):
        heading = self._field("heading", "heading")
        ref = self._field("heading", "reference")
        color = "instrument.hud"
        if heading is None or ref not in ("M", "T"):
            label(p, QRectF(4, 4, area.width()-8, 34), self._name("heading")+"  "+self._text("blank"), color)
            return
        h = heading % 360
        center = area.center().x()
        compact = area.width() < 460 or self._config["density"] == "minimal"
        if compact:
            label(p, QRectF(6, 6, area.width()-12, 30), f"{round(h)%360:03d}"+self._text("unit.deg", "°")+" "+ref,
                  color, "title.md", weight="semibold")
            return
        step = min(area.width()*.114, 94)
        for i in range(-2, 4):
            value = (floor(h/5)+i)*5
            x = center+(value-h)*step/5
            if abs(x-center) > area.width()*.28:
                continue
            label(p, QRectF(x-24, 5, 48, 23), f"{value%360:03d}", color, "md", weight="medium")
            p.setPen(pen(color, 1.5))
            p.drawLine(QPointF(x, 30), QPointF(x, 37))
        p.setPen(pen(color, 2))
        p.drawPolyline(QPolygonF([QPointF(center+dx, y) for dx, y in ((-6, 47), (0, 38), (6, 47))]))
        label(p, QRectF(area.right()-58, 6, 46, 24), ref, color, "sm")

    @staticmethod
    def _ladder_clip(area):
        margin = max(84, min(area.width()*.14, 116)+24)
        return area.adjusted(margin, 50, -margin, -48)

    def _draw_ladder(self, p, area, focal, center):
        c = area.center()
        pitch, roll = self._field("attitude", "pitch"), self._field("attitude", "roll")
        side = min(area.width()*.14, 116)
        color = "instrument.hud"
        if center.isEmpty():
            return
        with clipped(p, center):
            if self._config["show_ladder"] and self._config["density"] != "minimal":
                p.save()
                p.translate(c)
                p.rotate(-float(roll % 360))
                step = 10 if area.width() < 500 else 5
                # 在俯仰梯坐标中剔除裁剪框以外的数字，保留字框以及边缘抗锯齿。
                unroll = QTransform().rotate(float(roll % 360))
                visible = unroll.mapRect(center.translated(-c)).adjusted(-14, -14, 14, 14)
                limit = hypot(center.width(), center.height())*.55
                numbers = area.width() >= 486 and focal*tan(radians(step)) >= 19
                solid, dashed = pen(color, 1.6), pen(color, 1.6, True)
                for a in range(-90, 91, step):
                    if abs(a-pitch) >= 88:
                        continue
                    y = focal*tan(radians(pitch-a))
                    if abs(y) > limit or not visible.top() <= y <= visible.bottom():
                        continue
                    w = min(center.width()*.32, (1 if a else 1.44)*side*.78)
                    for direction in (-1, 1):
                        p.setPen(dashed if a < 0 else solid)
                        p.drawLine(QPointF(direction*w*.55, y), QPointF(direction*w, y))
                        if a:
                            p.drawLine(QPointF(direction*w, y), QPointF(direction*w, y+(4 if a > 0 else -4)))
                            if numbers:
                                label(p, QRectF(direction*(w+18)-15, y-11, 30, 22), str(a), color, "sm")
                p.restore()
            if (command := self._director()) is not None:
                bank, up = command
                y = -focal*tan(radians(up)) if abs(up) < 89 else None
                if y is not None and abs(y) < center.height()*.5:
                    p.save()
                    p.translate(c+QPointF(0, y))
                    p.rotate(bank)
                    p.setPen(pen("instrument.airframe", 2.4))
                    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in
                                              ((-44, -6), (-16, -6), (-8, 3), (0, -5), (8, 3), (16, -6), (44, -6))]))
                    p.restore()
            if (angles := self._vector()) is not None:
                pt = c+QPointF(focal*tan(radians(angles[0])), -focal*tan(radians(angles[1])))
                if center.contains(pt):
                    p.setPen(pen(color, 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(disc(pt, 10))
                    for a in (0, 90, 270):
                        p.drawLine(polar(pt, 10, a), polar(pt, 21, a))

    def _draw_hud(self, p, area, region):
        c = area.center()
        color = "instrument.hud"
        if region.intersects(QRect(0, 0, int(area.width()), 52)):
            self._draw_heading(p, area)
        ready = self.projection_ready()
        center = self._ladder_clip(area)
        if ready and region.intersects(center.adjusted(-2, -2, 2, 2).toAlignedRect()):
            focal = area.width()*.5/tan(radians(self._value("fov")*.5))
            self._draw_ladder(p, area, focal, center)
        p.setPen(pen("instrument.horizon", 2.5))
        p.drawPolyline(QPolygonF([c+QPointF(dx, abs(dx)*.42) for dx in (-16, 0, 16)]))
        compact = area.width() < 500
        width = min(144, max(76, area.width()*.168))
        for side, (key, field, caption) in enumerate((("airspeed", "ias", "ias"), ("altitude", "altitude", "alt"))):
            part = self._parts[key]
            x = area.right()-width-10 if side else 10
            box = QRectF(x, c.y()-20, width, 40)
            if not region.intersects(box.adjusted(-4, -44, 4, 40).toAlignedRect()):
                continue
            p.setBrush(ink("instrument.outline", .68))
            p.setPen(pen(color, 1.6))
            p.drawRoundedRect(box, T("radius.sm"), T("radius.sm"))
            title = self._text(caption)+"   "+part._unit(field)
            label(p, box.translated(0, -40), title, color, "sm", weight="medium")
            number = self._field(key, field)
            value = f"{number:g}" if number is not None else self._text(part.quality(field))
            label(p, box.adjusted(2, 0, -2, 0), value, color, "title.md" if compact else "display", weight="semibold")
            if self._config["density"] == "full" or not ready:
                axis = "roll" if side else "pitch"
                part = self._parts["attitude"]
                text = self._text("bank" if side else "pitch")+"  "+part._format(axis)
                label(p, box.translated(0, 36), text, color, "sm", weight="medium")
        footer = QRectF(10, area.bottom()-38, area.width()-20, 34)
        if not region.intersects(footer.adjusted(-2, -2, 2, 2).toAlignedRect()):
            return
        if self._hover or self._inspect:
            p.fillRect(footer, ink("instrument.outline", .88))
            source = self._channels.readings["calibrated"].source or (self.frame().meta.source if self.frame() else "")
            label(p, footer, self._status()+"   ·   "+self._text("source")+"  "+(source or self._text("unknown")),
                  color, "sm", weight="medium")
        else:
            info = self._text("hud_sim")+"  "+self._format("fov")
            if not compact:
                info += "   ·   "+self._text("hud_"+self._config["density"])
            label(p, footer.adjusted(0, 0, -footer.width()*.46, 0), info, color, "sm", align=Qt.AlignLeft)
            label(p, footer.adjusted(footer.width()*.55, 0, 0, 0), self._status(),
                  color if ready else "instrument.airframe", "sm", align=Qt.AlignRight)


class _TrackMap(MapView):
    """只读局部航迹。无图源时保留独立局部坐标，不合成底图。"""

    _title = "B13"
    _fields = {"surface_id": "str", "own": "point", "track": "deg?"}
    _defaults = {"orientation": "north", "max_skew_ms": 500}
    _choices = {"orientation": ("north", "track")}
    _painted_track = None

    def _track_key(self):
        panel = self.parent()
        if (self._details or self._layers or self._surface is None or self._registration is None
                or not panel._path or panel._expanded or not self._running()):
            return None
        center = self._registration.to_pixel(panel._path[-1])
        home = self._home_pos()
        if center is None or home is None or not self._face().contains(home):
            return None
        return (self.size(), self.devicePixelRatioF(), self.isEnabled(), self.hasFocus(),
                self._surface.cacheKey(), panel._path, self._value("track", trusted=True), center, home)

    def _track_damage(self, current):
        previous = self._painted_track
        if previous is None or current is None or previous[:-1] != current[:-1]:
            return None
        origin, home = current[-2:]
        region = QRegion()
        for end in (home, previous[-1]):
            line = QRectF(origin, end).normalized()
            region |= QRegion(line.adjusted(-26, -26, 26, 26).toAlignedRect())
        return region & QRegion(self.rect())

    def _invalidate(self, *args):
        self._painted_track = None
        super()._invalidate(*args)

    def _update_data(self):
        # 轨迹及配准不变时，旧返航线和新返航线外侧的图面无需再绘制。
        dirty = self._track_damage(self._track_key())
        if dirty is not None:
            self.update(dirty)
        else:
            self._painted_track = None
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        current = self._track_key()
        if current != self._painted_track:
            needed = self._track_damage(current)
            if needed is None:
                needed = QRegion(self.rect())
            self._painted_track = current if needed.subtracted(event.region()).isEmpty() else None

    def _face(self):
        return QRectF(self.rect()).adjusted(0, 0, 0, -34)

    def _scale(self):
        return self.parent()._radius_m/max(1., min(self._face().height(), self._face().width())*.39)

    def _summary(self):
        return self._status()

    def _transform(self):
        if (registration := self.map_transform()) is not None:
            return registration
        if self._own() is None or self._direction() is None or self._face().isEmpty() or abs(self._own()[0]) >= 89.99:
            return None
        return MapTransform(self._value("surface_id"), self._own(), self._face().size().toSize().toTuple(),
                            self._scale(), self._direction(), self._projection())

    def _home_pos(self):
        home = self.parent()._home_point()
        transform = self._transform()
        if home and transform:
            return transform.to_pixel(home)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            panel = self.parent()
            panel.setFocus(Qt.MouseFocusReason)
            home = self._home_pos()
            if home is not None and (event.position()-home).manhattanLength() <= panel._hit_size()*.7:
                panel._toggle_home()
            return
        super().mousePressEvent(event)

    def _draw(self, p, area):
        panel = self.parent()
        face = self._face()
        p.fillRect(face, ink("instrument.scope"))
        transform = self._transform()
        if transform is None:
            label(p, face, panel._text("map_no_position" if not self._own() else "map_no_direction"), "text.secondary")
            return
        with clipped(p, face):
            if self._surface is not None:
                with clipped(p, self._coverage):
                    p.drawImage(face, self._surface)
            else:
                p.setPen(pen("instrument.grid", opacity=.28))
                for i in range(1, 6):
                    x = face.width()*i/6
                    y = face.height()*i/6
                    p.drawLine(QPointF(x, 0), QPointF(x, face.height()))
                    p.drawLine(QPointF(0, y), QPointF(face.width(), y))
            last = None
            p.setPen(pen("instrument.actual", 2.5))
            for sample in panel._path:
                pt = transform.to_pixel(sample) if sample is not None else None
                if last is not None and pt is not None:
                    p.drawLine(last, pt)
                last = pt
            if last is not None:
                home = self._home_pos()
                if home is not None:
                    p.setPen(pen("text.secondary", 1.5, True))
                    p.drawLine(last, home)
                    p.setPen(pen("instrument.draft", 2))
                    p.setBrush(ink("bg.base"))
                    p.drawEllipse(disc(home, 15))
                    label(p, disc(home, 13), panel._text("ground_home"), "instrument.draft", weight="semibold")
                track = self._value("track", trusted=True)
                if track is None:
                    p.setBrush(ink("text.primary"))
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(disc(last, 5))
                else:
                    aircraft(p, last, min(19, face.height()*.095), track-transform.bearing)
                if home is not None and (home-last).manhattanLength() < 24:
                    p.setPen(pen("instrument.draft", 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(disc(home, 20))
            origin = QPointF(26, 29)
            p.setPen(pen("border"))
            p.setBrush(ink("bg.elevated", .95))
            p.drawEllipse(disc(origin, 21))
            marker(p, origin, -transform.bearing+180, -17, 4, role="instrument.actual")
            label(p, disc(origin, 10), panel._text("north"), "text.primary", "sm")
            if panel._expanded and panel._home_point():
                row = QRectF(50, 4, face.width()-54, 32)
                p.fillRect(row, ink("bg.elevated", .97))
                label(p, row, panel._home_info(), "text.primary", "sm", weight="medium")
        state = self._status() if self._provider else panel._text("ground_local")
        footer = QRectF(0, face.bottom(), face.width(), 34)
        label(p, footer.adjusted(4, 0, -110, 0), state, "text.secondary", "sm", align=Qt.AlignLeft)
        distance = 10**floor(log10(self._scale()*min(110, face.width()*.25)))
        length = distance/self._scale()
        p.setPen(pen("text.primary", 2))
        p.drawLine(QPointF(face.right()-length-6, face.bottom()+7), QPointF(face.right()-6, face.bottom()+7))
        label(p, footer.adjusted(0, 6, -6, 0), f"{distance:g} "+panel._text("unit.m"), "text.secondary", "sm",
              align=Qt.AlignRight)


class GroundStationDisplay(CanvasPanel, Composite):
    """只读地面站。选择载具后立即清空旧帧，只接受所选载具的回传。"""

    vehicle_selected = Signal(str, arguments=["vehicle"])
    _title = "B13"
    _surface_below = True
    _fields = {"vehicle": "str", "attitude": "A02", "path": "point[]", "battery": "C06", "link": "A48", "home": "A49", "fix": "C03"}
    _defaults = {"orientation": "north_up", "show_home": True, "trail_size": 80, "vehicle_ids": (),
                 "max_skew_ms": 500}
    _choices = {"orientation": ("north_up", "track_up")}
    _limits = {"trail_size": (1, 100000), "max_skew_ms": (0, 86400000)}
    _parts_spec = {"attitude": Attitude, "battery": BatteryMonitor, "link": DroneLinkStatus,
                   "home": HomeVector, "fix": GnssStatus}
    _preferred, _minimum = (878, 412), (312, 388)

    def __init__(self, parent=None, *, clock=None):
        self._selector = self._map = None
        self._requested = None
        self._path = ()
        self._expanded = False
        self._radius_m = 1.
        self._home_key = None
        super().__init__(parent, clock=clock)
        self._init_surface()

    def _validate_config(self, candidate):
        ids = candidate["vehicle_ids"]
        if (not isinstance(ids, tuple) or any(not isinstance(k, str) or not k.strip() for k in ids)
                or len(ids) != len(set(ids)) or type(candidate["trail_size"]) is not int):
            raise ValueError("载具编号应为非空且不重复的字符串，轨迹上限应为整数")

    def _layout_parts(self):
        if self._selector is None:
            self._selector = ComboBox(parent=self)
            self._selector.textActivated.connect(self.select_vehicle)
            self._selector.setAccessibleName(self._name("vehicle"))
            self._selector.show()
            self._map = _TrackMap(self, clock=self._clock)
            self._map.setFocusPolicy(Qt.NoFocus)
        gap = T("layout.inline.gap")
        self._wide = self.width() >= 664
        self._selector.setGeometry(gap, gap, min(164, self.width()//3), 32)
        area = QRectF(self.rect()).adjusted(gap, 52 if self._wide else 80, -gap, -gap)
        if self._wide:
            w = min(346, area.width()*.38)
            self._side = area.adjusted(area.width()-w, 0, 0, 0)
            area.adjust(0, 0, -w-gap, 0)
        else:
            self._side = area.adjusted(0, area.height()-136, 0, 0)
            area.adjust(0, 0, 0, -140)
        self._map.setGeometry(area.toRect())
        self._map.setVisible(self._ready())

    def _retranslate(self):
        super()._retranslate()
        if self._selector is not None:
            self._selector.setAccessibleName(self._name("vehicle"))
            self._map.update()

    def _configured(self, previous):
        if self._requested and self._config["vehicle_ids"] and self._requested not in self._config["vehicle_ids"]:
            self.reset_stream()
        super()._configured(previous)
        self._after_sync()

    def set_provider(self, provider) -> None:
        """使用可选的外部 WGS84 地图服务。无图时保留独立的局部航迹网格。"""
        self._check_thread()
        self._map.set_provider(provider)

    def on_ui_deactivated(self):
        """停止当前地图请求，释放不再显示的底图。"""
        super().on_ui_deactivated()
        self._map.on_ui_deactivated()

    def on_ui_activated(self):
        """按最后接受的有效位置恢复显示。"""
        super().on_ui_activated()
        self._map.on_ui_activated()

    def selected_vehicle(self) -> str | None:
        """当前等待或正在显示的载具编号。"""
        return self._requested

    def select_vehicle(self, vehicle: str) -> None:
        """选择宿主列出的载具。同步清空全部子表，发出数据选择信号。"""
        self._check_thread()
        if not isinstance(vehicle, str) or not vehicle.strip():
            raise ValueError("载具编号须为非空字符串")
        if self._config["vehicle_ids"] and vehicle not in self._config["vehicle_ids"]:
            raise KeyError(vehicle)
        if vehicle == self._requested and self._ready():
            return
        self._requested = vehicle
        self._map.reset_stream()
        super().reset_stream()
        self.vehicle_selected.emit(vehicle)

    def reset_stream(self):
        """在重播或重新连接时显式解除当前载具锁定。"""
        self._check_thread()
        self._requested = None
        self._map.reset_stream()
        super().reset_stream()

    def set_frame(self, payload):
        """仅接收选中编号的整帧。清空保留当前选择，切换需显式选择或重置。"""
        self._check_thread()
        if isinstance(payload, Mapping):
            key = member(payload.get("vehicle"), "str", self._now(), trusted=True)[0]
            if key and (self._requested and key != self._requested or
                        self._config["vehicle_ids"] and key not in self._config["vehicle_ids"]):
                return
            if not key or not key.strip():
                payload = None
        super().set_frame(payload)

    def _ready(self):
        return bool(self._requested and self._requested == self._value("vehicle", trusted=True))

    def _choices_changed(self):
        ids = self._config["vehicle_ids"] or ((self._requested,) if self._requested else ())
        box = self._selector
        with QSignalBlocker(box):
            if tuple(box.itemText(i) for i in range(box.count())) != ids:
                box.clear()
                box.addItems(ids)
            box.setCurrentIndex(ids.index(self._requested) if self._requested in ids else -1)
            box.setEnabled(bool(ids))

    def _fix(self):
        fix = self._field("fix", "fix")
        integrity = self._field("fix", "integrity")
        return bool(fix and fix.lower() not in ("none", "invalid", "no_fix", "0")
                    and integrity and integrity.lower() in ("valid", "ok"))

    def _path_points(self):
        if (not self._ready() or not self._fix()
                or self._channels.readings["path"].reference not in ("", "WGS84")):
            return ()
        tail = sequence(self._value("path", trusted=True))[-self._config["trail_size"]:]
        return tuple(member(pt, "point", self._now(), trusted=True)[0]
                     if getattr(pt, "reference", "") in ("", "WGS84") else None for pt in tail)

    def _home_point(self):
        if not self._path or self._path[-1] is None or not self._config["show_home"]:
            return None
        part = self._parts["home"]
        dist, bearing = part._distance(), part._bearing()
        if dist is not None and dist < 2.e7 and bearing is not None and part._reference() == "T":
            when = self._channels.readings["path"].sampled_at or self.frame().meta.sampled_at
            stamp = part.data().meta.sampled_at or self.frame().meta.sampled_at
            if (when is None) != (stamp is None) or (stamp and
                    abs((when-stamp).total_seconds())*1000 > self._config["max_skew_ms"]):
                return None
            return destination(self._path[-1], bearing, dist/1852)

    def _after_sync(self):
        if not self._requested:
            self._requested = self._value("vehicle", trusted=True)
        self._choices_changed()
        self._path = self._path_points()
        home = self._home_point()
        if home is None or self._home_key != self._parts["home"]._home_key:
            self._expanded = False
        self._home_key = self._parts["home"]._home_key
        if self._path and (own := self._path[-1]) is not None:
            offsets = [xy for pt in (*self._path, home) if pt and (xy := east_north(own, pt)) is not None]
            extent = max(25., *(hypot(*xy) for xy in offsets))
            # 距离有小幅波动时保持比例尺，超出可视半径立即扩展。收缩留出回差。
            if not self._radius_m*.82 <= extent <= self._radius_m:
                self._radius_m = extent*1.08
            track = None
            if len(self._path) >= 2 and self._path[-2]:
                offset = east_north(self._path[-2], own)
                if offset and hypot(*offset) > .01:
                    track = degrees(atan2(*offset)) % 360
            orientation = self._config["orientation"].removesuffix("_up")
            if (self._map.config()["orientation"] != orientation
                    or self._map.config()["max_skew_ms"] != self._config["max_skew_ms"]):
                self._map.set_config(orientation=orientation, max_skew_ms=self._config["max_skew_ms"])
            self._map.set_view_state(ViewState(surface_id=self._requested, own=own, track=track,
                                               meta=FrameMeta(sampled_at=self._channels.readings["path"].sampled_at or
                                                              self.frame().meta.sampled_at)))
        else:
            self._radius_m = 1.
            self._map.set_view_state(None)
        self._map.setVisible(self._ready())
        self._accessible()

    def _home_info(self):
        pt = self._home_point()
        if pt:
            return self._parts["home"]._home()+"   ·   "+"   ".join(coordinates(self, pt, "dd"))
        return self._text("home_none")

    def _toggle_home(self):
        self._expanded = not self._expanded and bool(self._home_point())
        self._map.update()
        self._accessible()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_H, Qt.Key_Return, Qt.Key_Enter):
            self._toggle_home()
        elif event.key() == Qt.Key_Escape and self._expanded:
            self._toggle_home()
        else:
            super().keyPressEvent(event)

    def _summary(self):
        if not self._ready():
            return "   ".join(filter(None, (self._requested, self._text("ground_pending"))))
        return "   ·   ".join(filter(None, (self._requested, self._home_info() if self._expanded else None,
                                           super()._summary())))

    def _link_text(self):
        link = self._parts["link"]
        key = "DOWN" if "DOWN" in link._index else link.selected_id()
        if key is None:
            return self._name("link")+"  "+self._text("missing")
        return "  ·  ".join((link._name_for(key), link._age_text(key), link._strength(key)[1]))

    def _draw(self, p, area):
        if not self._ready():
            label(p, area, self._text("ground_pending"), "text.secondary", weight="medium")
            return
        fix = self._parts["fix"]
        info = "   ".join((self._name("fix"), fix._format("fix"), fix._format("used")+" "+self._text("C03.satellites"),
                          fix._format("accuracy")))
        header = QRectF(self._selector.geometry()).adjusted(self._selector.width()+8, 0, 0, 0)
        header.setRight(area.right()-12)
        label(p, header.adjusted(0, 0, -header.width()*.44 if self._wide else 0, 0), self._link_text(),
              "instrument.actual", "sm", weight="medium", align=Qt.AlignLeft)
        if not self._wide:
            header = QRectF(10, 44, area.width()-20, 30)
        label(p, header, info, "text.primary", "sm", weight="medium", align=Qt.AlignRight)
        box = self._side
        edge = min(158, box.width()*.5, box.height()*.5) if self._wide else 94
        attitude = self._parts["attitude"]
        face = QRectF(box.x(), box.y(), edge, edge)
        radius = edge*.45
        mask = QPainterPath()
        mask.addEllipse(disc(face.center(), radius))
        with clipped(p, mask):
            pose = self._field("attitude", "pitch"), self._field("attitude", "roll")
            if None not in pose:
                    attitude._horizon(p, face, *pose, circular=True)
            else:
                p.fillRect(face, ink("bg.muted"))
                label(p, face, self._text("missing"), "text.secondary", "sm")
        for i, key in enumerate(("pitch", "roll")):
            row = QRectF(face.right()+8, face.top()+edge*(i+.5)/3, box.right()-face.right()-8, edge/3)
            label(p, row, attitude._name(key), "text.secondary", "sm", align=Qt.AlignLeft)
            label(p, row, attitude._format(key), weight="semibold", align=Qt.AlignRight)
        battery = self._parts["battery"]
        charge = battery._charge()
        if self._wide:
            row = QRectF(box.x(), max(face.bottom()+12, box.bottom()-132), box.width(), 36)
        else:
            row = QRectF(box.x(), box.bottom()-44, box.width(), 32)
        value = f"{charge:g}"+self._text("unit.pct", "%") if charge is not None else self._text("missing")
        caption = self._text("cell_charge")
        label(p, row, caption, "text.secondary", "sm", align=Qt.AlignLeft)
        label(p, row, value, "instrument.actual", "title.md", weight="semibold", align=Qt.AlignRight)
        rail(p, QRectF(row.x(), row.bottom()+2, box.width(), 8), charge, 0, 100, filled=True)
        remaining = self._text("cell_time")+"  "+battery._remaining()
        if self._wide:
            label(p, row.translated(0, 56), remaining, "text.secondary", "sm", align=Qt.AlignLeft)
        else:
            label(p, row.adjusted(76, 0, -58, 0), remaining, "text.secondary", "sm")


class RotorcraftDisplay(AxisSelection, CanvasPanel, Composite):
    """机体双轴漂移图和独立动力读数。所有交互只影响显示范围或查看焦点。"""

    scale_changed = Signal(float, arguments=["span"])
    selection_changed = Signal(str, arguments=["channel"])
    _title = "B14"
    _fields = {"rotor": "A46", "torque": "A33", "controls": "A47", "forward": "m_s?", "right": "m_s?", "height": "A12"}
    _parts_spec = {"rotor": RotorTachometer, "torque": ShaftTorque,
                   "controls": RotorControlPositions, "height": RadioAltimeter}
    _defaults = {"drift_span": 2., "show_rings": True, "max_skew_ms": 100}
    _limits = {"drift_span": (.1, 1000.), "max_skew_ms": (0, 60000)}
    _axes = ("nr", "ne", "torque", "collective")
    _minimum = (292, 394)
    _preferred = (846, 408)

    def __init__(self, parent=None, *, clock=None):
        super().__init__(parent, clock=clock)
        self._init_surface()

    def _layout_parts(self):
        gap = T("layout.inline.gap")
        area = QRectF(self.rect()).adjusted(gap, gap, -gap, -gap)
        if area.width() >= 578:
            w = min(area.width()*.46, area.height()*1.16)
            self._face = area.adjusted(0, 0, w-area.width(), 0)
            self._side = area.adjusted(w+gap, 0, 0, 0)
            self._header = 72
        else:
            h = max(72., area.height()-194)
            self._face = area.adjusted(0, 0, 0, h-area.height())
            self._side = area.adjusted(0, h+gap, 0, 0)
            self._header = 48

    def _rows(self):
        body = self._side.adjusted(0, self._header, 0, -26)
        h = body.height()/len(self._axes)
        return {key: QRectF(body.x(), body.y()+i*h, body.width(), h) for i, key in enumerate(self._axes)}

    def _configured(self, previous):
        super()._configured(previous)
        if self._config["drift_span"] != previous["drift_span"]:
            self.scale_changed.emit(self._config["drift_span"])

    def keyPressEvent(self, event):
        if not self._details and event.key() in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            low, high = self._limits["drift_span"]
            factor = .5 if event.key() == Qt.Key_Minus else 2
            self.set_config(drift_span=max(low, min(high, self._config["drift_span"]*factor)))
            return
        super().keyPressEvent(event)

    def _axis_state(self, key):
        if self.quality(key) != "valid":
            return self.quality(key)
        return "valid" if self._channels.readings[key].reference in ("", "body") else "hover_axes"

    def _drift(self):
        stamps = []
        for key in ("forward", "right"):
            state = self._axis_state(key)
            if state != "valid":
                return None, state
            stamps.append(self._channels.readings[key].sampled_at or self.frame().meta.sampled_at)
        if any(stamps) and (not all(stamps) or
                            abs((stamps[1]-stamps[0]).total_seconds())*1000 > self._config["max_skew_ms"]):
            return None, "time_skew"
        return QPointF(self._value("right"), -self._value("forward")), "valid"

    def _drift_text(self):
        point, state = self._drift()
        if point is None:
            return self._text(state)
        speed = hypot(point.x(), point.y())
        prefix = "↑ " if speed > self._config["drift_span"] else ""
        return f"{prefix}{speed:.2f} "+self._unit("forward")

    def _range_text(self):
        return f"{self._config['drift_span']:g} "+self._unit("forward")

    def _power(self, key):
        if key in ("nr", "ne"):
            part = self._parts["rotor"]
            return (self._text(key, part._name(key)), part._percent_text(key), part._percent(key),
                    part.config()["percent_scale"][1], "rotor", key)
        if key == "collective":
            part = self._parts["controls"]
            return (self._text(key, part._name(key)), part._number(key), part._position(key),
                    100, "controls", key)
        part = self._parts[key]
        absolute, percent = part._values()
        if percent is not None:
            field = "torque_pct" if part.quality("torque_pct") == "valid" else "torque_nm"
            return self._name(key), f"{percent:g}"+part._unit("torque_pct"), percent, 100, key, field
        field = "torque_nm"
        status = part.quality(field) if part.quality(field) != "missing" else part.quality("torque_pct")
        text = part._format(field) if absolute is not None else self._text(status)
        return self._name(key), text, absolute, part.config()["max_nm"], key, field

    def _source_line(self):
        name, _, _, _, part, field = self._power(self._selected)
        return name+"   ·   "+self._provenance(part, field)

    def _velocity(self, key):
        if key == "height":
            part = self._parts[key]
            value, state = part._height()
            return (part._format(key) if value is not None else self._text(state)), state
        state = self._axis_state(key)
        return (self._format(key) if state == "valid" else self._text(state)), state

    def _summary(self):
        if not self._parts:
            return ""
        values = [self._name(key)+" "+self._velocity(key)[0] for key in ("forward", "right", "height")]
        values.extend((self._text("hover_drift")+" "+self._drift_text(), self._text("range")+" "+self._range_text()))
        values.extend(" ".join(self._power(key)[:2]) for key in self._axes)
        return " · ".join((*values, self._source_line()))

    def _update_data(self):
        # 子表均已同步后再计算漂移矢量与读数区，避免中间态触发整窗重画。
        if self._updating_parts:
            return
        box = self._face
        if min(box.width(), box.height()) < 280 or self._side.height() < 360:
            self._update_marks(None)
            return
        c, r = self._geometry_dial()
        point, _ = self._drift()
        end = c
        if point is not None:
            speed = hypot(point.x(), point.y())
            end = c + point*(r/max(speed, self._config["drift_span"]))
        pad = max(10, r*.08+2)
        regions = [QRectF(c, end).normalized().adjusted(-pad, -pad, pad, pad),
                   box.adjusted(0, box.height()-28, 0, 2),
                   self._side.adjusted(0, -2, 0, self._header+2-self._side.height()),
                   self._side.adjusted(0, self._side.height()-30, 0, 2)]
        for row in self._rows().values():
            regions.append(QRectF(row.x()-2, row.center().y()-22, row.width()+4, 44))
        self._update_marks((box, self._selected), *regions)

    def _geometry_dial(self):
        box = self._face
        return box.center(), max(6., min(box.width()*.5-36, box.height()*.5-26))

    def _dial(self, p, c, r):
        p.setPen(pen("instrument.grid", opacity=.7))
        p.setBrush(Qt.NoBrush)
        if self._config["show_rings"]:
            for radius in (r*.5, r):
                p.drawEllipse(disc(c, radius))
        for angle, key in enumerate(("cyclic_front", "right", "cyclic_aft", "left")):
            a = 90*angle
            p.setPen(pen("text.secondary", opacity=.8))
            p.drawLine(c, polar(c, r+4, a))
            for j in range(1, 5):
                tick = polar(c, r*j/4, a)
                p.drawLine(polar(tick, 4, a+90), polar(tick, 4, a-90))
            pos = polar(c, r+16, a)
            label(p, QRectF(pos.x()-18, pos.y()-10, 36, 20), self._text(key), scale="sm", static=True)
        s = min(36., r*.24)
        p.setPen(pen("text.primary", 1.5))
        p.drawEllipse(disc(c, s))
        p.drawLine(c+QPointF(-s*.62, s*1.32), c+QPointF(s*.62, s*1.32))
        p.setBrush(ink("text.primary"))
        p.drawPolygon(QPolygonF([c+QPointF(x*s, y*s) for x, y in
                                ((0, -.78), (.34, -.24), (.14, .45), (0, 1.6), (-.14, .45), (-.34, -.24))]))

    def _draw_face(self, p):
        box = self._face
        c, r = self._geometry_dial()
        self._static.base(p, self, box, lambda q: self._dial(q, c, r))
        point, state = self._drift()
        role = "instrument.actual" if state == "valid" else "instrument.draft"
        if point is not None:
            speed = hypot(point.x(), point.y())
            end = min(1., speed/self._config["drift_span"])*r
            if end > 3:
                vector(p, c, 0, end, degrees(atan2(point.x(), -point.y())), min(r, end*2), role)
            p.setBrush(Qt.NoBrush)
            p.setPen(pen(role, 2))
            p.drawEllipse(disc(c+point*(end/speed) if speed else c, 5))
        label(p, QRectF(box.x(), box.y(), box.width()*.5-20, 22), self._range_text(),
              "text.secondary", "sm", align=Qt.AlignLeft)
        label(p, QRectF(c.x()+19, box.bottom()-22, box.width()*.5-20, 22), self._drift_text(),
              role, "sm", align=Qt.AlignRight, weight="semibold")

    def _draw(self, p, area):
        self._draw_face(p)
        box = self._side
        pad = T("layout.inline.gap")
        for i, key in enumerate(("forward", "right", "height")):
            cell = QRectF(box.x()+i*box.width()/3, box.y(), box.width()/3, self._header)
            value, state = self._velocity(key)
            role = "instrument.actual" if key != "height" else "text.primary"
            label(p, cell.adjusted(0, 0, 0, -cell.height()*.58), self._name(key), "text.secondary", "sm")
            label(p, cell.adjusted(0, cell.height()*.36, 0, -2), value,
                  role if state == "valid" else "instrument.draft", "lg" if cell.width() > 112 else "md",
                  weight="semibold")
        p.setPen(pen("border.strong"))
        y = box.top()+self._header
        p.drawLine(QPointF(box.x(), y), QPointF(box.right(), y))
        for key, row in self._rows().items():
            name, text, value, high, _, _ = self._power(key)
            if key == self._selected:
                p.fillRect(row, ink("instrument.selected", .08))
                p.fillRect(QRectF(row.x(), row.y()+4, 2, row.height()-8), ink("instrument.selected"))
            width = min(112, row.width()*.31)
            left = QRectF(row.x()+pad, row.y(), width-pad, row.height())
            right = QRectF(row.right()-width, row.y(), width-pad, row.height())
            bar = QRectF(left.right()+pad, row.center().y()-4, right.x()-left.right()-2*pad, 8)
            role = "instrument.actual" if key != "collective" else "text.primary"
            rail(p, bar, value, 0, high, role=role, filled=True)
            label(p, left, name, "text.secondary", align=Qt.AlignLeft)
            label(p, right, text, role if value is not None else "instrument.draft",
                  align=Qt.AlignRight, weight="semibold")
        label(p, QRectF(box.x(), box.bottom()-24, box.width(), 24), self._source_line(), "text.secondary", "sm")
