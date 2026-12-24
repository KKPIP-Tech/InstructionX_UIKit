# -*- coding: utf-8 -*-
"""使用真实子表和同帧只读输入的仪表组合。"""

from __future__ import annotations

from math import floor, hypot

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QPainterPath

from .._instruments.model import FlightFrame, VesselFrame, TargetBatch, ViewState
from .._instruments.base import DataInstrument
from .._instruments.channels import finite, member, sequence
from .._instruments.composite import Composite
from .._instruments.echo import PolarView
from .._instruments.geo import coordinates
from .._instruments.vectors import aircraft
from .._instruments.panels import Mosaic
from .._instruments.layers import LayerHost
from .._instruments.drawing import arc, clipped, disc, ink, label, marker, pen, polar, ticks
from ..theme import T
from .flight_instruments import Airspeed, Attitude, BaroAltitude, Heading, TurnCoordinator, VerticalSpeed
from .flight_instruments import FlightLegProgress
from .radar import WeatherRadar
from .situational_displays import AviationMapView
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
                part._horizon(p, face, pitch, roll)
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
        from collections.abc import Mapping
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


class _NavigationMap(AviationMapView):
    """弧形视口与外部图源共用同一个中心，截取以本机为原点的前方扇面。"""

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

    def _weather(self,p,center,radius,angle):
        panel = self.parent()
        wx = panel.instrument("radar")
        if not panel._available("radar"):
            return
        sector = wx._value("sector",trusted=True)
        extent = wx._extent()
        axis = PolarView(center,radius*extent/self._config["range_nm"],extent,
                         panel._true_heading()-angle,False,float(sector[0]),float(sector[1]))
        box = QRectF(self.rect())
        image = wx._grid.image(axis,box,self.devicePixelRatioF(),transparent_zero=True)
        p.save()
        p.setOpacity(.85)
        p.drawImage(box.topLeft(),image)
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
        p.fillRect(area,ink("instrument.scope"))
        if angle is None:
            label(p,area,self._text("map_no_direction"),"text.primary","title.sm")
            return
        path = QPainterPath()
        path.addEllipse(disc(center,r))
        with clipped(p,path):
            if self._registration:
                with clipped(p,self._coverage):
                    p.save()
                    p.setOpacity(.58)
                    p.drawImage(self._face(),self._surface)
                    p.restore()
            self._weather(p,center,r,angle)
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
                label(p,disc(polar(center,r+14,a),17),f"{mark:03d}","text.primary","sm")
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
