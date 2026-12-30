# -*- coding: utf-8 -*-
"""剖面、态势图层与外部视口。宿主负责底图、采样、告警和设备数据。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from math import atan2, ceil, degrees, floor, hypot, radians, sqrt, tan

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainterPath, QPolygonF, QRegion

from .._instruments.base import DataInstrument
from .._instruments.surface import ExternalView
from .._instruments.viewport import LayeredViewport
from .._instruments.vision import ProjectedScene, raster_scene
from .._instruments.readouts import readout, split
from .._instruments.channels import Channels, finite, member, sequence
from .._instruments.drawing import arc, clipped, disc, ink, label, marker, pen, polar
from .._instruments.layers import DataLayer
from .._instruments.intent import IntentEditor
from .._instruments.maps import MapView, distance_to_segment
from .._instruments.geo import coordinates, destination, east_north
from .._instruments.geogrid import MapGridLayer
from .._instruments.vectors import aircraft, vessel
from .._instruments.model import ViewState
from .._instruments import sonar
from ..theme import T


class VerticalProfile(DataInstrument):
    """沿航空器航路或航迹显示同基准高程。每个断点独立中断对应曲线。"""

    station_selected = Signal(float, arguments=["distance_nm"])
    _title = "R09"
    _fields = {"distance": "nm[]", "terrain": "ft?[]", "path": "ft[]", "own_alt": "ft",
               "constraints": "record[]", "datum": "str", "basis": "str"}
    _defaults = {"range_nm": 40, "show_path": True}
    _limits = {"range_nm": (.01, 100000)}
    _preferred = (680, 324)
    _minimum = (310, 230)

    def __init__(self, parent=None, *, clock=None):
        self._distance = None
        self._basis = None
        self._dragging = False
        self._stations = {}
        self._limits_at = ()
        super().__init__(parent, clock=clock)

    def _configured(self, previous):
        self._changed(None)
        self._accessible()

    def _changed(self, previous):
        basis = (self._value("basis",trusted=True), self._value("datum",trusted=True))
        if basis != self._basis:
            self._dragging = False
            self._distance = None
        self._basis = basis
        self._stations.clear()
        self._limits_at = ()
        if not all(basis):
            self._distance = None
            return
        now = self._now()
        limit = self._config["range_nm"]

        def read(value, kind):
            if kind == "ft" and getattr(value,"reference","") not in ("",basis[1]):
                return None
            return member(value, kind, now, trusted=True)[0]

        def height(field, idx):
            items = sequence(self._value(field, trusted=True))
            if idx >= len(items) or self._channels.readings[field].reference not in ("", basis[1]):
                return None
            return read(items[idx], "ft")

        for i, item in enumerate(sequence(self._value("distance", trusted=True))):
            d = read(item,"nm")
            if d is None or d < 0 or d > limit:
                continue
            if self._stations and d <= next(reversed(self._stations)):
                continue
            self._stations[d] = (i, height("terrain", i), height("path", i))
        self._limits_at = tuple((d, alt) for row in sequence(self._value("constraints", trusted=True))
                                if isinstance(row, Mapping) and (d := read(row.get("at"),"nm")) is not None
                                and 0 <= d <= limit and (alt := read(row.get("alt"),"ft")) is not None)
        if self._distance not in self._stations:
            self._distance = next(iter(self._stations), None)

    def selected_distance(self) -> float | None:
        """当前游标的沿程距离，单位海里。基线无效时为空。"""
        return self._distance

    def _summary(self):
        if self._distance is None:
            return super()._summary()
        _, ground, path = self._stations[self._distance]
        def height(v):
            return f"{v:g} "+self._unit("own_alt") if v is not None else self._text("missing")
        return "  ·  ".join((f"{self._distance:g} "+self._text("unit.distance","NM"),
                            self._name("terrain")+" "+height(ground), self._name("path")+" "+height(path)))

    def _choose(self, d):
        if d != self._distance:
            self._distance = d
            self._accessible()
            self.update()
            self.station_selected.emit(d)

    def _plot(self):
        return QRectF(self.rect()).adjusted(62, 44, -28, -60)

    def _pick(self, x):
        if self._stations:
            box = self._plot()
            d = (x-box.x())/max(1.,box.width())*self._config["range_nm"]
            self._choose(min(self._stations, key=lambda station: abs(station-d)))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left,Qt.Key_Right) and self._stations and not self._details:
            keys = tuple(self._stations)
            i = keys.index(self._distance)+(1 if event.key()==Qt.Key_Right else -1)
            self._choose(keys[min(len(keys)-1,max(i,0))])
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button()==Qt.LeftButton and not self._details and self._plot().contains(event.position()):
            self._dragging = True
            self._pick(event.position().x())
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.LeftButton:
            self._pick(event.position().x())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button()==Qt.LeftButton:
            self._dragging = False
            self._pick(event.position().x())
            return
        super().mouseReleaseEvent(event)

    def _draw(self, p, area):
        box = self._plot()
        limit = self._config["range_nm"]
        header = self._format("basis")+"   /   "+self._format("datum")+"   ·   "+self._unit("own_alt")
        label(p, QRectF(10, 3, area.width()-20, 32),
              header+f"    ·    {limit:g} "+self._text("unit.distance","NM"),
              "instrument.actual", weight="semibold")
        if not self._stations or box.isEmpty():
            label(p, box, self._text("empty"), "text.secondary")
            return
        own = self._value("own_alt",trusted=True)
        if self._channels.readings["own_alt"].reference not in ("", self._basis[1]):
            own = None
        heights = [0.] + [h for _,a,b in self._stations.values() for h in (a,b) if h is not None]
        heights.extend(alt for d, alt in self._limits_at)
        if own is not None:
            heights.append(own)
        low = floor(min(heights)/500)*500
        high = max(low+1000, ceil(max(heights)/500)*500+500)

        def point(d, alt):
            return QPointF(box.left()+d/limit*box.width(), box.bottom()-(alt-low)/(high-low)*box.height())

        for i in range(5):
            d, alt = limit*i/4, low+(high-low)*i/4
            pos = point(d,alt)
            p.setPen(pen("instrument.grid", opacity=.4))
            p.drawLine(point(0,alt),point(limit,alt))
            p.drawLine(point(d,low),point(d,high))
            label(p,QRectF(2,pos.y()-10,50,20),f"{alt:g}","text.secondary","sm",align=Qt.AlignRight)
            label(p,QRectF(pos.x()-24,box.bottom()+2,48,22),f"{d:g}","text.secondary","sm")
        previous = None
        for d, (idx, ground, path) in self._stations.items():
            if previous and idx == previous[0]+1:
                _, x, g, h = previous
                if g is not None and ground is not None:
                    p.setBrush(ink("instrument.ground", .78))
                    p.setPen(Qt.NoPen)
                    p.drawPolygon(QPolygonF([point(x,low),point(x,g),point(d,ground),point(d,low)]))
                if self._config["show_path"] and h is not None and path is not None:
                    p.setPen(pen("instrument.selected", 2))
                    p.drawLine(point(x,h),point(d,path))
            previous = idx, d, ground, path
        for d, alt in self._limits_at:
            pos = point(d,alt)
            marker(p, pos+QPointF(0,5), 0, 0, 5, hollow=True)
            if box.width() > 380:
                label(p, QRectF(pos.x()-36,pos.y()-30,72,22), f"{alt:g}", "instrument.selected","sm")
        p.setPen(pen("instrument.actual",1.5,True))
        p.drawLine(point(self._distance,low),point(self._distance,high))
        if own is not None:
            aircraft(p,point(0,own),16,side=True)
        label(p,QRectF(6,area.bottom()-32,area.width()-12,28),self._summary(),"text.primary","sm")


class ResolutionAdvisoryLayer(DataLayer):
    """显示可信的外部决断咨询，不从目标、交通提示或当前升降率生成指引。"""

    _hosts = ("A06", "B02")
    _title = "R07"
    _defaults = {"show_expiry": True, "hatch_restricted": True}
    _fields = {"state": "str", "restricted": "ft_min[][]", "indicated": "ft_min[][]", "expires": "datetime"}

    def __init__(self, *, utc_now=None):
        """回放时可传入返回带时区 datetime 的时钟。单调 TTL 仍使用宿主时钟。"""
        super().__init__()
        self._utc_now = utc_now or (lambda: datetime.now(timezone.utc))
        self._inspecting = False
        self._last_seconds = None

    def _seconds(self):
        end = self._value("expires")
        if end is None:
            return 0
        now = self._utc_now()
        if not isinstance(now, datetime) or now.utcoffset() is None:
            return 0
        return max(0, ceil((end-now).total_seconds()))

    def _bands(self):
        result = []
        for key in ("restricted", "indicated"):
            values = self._value(key)
            if values is None or getattr(values, "ndim", 2) != 2:
                return ()
            for row in values:
                if len(sequence(row)) != 2:
                    return ()
                low, high = (member(v,"ft_min",self._now(),trusted=True)[0] for v in row)
                if low is None or high is None or low >= high:
                    return ()
                result.append((low,high,key))
        ordered = sorted(result)
        if any(a[1] > b[0] for a,b in zip(ordered, ordered[1:])):
            return ()
        return tuple(ordered)

    def is_active(self) -> bool:
        """只有上游 RA 或 SIM、有效期未到、区间可用且未相互冲突时才显示。"""
        return self._value("state") in ("RA","SIM") and self._seconds() > 0 and bool(self._bands())

    def _changed(self):
        self._last_seconds = self._seconds()
        if not self.is_active():
            self._deselect()

    def _deselect(self):
        self._inspecting = False

    def _deadline(self, now):
        end = super()._deadline(now)
        if self._visible and self.is_active():
            dt = (self._value("expires")-self._utc_now()).total_seconds()
            wake = now+max(.001, dt-max(0,ceil(dt)-1))
            return min(wake, end) if end is not None else wake
        return end

    def _refresh(self, now):
        changed = super()._refresh(now)
        seconds = self._seconds()
        if seconds != self._last_seconds:
            self._last_seconds = seconds
            if not seconds:
                self._deselect()
            return True
        return changed

    def _layout(self):
        host = self._host()
        if host._title == "B02":
            if host._compact():
                n = 1 + sum(v.is_visible() and v._title in ("A18","A21") for v in host.layers())
                return QRectF(4,host.height()-32*n,host.width()-8,30), None
            box = host._slots["climb"]
            badge = QRectF(box.x(),box.y(),box.width(),24)
            scale = (box.x()+4, box.center().y()-14, box.height()/2-48, host.instrument("climb"))
            return badge, scale
        face, cells, wide = host._layout()
        badge = QRectF(6,4,host.width()-12,26)
        if face.isEmpty():
            return badge, None
        if wide:
            badge = QRectF(cells[0].x(), 4, cells[0].width(), 26)
        else:
            badge = QRectF(face.right()-100,face.top(),100,26)
        return badge, (face.x()+face.width()*.43-15, face.center().y(), face.height()/2-18, host)

    def _label(self):
        text = self._value("state") or ""
        if self._config["show_expiry"]:
            text += f" · {self._seconds()} "+self._text("unit.expires","s")
        return text

    def _lines(self):
        source = self._channels.readings["state"].source or self.data().meta.source or self._text("missing")
        text = [self._text("ra_label")+" · "+self._label()+" · "+source]
        for low, high, key in self._bands():
            text.append(self._text("ra_"+key)+f"  {low:+g}…{high:+g} "+self._text("unit.ft/min"))
        return text

    def _summary(self):
        return " · ".join(self._lines()) if self.is_active() else ""

    def _input(self, event):
        if not self.is_active():
            return False
        if event.type() == QEvent.KeyPress:
            if self._inspecting and event.key() == Qt.Key_Escape:
                self._inspecting = False
                return True
            if event.key()!=Qt.Key_F2 or event.isAutoRepeat():
                return False
        elif event.type() == QEvent.MouseButtonPress and event.button()==Qt.LeftButton:
            if not self._layout()[0].adjusted(0,-4,0,4).contains(event.position()):
                return False
        else:
            return False
        self._inspecting = not self._inspecting
        self._update()
        return True

    def _paint(self, p):
        if not self.is_active():
            return
        badge, scale = self._layout()
        if scale and scale[2] > 10:
            x, y, r, part = scale
            span = part.config()["span"]
            for lo, hi, key in self._bands():
                if hi <= -span or lo >= span:
                    continue
                top = y-r*min(hi,span)/span
                bottom = y-r*max(lo,-span)/span
                box = QRectF(x, top, 11, bottom-top)
                restricted = key == "restricted"
                p.fillRect(box, ink("danger" if restricted else "instrument.actual", .85))
                if restricted and self._config["hatch_restricted"]:
                    with clipped(p, box):
                        p.setPen(pen("instrument.horizon", 1))
                        for z in range(-6, int(box.height()),7):
                            p.drawLine(QPointF(x,top+z), QPointF(x+11,top+z+6))
                elif not restricted and box.height() > 14:
                    label(p, box, "+", "instrument.horizon","sm",weight="semibold")
        p.fillRect(badge, ink("primary.subtle"))
        label(p,badge,self._label(),"instrument.selected","sm",weight="semibold")
        if self._inspecting:
            host = self._host()
            lines = self._lines()
            h = min(host.height()-8,len(lines)*24+8)
            w = min(host.width()-8,308)
            box = QRectF(host.width()-w-4, min(badge.bottom()+4,host.height()-h-4),w,h)
            p.fillRect(box,ink("bg.elevated"))
            with clipped(p,box):
                for i,text in enumerate(lines):
                    label(p, QRectF(box.x()+4,box.y()+4+i*24,w-8,24),text,"text.primary","sm")


class AviationMapView(MapView):
    """显示外部航空图面、航段和本机位置。平移与选中不会改写宿主的活动航段。"""

    leg_selected = Signal(int, arguments=["index"])
    _title = "R24"
    _fields = {"surface_id": "str", "own": "point?", "track": "deg?", "heading": "deg?", "flight_plan": "point[]", "active_leg": "int", "cycle": "str", "fix": "str"}
    _defaults = {"orientation": "track", "range_nm": 40, "max_skew_ms": 500, "request_timeout_ms": 5000}
    _choices = {"orientation": ("north","heading","track")}
    _limits = {"range_nm": (.05,2048), "max_skew_ms": (0,86400000), "request_timeout_ms": (1,300000)}

    def __init__(self, parent=None, *, clock=None):
        self._leg = None
        self._route = ()
        super().__init__(parent, clock=clock)

    def _own(self):
        fix = (self._value("fix",trusted=True) or "").upper()
        if fix and fix not in ("INVALID","LOST","NONE","NO FIX","FAIL","OFF","STALE","MISSING"):
            return super()._own()

    def _fix(self):
        if self._own() is None:
            return self._text("map_no_position")
        mode = self._value("fix")
        return self._text("map_estimated") if mode.upper() in ("DR","EST","ESTIMATED") else mode

    def _changed(self, previous):
        raw = self._value("flight_plan",trusted=True)
        ref = self._channels.readings["flight_plan"].reference
        now = self._now()
        route = tuple(member(v,"point",now,trusted=True)[0]
                      if getattr(v,"reference","") in ("","WGS84") else None
                      for v in sequence(raw)) if ref in ("","WGS84") else ()
        if route != self._route:
            self._leg = None
        self._route = route
        super()._changed(previous)

    def _clear_selection(self):
        self._leg = None

    def selected_leg(self) -> int | None:
        """返回查看中的航段起点下标。活动航段由输入快照决定。"""
        return self._leg

    def set_selected_leg(self, index: int | None) -> None:
        """选择连续有效的两个航路点间的航段，传入 None 清除查看。"""
        self._check_thread()
        if index is not None and (type(index) is not int or not 0<=index<len(self._route)-1 or
                                  None in self._route[index:index+2]):
            raise ValueError("无对应航段")
        if index != self._leg:
            self._leg = index
            self._accessible()
            self.update()
            if index is not None:
                self.leg_selected.emit(index)

    def _pick(self, point):
        points = [self._screen(pt) for pt in self._route]
        distances = [(distance_to_segment(point,a,b),i) for i,(a,b) in enumerate(zip(points,points[1:]))
                     if a is not None and b is not None]
        if distances and min(distances)[0] <= self._hit_size()/2:
            self.set_selected_leg(min(distances)[1])
        else:
            self.set_selected_leg(None)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_PageUp,Qt.Key_PageDown) or self._details and key in (Qt.Key_Up,Qt.Key_Down):
            ids = [i for i in range(len(self._route)-1) if None not in self._route[i:i+2]]
            if ids:
                step = 1 if key in (Qt.Key_Down,Qt.Key_PageDown) else -1
                i = ids.index(self._leg)+step if self._leg in ids else (0 if step>0 else -1)
                self.set_selected_leg(ids[i%len(ids)])
            return
        if not self._details:
            if key in (Qt.Key_N,Qt.Key_T,Qt.Key_H):
                self.set_config(orientation={Qt.Key_N:"north",Qt.Key_T:"track",Qt.Key_H:"heading"}[key])
                return
            if key==Qt.Key_Escape and self._leg is not None and self._origin is None:
                self.set_selected_leg(None)
                return
        super().keyPressEvent(event)

    def _heading(self):
        mode = self._text("map_"+self._config["orientation"])
        angle = self._direction()
        direction = (f" {angle:03.0f}"+self._unit("heading")) if angle is not None else ""
        return "   ·   ".join((self._fix(), mode+direction,
                             f'{self._config["range_nm"]:g} '+self._text("unit.range","NM"), self._format("cycle")))

    def _footer(self):
        leg = self._value("active_leg",trusted=True)
        number = str(leg+1) if leg is not None and 0<=leg<len(self._route)-1 else self._text("blank")
        parts = [self._status(), self._name("active_leg")+" "+number]
        if self._leg is not None:
            parts.append(self._text("map_leg")+f" {self._leg+1}")
        return "  ·  ".join(parts)

    def _draw_details(self, p, area):
        if not self._route:
            return super()._draw_details(p,area)
        label(p,QRectF(10,6,area.width()-20,28),self._footer(),weight="medium")
        line = self._hit_size()
        count = max(1,int((area.height()-48)/line))
        index = self._leg if self._leg is not None else self._value("active_leg", trusted=True)
        if index is None or not 0<=index<len(self._route):
            index = 0
        start = max(0,min(index-1,len(self._route)-count))
        for i, pt in enumerate(self._route[start:start+count], start):
            box = QRectF(12,40+(i-start)*line,area.width()-24,line)
            if index==i:
                p.fillRect(box,ink("primary.subtle"))
            text = "   ".join(coordinates(self,pt,"dm")) if pt else self._text("missing")
            label(p,box,f"{i+1:02d}   ·   "+text,"text.primary","md")

    def _annotations(self, p):
        current = self._value("active_leg",trusted=True)
        points = [self._screen(pt) for pt in self._route]
        for i, (a,b) in enumerate(zip(points,points[1:])):
            if a is None or b is None:
                continue
            if i==self._leg:
                p.setPen(pen("instrument.draft",8,opacity=.50))
                p.drawLine(a,b)
            p.setPen(pen("instrument.selected" if i==current else "text.secondary",
                         3 if i==current else 1.6, i!=current))
            p.drawLine(a,b)
        for i, point in enumerate(points):
            if point is None:
                continue
            active = current is not None and i in (current,current+1)
            role = "instrument.selected" if active else "text.secondary"
            p.setBrush(ink("bg.elevated"))
            p.setPen(pen(role,2))
            p.drawEllipse(disc(point,5 if active else 3.5))
            if active or self.width()>=480:
                label(p, QRectF(point.x()+8,point.y()-15,48,22), f"{i+1:02d}", role, "sm",
                      align=Qt.AlignLeft,weight="semibold")
        pos = self._screen(self._own())
        if pos is not None:
            heading = self._value("heading",trusted=True)
            p.setBrush(ink("bg.elevated",.84))
            p.setPen(pen("instrument.actual",1.5,self._fix()==self._text("map_estimated")))
            p.drawEllipse(disc(pos,17))
            if heading is not None and self._channels.readings["heading"].reference in ("","T"):
                aircraft(p,pos,13,heading-self._registration.bearing)
            else:
                p.setBrush(ink("instrument.actual"))
                p.drawEllipse(disc(pos,4))


class TerrainAwareness(MapGridLayer):
    """仅着色外部相对高差，地形告警独立接入。高差不产生告警或机动建议。"""

    cell_selected = Signal(int, int, arguments=["row","column"])
    _title = "R08"
    _fields = {"bounds": "point[]", "relative_height": "ft[][]", "covered": "bool[][]", "obstacles": "point[]", "taws": "str"}
    _defaults = {"palette":"terrain","show_obstacles":True,"levels_ft":(-1000,-500,0)}
    _choices = {"palette":("terrain","mono")}
    _channel = "relative_height"
    _time_aligned = True
    _always_summarize = True

    def __init__(self):
        self._selected = self._pressed = None
        self._expanded = False
        super().__init__()

    def _validate_config(self, options):
        levels = options["levels_ft"]
        if (not isinstance(levels,tuple) or len(levels)!=3 or not all(map(finite,levels))
                or not levels[0]<levels[1]<levels[2]):
            raise ValueError("高差图例需要三个从小到大的英尺分界值")

    def _deselect(self):
        self._selected = self._pressed = None
        self._expanded = False

    def _changed(self):
        old = self._grid
        super()._changed()
        if (self._grid is None or old is None or old.corners!=self._grid.corners
                or old.values.shape!=self._grid.values.shape):
            self._deselect()

    def _problem(self):
        if self._host() and self._host()._own() is None:
            return "map_no_position"
        if self._channels.readings[self._channel].reference not in ("","REL","relative"):
            return "ref_mismatch"
        return super()._problem()

    def selected_cell(self) -> tuple | None:
        """返回当前查看的行列索引。不存在有效配准时返回空。"""
        return self._selected if self._visible and not self._problem() else None

    def _choose(self, row, col):
        grid = self._grid
        row = max(0,min(row,grid.rows-1))
        col = max(0,min(col,grid.cols-1))
        if (row,col) != self._selected:
            self._selected = row,col
            self._update()
            self.cell_selected.emit(row,col)

    def _input(self, event):
        host = self._host()
        if self._problem():
            return False
        if event.type()==QEvent.MouseButtonPress and event.button()==Qt.LeftButton:
            self._pressed = event.position() if host.width()>=420 and host._face().contains(event.position()) else None
        if event.type()==QEvent.MouseButtonRelease and event.button()==Qt.LeftButton and self._pressed is not None:
            d = event.position()-self._pressed
            self._pressed = None
            cell = self._grid.index(host,event.position())
            if cell is not None and d.manhattanLength()<5:
                self._choose(*cell)
                host._cancel_drag()
                return True
        if event.type()!=QEvent.KeyPress:
            return False
        key = event.key()
        if key==Qt.Key_Escape and self._selected is not None:
            if self._expanded:
                self._expanded = False
            else:
                self._deselect()
        elif key in (Qt.Key_Return,Qt.Key_Enter) and self._selected is not None:
            self._expanded = not self._expanded
        elif key in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down) and not event.modifiers():
            r,c = self._selected or self._grid.index(host,host._face().center()) or (0,0)
            self._choose(r+int(key==Qt.Key_Down)-int(key==Qt.Key_Up), c+int(key==Qt.Key_Right)-int(key==Qt.Key_Left))
        else:
            return False
        self._update()
        return True

    def _info(self):
        if not self._visible:
            return self._text("terrain_hidden")
        problem = self._problem()
        if problem:
            return self._text(problem)
        if self._selected is None:
            return self._text(self._grid_state)
        r,c = self._selected
        value = self._grid.value(r,c)
        info = f"[{r+1},{c+1}]  "+(self._text("uncovered") if value is None else
                                       f"{value:+g} "+self._text("unit.relative_height","ft"))
        if self._expanded:
            info += " · "+(self._channels.readings[self._channel].source or self.data().meta.source or
                            self._text("missing"))
        return info

    def _summary(self):
        state = self._value("taws")
        if state is None:
            state = self._text(self.quality("taws"))
        if state in ("INHIBIT", "INHIBITED"):
            state = self._text("taws_inhibit")
        return self._text("taws_status")+" "+state+"  ·  "+self._info()

    def _roles(self):
        if self._config["palette"]=="mono":
            return ("bg.muted","border.strong","text.secondary","text.primary")
        return ("instrument.scope","instrument.echo.1","instrument.echo.2","instrument.echo.3")

    def _paint(self, p):
        if self._problem() or self._host().width()<420:
            return
        import numpy as np
        host, grid = self._host(), self._grid
        levels = np.searchsorted(self._config["levels_ft"],grid.values,side="right")
        grid.draw(host,p,levels,self._roles(),.68)
        if self._config["show_obstacles"] and self._channels.readings["obstacles"].reference in ("","WGS84"):
            for i,v in enumerate(sequence(self._value("obstacles"))):
                if getattr(v,"reference","") not in ("","WGS84"):
                    continue
                pt = member(v,"point",self._now(),trusted=True)[0]
                pos = host.project(pt)
                if pos is not None:
                    p.setPen(pen("text.primary",2))
                    p.setBrush(ink("bg.elevated"))
                    p.drawPolygon(QPolygonF([pos+QPointF(x,y) for x,y in ((-8,6),(0,-10),(8,6))]))
                    box = QRectF(pos.x()-38,pos.y()-34,76,20)
                    p.fillRect(box,ink("bg.elevated",.96))
                    label(p,box,self._text("terrain_obstacle")+f" {i+1}","text.primary","sm")
        if self._selected is not None:
            row,col = self._selected
            matrix = grid.transform(host)
            poly = matrix.map(QPolygonF(QRectF(col,row,1,1)))
            p.setBrush(Qt.NoBrush)
            for role, width in (("bg.base",4),("text.primary",2)):
                p.setPen(pen(role,width))
                p.drawPolygon(poly)

    def _paint_status(self,p):
        box = self._badge()
        self._draw_badge(p,box)
        label(p,box.adjusted(4,0,-4,0),self._summary(),"text.primary","sm",weight="medium")
        if self._visible and self._grid is not None and not self._problem():
            rect = self._legend(256,26)
            self._draw_badge(p,rect)
            step = (rect.width()-38)/4
            for i,role in enumerate(self._roles()):
                x = rect.x()+5+i*step
                p.fillRect(QRectF(x,rect.y()+8,9,10),ink(role))
                if i<3:
                    label(p,QRectF(x+9,rect.y(),step-8,26),f'{self._config["levels_ft"][i]:g}',"text.primary","sm")
            label(p,rect.adjusted(0,0,-9,0),self._text("unit.relative_height","ft"),"text.secondary","sm",
                  align=Qt.AlignRight)


class DatalinkWeatherLayer(MapGridLayer):
    """按 UTC 生成时次查看数据链产品。过期或未来时次只保留时间与状态。"""

    product_selected = Signal(str,str,arguments=["product","issued_at"])
    _title = "R10"
    _fields = {"product": "str", "issued_at": "datetime", "valid_until": "datetime", "bounds": "point[]", "bins": "int[][]", "covered": "bool[][]"}
    _defaults = {"show_age":True,"opacity":.8}
    _limits = {"opacity":(0,1)}
    _channel = "bins"
    _limit = 8

    def __init__(self, *, utc_now=None):
        """utc_now 可绑定回放时钟，须返回带时区的时间。"""
        self._utc_now = utc_now or (lambda:datetime.now(timezone.utc))
        self._products = {}
        self._stamp = self._identity = self._last = None
        self._expanded = False
        super().__init__()

    def product_times(self) -> tuple:
        """列出当前产品缓存的 UTC 时刻，按生成时间升序排列，最多八个。"""
        return tuple(sorted(self._products))

    def selected_time(self) -> datetime | None:
        """返回查看中的 UTC 生成时间，独立于最近接收帧的顺序。"""
        return self._stamp

    def set_selected_time(self, issued_at: datetime | None) -> None:
        """查看缓存内的带时区时次。None 回到最新时次，程序设置不触发用户选择信号。"""
        self._check_thread()
        if issued_at is None:
            stamp = max(self._products, default=None)
        else:
            if not isinstance(issued_at, datetime) or issued_at.utcoffset() is None:
                raise ValueError("天气产品的生成时刻须带时区")
            stamp = issued_at.astimezone(timezone.utc)
            if stamp not in self._products:
                raise ValueError("当前缓存中没有该时次")
        if stamp != self._stamp:
            self._stamp = stamp
            self._read_sample()
            self._update()

    def _sample(self):
        return self._products.get(self._stamp, self._channels)

    def _deselect(self):
        self._expanded = False
        self._stamp = max(self._products,default=None)
        self._read_sample()

    def _read_sample(self):
        sample = self._sample()
        sample.refresh(self._now())
        self._load_grid(sample)
        self._last = self._timing()[:2]

    def _changed(self):
        issued = self._value("issued_at")
        until = self._value("valid_until")
        name = self._value("product")
        if not name or issued is None or until is None or until<=issued:
            self._products.clear()
            self._identity = None
            self._deselect()
            return
        meta = self.data().meta
        identity = (name,meta.source,meta.channel,meta.session,self._channels.readings["bins"].source)
        if identity!=self._identity:
            self._products.clear()
            self._identity = identity
            self._expanded = False
        latest = max(self._products,default=None)
        stamp = issued.astimezone(timezone.utc)
        # 时次回看不重置入口序号，也不延长任一读数的首次接收时间。
        sample = Channels(self._fields)
        sample.publish(self.data(),self._now())
        self._products[stamp] = sample
        if len(self._products)>self._limit:
            self._products.pop(min(self._products))
        if self._stamp==latest or self._stamp not in self._products:
            self._stamp = max(self._products)
        self._read_sample()

    def _timing(self):
        sample = self._sample()
        for field in ("product","issued_at","valid_until"):
            if sample.states[field]!="valid":
                return sample.states[field],None,None
        now = self._utc_now()
        stamp = sample.value("issued_at")
        end = sample.value("valid_until")
        if (not isinstance(now,datetime) or now.utcoffset() is None or not sample.value("product")
                or stamp>=end):
            return "invalid",None,None
        sec = (now-stamp).total_seconds()
        if sec<0:
            return "wx_future",None,-sec
        age = int(sec//60)
        if now>=end:
            return "stale",age,60-sec%60
        return None,age,min(60-sec%60,(end-now).total_seconds())

    def _problem(self):
        return self._timing()[0] or super()._problem()

    def _deadline(self, now):
        candidates = [super()._deadline(now), self._sample().deadline]
        if self._visible:
            delay = self._timing()[2]
            if delay is not None:
                candidates.append(now+max(.001,delay))
        return min((v for v in candidates if v is not None),default=None)

    def _refresh(self, now):
        changes = self._channels.refresh(now)
        for change in changes:
            self.quality_changed.emit(*change)
        sample = self._sample()
        if sample.refresh(now) or sample.member_expired or (sample is self._channels and changes):
            self._read_sample()
            return True
        timing = self._timing()[:2]
        if timing!=self._last:
            self._last = timing
            return True
        return bool(changes)

    def _select(self, stamp):
        if stamp!=self._stamp:
            self.set_selected_time(stamp)
            self.product_selected.emit(self._identity[0],stamp.isoformat())

    def _status_height(self):
        host = self._host()
        n = 1 + int(host.width()>=440 and self._stamp is not None) + 2*int(self._expanded)
        return n*(host._hit_size()+1)

    def _tabs(self):
        host = self._host()
        if host.width()<440 or not self._stamp:
            return ()
        stamps = self.product_times()
        n = min(int((host.width()-88)/72),len(stamps))
        start = min(max(0,stamps.index(self._stamp)-n//2),len(stamps)-n)
        badge = self._badge()
        return tuple((stamp,QRectF(badge.right()-(n-i)*72,badge.bottom()+3,70,badge.height()))
                     for i,stamp in enumerate(stamps[start:start+n]))

    def _input(self,event):
        if self._stamp is None:
            return False
        stamps = self.product_times()
        if event.type()==QEvent.MouseButtonPress and event.button()==Qt.LeftButton:
            for stamp,rect in self._tabs():
                if rect.contains(event.position()):
                    self._select(stamp)
                    return True
            if not self._badge().contains(event.position()):
                return False
            self._expanded = not self._expanded
        elif event.type()==QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Left,Qt.Key_Right) and not event.modifiers():
                step = -1 if key==Qt.Key_Left else 1
                self._select(stamps[(stamps.index(self._stamp)+step)%len(stamps)])
                return True
            if key in (Qt.Key_Enter,Qt.Key_Return):
                self._expanded = not self._expanded
            elif key==Qt.Key_Escape and self._expanded:
                self._expanded = False
            else:
                return False
        else:
            return False
        self._update()
        return True

    def _times(self):
        stamp = self._stamp
        end = self._sample().value("valid_until")
        if not stamp or end is None:
            return ""
        end = end.astimezone(timezone.utc)
        return (f'{self._text("wx_issue")} {stamp:%Y-%m-%d %H:%M}  '
                f'{self._text("wx_until")} {end:%m-%d %H:%M} {self._text("wx_utc")}')

    def _age(self):
        age = self._timing()[1]
        if age is not None and self._config["show_age"]:
            return f'{self._text("wx_age")} {age:d} '+self._text("wx_min")
        if self._stamp:
            return f'{self._stamp:%H:%M} '+self._text("wx_utc")
        return ""

    def _title_line(self):
        name = self._sample().value("product") or self._text("blank")
        history = self._stamp and self._stamp!=max(self._products)
        return self._text("wx_archive" if history else "wx_history")+" · "+name

    def _summary(self):
        fields = [self._title_line(),self._age(),self._text(self._problem() or self._grid_state),self._times()]
        if self._sample().packet:
            fields.append(self._sample().packet.meta.source)
        return " · ".join(filter(None,fields))

    def _paint(self,p):
        if self._problem():
            return
        import numpy as np
        roles = ("",)+tuple("instrument.echo."+str(i) for i in range(1,5))
        self._grid.draw(self._host(),p,np.clip(self._grid.values,0,4).astype("u1"),roles,self._config["opacity"])

    def _paint_status(self,p):
        if not self._visible:
            return
        box = self._badge()
        self._draw_badge(p,box)
        problem = self._problem()
        age = self._age()
        if problem:
            time = f" {self._stamp:%H:%M}" if self._stamp else ""
            age = self._text(problem)+time
        half = min(170,box.width()*.54)
        label(p,box.adjusted(5,0,-half,0),self._title_line(),"text.primary","sm",weight="medium")
        label(p,QRectF(box.right()-half,box.y(),half-4,box.height()),age,
              "text.primary" if problem else "instrument.actual","sm",weight="semibold")
        y = box.bottom()+3
        for stamp,rect in self._tabs():
            self._draw_badge(p,rect)
            if stamp==self._stamp:
                p.setPen(pen("instrument.selected",3))
                p.drawLine(rect.bottomLeft()+QPointF(3,-2),rect.bottomRight()-QPointF(3,2))
            label(p,rect,f"{stamp:%H:%M}","text.primary","sm")
            y = rect.bottom()+3
        if self._expanded:
            source = self._sample().packet.meta.source or self._text("missing")
            info = (self._times(),self._age()+" · "+source)
            if box.width()<320 and self._stamp:
                end = self._sample().value("valid_until")
                info = (f'{self._text("wx_issue")} {self._stamp:%m-%d %H:%M} '+self._text("wx_utc"),
                        f'{self._text("wx_until")} {end.astimezone(timezone.utc):%m-%d %H:%M}'
                        if end is not None else self._text("stale"))
            for part in info:
                rect = QRectF(box.x(),y,box.width(),box.height())
                self._draw_badge(p,rect)
                label(p,rect.adjusted(4,0,-4,0),part,"text.primary","sm")
                y = rect.bottom()+1
        legend = self._legend(224,26)
        self._draw_badge(p,legend)
        from PySide6.QtGui import QBrush
        p.fillRect(legend.adjusted(6,5,20-legend.width(),-5),
                   QBrush(ink("text.primary"),Qt.BDiagPattern))
        label(p,legend.adjusted(24,0,-96,0),self._text("uncovered"),"text.secondary","sm",align=Qt.AlignLeft)
        for i in range(4):
            p.fillRect(QRectF(legend.right()-92+22*i,legend.top()+7,18,12),ink("instrument.echo."+str(i+1)))


class NauticalChartView(MapView):
    """外部海图视口。配准和视野通过验证后，才会显示同基准的标注与船位。"""

    viewport_changed = Signal(int,tuple,int,arguments=["revision","center","scale"])
    _title = "R14"
    _route_cache_limit = 4096
    _fields = {"surface_id":"str","center":"point","scale":"int","projection":"str","revision":"int",
               "own":"point?","heading":"deg?","track":"deg?","route":"point[]?"}
    _defaults = {"orientation":"north","follow":True,"max_skew_ms":500,
                 "pixel_mm":.28,"request_timeout_ms":5000}
    _choices = {"orientation":("north","heading","track")}
    _limits = {"pixel_mm":(.01,10),"max_skew_ms":(0,86400000),"request_timeout_ms":(1,300000)}

    def __init__(self,parent=None,*,clock=None):
        self._painted_map = None
        self._local_scale = None
        self._revision = 0
        self._wheel = None
        self._following = True
        self._inspected = None
        super().__init__(parent,clock=clock)
        self._wheel = QTimer(self,singleShot=True,interval=110)
        self._wheel.timeout.connect(self._navigate)

    def _chart_key(self):
        if (self._details or self._origin is not None or self._registration is None
                or self._surface is None or self._own() is None or not self._running()
                or len(sequence(self._value("route", trusted=True))) > self._route_cache_limit):
            return None
        layers = self._layer_key()
        if layers is None:
            return None
        return (self.size(), self.devicePixelRatioF(), self.hasFocus(), self.isEnabled(),
                self._surface.cacheKey(), self._registration, self._route(), self._own(), self._inspected,
                self._heading(), self._footer(), layers)

    def _update_data(self):
        # 只有底图、配准、航路、目标与本船位置均不变时，新艏向才只影响船形。
        if self._painted_map is not None and self._painted_map == self._chart_key():
            position = self.project(self._own())
            if position is not None:
                self.update(disc(position, 24).toAlignedRect())
                return
        self._painted_map = None
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        key = self._chart_key()
        if key != self._painted_map:
            self._painted_map = key if QRegion(self.rect()).subtracted(event.region()).isEmpty() else None

    def _invalidate(self, *args):
        self._painted_map = None
        super()._invalidate(*args)

    def _projection(self):
        return self._value("projection",trusted=True)

    def _own(self):
        when = self._channels.readings["own"].sampled_at
        stamp = self.view_state().meta.sampled_at if self.view_state() else None
        if when and stamp and abs((when-stamp).total_seconds())*1000>self._config["max_skew_ms"]:
            return None
        return super()._own()

    def _home(self):
        if self._following and self._own() is not None:
            return self._own()
        if self._channels.readings["center"].reference in ("","WGS84"):
            return self._value("center",trusted=True)

    def is_following(self) -> bool:
        """是否跟随有效船位。手动平移后暂停，Home 恢复。"""
        return self._following and self._center is None and self._own() is not None

    def view_scale(self) -> int | None:
        """视口当前的比例尺分母。宿主请求快照保持不变。"""
        n = self._value("scale",trusted=True)
        if n is not None and 1<=n<=1_000_000_000:
            return self._local_scale or n

    def viewport_revision(self) -> int:
        """读取本次视野的版本号，与图源全局请求编号分离。"""
        return self._revision

    def _scale(self):
        scale = self.view_scale()
        return scale*self._config["pixel_mm"]/1000 if scale else None

    def _prepare_request(self):
        revision = self._value("revision",trusted=True)
        if revision is None or not 0<=revision<2**31:
            return None,"invalid"
        if self._scale() is None:
            return None,"chart_scale_error"
        if self._channels.readings["center"].reference not in ("","WGS84"):
            return None,"ref_mismatch"
        state,error = super()._prepare_request()
        if error:
            return None,error
        return ViewState(dict(state)|{"scale":self.view_scale(),"revision":self._revision},
                         meta=state.meta),None

    def _validate_surface(self,state,registration):
        status = super()._validate_surface(state,registration)
        if status in ("ok","partial","overscale") and registration.revision!=state["revision"]:
            return "view_mismatch"
        return status

    def set_view_state(self, payload: ViewState | Mapping | None) -> None:
        """发布新视野。同源同会话中，修订号低于上次已接收宿主快照的请求会丢弃。"""
        self._check_thread()
        prev = self.view_state()
        if isinstance(payload,Mapping) and prev:
            meta = getattr(payload,"meta",None)
            now = self._now()
            rid = member(payload.get("revision"),"int",now,trusted=True)[0]
            sid = member(payload.get("surface_id"),"str",now,trusted=True)[0]
            last = self._value("revision",trusted=True)
            if (last is not None and rid is not None and rid<last and sid==self._value("surface_id")
                    and getattr(meta,"source","")==prev.meta.source
                    and getattr(meta,"session","")==prev.meta.session):
                self.refresh_data()
                return
        super().set_view_state(payload)

    def _changed(self,previous):
        rev = self._value("revision",trusted=True)
        rev = rev if rev is not None and 0<=rev<2**31 else 0
        frame = self.view_state()
        reset = not previous or not frame or self._identity()!=self._context or (
            frame.meta.source,frame.meta.session)!=(previous.meta.source,previous.meta.session)
        if reset or rev>self._revision or (previous and
                member(previous.get("projection"),"str",self._now(),trusted=True)[0]!=self._projection()):
            self._revision = rev
            self._local_scale = self._center = self._inspected = None
            self._following = self._config["follow"]
        elif (previous and frame and member(previous.get("scale"),"int",self._now(),trusted=True)[0]
              !=self._value("scale",trusted=True)):
            self._local_scale = None
        super()._changed(previous)

    def _configured(self,previous):
        if previous["follow"]!=self._config["follow"]:
            self._center = None
            self._following = self._config["follow"]
        super()._configured(previous)

    def _discard(self):
        if self._wheel is not None:
            self._wheel.stop()
        super()._discard()

    def _navigate(self):
        if self._center is not None:
            self._following = False
        center,scale = self.center_position(),self.view_scale()
        if center is None or scale is None or self.quality("revision")!="valid":
            self._request()
            return
        self._revision = min(self._revision+1,2**31-1)
        self._request()
        self.viewport_changed.emit(self._revision,center,scale)

    def follow_position(self) -> None:
        """恢复跟随本船。船位缺失时回到宿主输入的中心。"""
        self._check_thread()
        self._following = True
        super().follow_position()

    def _zoom(self,step,*,wheel=False):
        scale = self.view_scale()
        if scale is None:
            return
        n = max(1,min(1_000_000_000,round(scale*2**-step)))
        if scale==n:
            return
        self._local_scale = n
        self._cancel_drag()
        if wheel:
            self._discard()
            self._present("waiting")
            self._wheel.start()
        else:
            self._navigate()

    def wheelEvent(self,event):
        if not self._details and self.hasFocus() and self._face().contains(event.position()) and event.angleDelta().y():
            self._zoom(1 if event.angleDelta().y()>0 else -1,wheel=True)
            event.accept()
            return
        super().wheelEvent(event)

    def _route(self):
        row = self._channels.readings["route"]
        if row.reference not in ("","WGS84"):
            return ()
        stamp = self.view_state().meta.sampled_at if self.view_state() else None
        def aligned(pt):
            when = getattr(pt,"sampled_at",None) or row.sampled_at
            return (getattr(pt,"reference","") in ("","WGS84") and
                    (when is None or stamp is not None and
                     abs((when-stamp).total_seconds())*1000<=self._config["max_skew_ms"]))
        return tuple(member(pt,"point",self._now(),trusted=True)[0] if aligned(pt) else None
                     for pt in sequence(self._value("route",trusted=True)))

    def _pick(self,point):
        pos = self.position_at(point)
        if pos is not None:
            self._inspected = pos
            self._accessible()
            self.update()

    def _clear_selection(self):
        self._inspected = None

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape and self._inspected is not None and not self._details and self._origin is None:
            self._inspected = None
            self._accessible()
            self.update()
            return
        super().keyPressEvent(event)

    def _status(self):
        if self._surface_status in ("no_provider","no_surface"):
            return self._text("no_chart")
        return super()._status()

    def _heading(self):
        n = self.view_scale()
        scale = f"1 ∶ {n:,}".replace(","," ") if n else self._text("blank")
        parts = [scale,self._text("map_"+self._config["orientation"]),
                 self._text("chart_follow" if self.is_following() else "chart_center")]
        if self._own() is None:
            parts.append(self._text("map_no_position"))
        return "   ·   ".join(parts)

    def _footer(self):
        line = [self._status()]
        if self._inspected and self._registration:
            line.extend(coordinates(self,self._inspected,"dm"))
        else:
            line.extend((self._format("surface_id"),self._name("revision")+f" {self._revision}"))
        return "   ·   ".join(line)

    def _format(self,field):
        if field in ("center","own"):
            pt = self._value(field)
            return "  ".join(coordinates(self,pt,"dm")) if pt else self._text("blank")
        return super()._format(field)

    def _surface_changed(self):
        self._painted_map = None
        self._static.clear()
        super()._surface_changed()

    def _base_map(self, p, face):
        if (self._painted_map is None or self._origin is not None or self._surface is None
                or self._registration is None or not self.isEnabled()
                or len(sequence(self._value("route", trusted=True))) > self._route_cache_limit
                or any(getattr(layer, "_base_layer", False) for layer in self.layers())):
            self._static.clear()
            return super()._base_map(p, face)
        # 只留一张按设备像素绘制的底图。航向、选中点和交通目标都在此层之上。
        key = (self._surface.cacheKey(), self._registration, self._route())
        self._static.base(p, self, key, lambda painter: MapView._base_map(self, painter, face))

    def _draw_visible(self, p, area, region):
        # 仅船艏旋转、且更新矩形不碰标题、指北针与标尺时，省去这些区域的排版。
        if region is not None and self._painted_map is not None:
            face = self._face()
            box = QRectF(region.boundingRect())
            if face.adjusted(0, 56, 0, -46).contains(box):
                self._draw_map(p, face)
                return
        self._draw(p, area)

    def _route_marks(self, p):
        route = self._route()
        numbered = self.width() >= 520
        prev = None
        for index, point in enumerate(route, 1):
            pos = self._screen(point)
            if prev is not None and pos is not None:
                p.setPen(pen("instrument.selected", 2.4))
                p.drawLine(prev, pos)
            if pos is not None:
                p.setPen(pen("instrument.selected", 2))
                p.setBrush(ink("bg.elevated"))
                p.drawEllipse(disc(pos, 4))
                if numbered:
                    box = QRectF(pos.x()+6, pos.y()-22, 34, 22)
                    self._route_number(p, box, index)
            prev = pos

    @staticmethod
    def _route_number(p, box, index):
        label(p, box, f"{index:02d}", "text.primary", "sm", weight="medium", static=True)

    def _annotations(self, p):
        own = self._screen(self._own())
        if own is not None:
            p.setBrush(ink("bg.elevated",.88))
            p.setPen(pen("instrument.actual",1.8))
            p.drawEllipse(disc(own,17))
            heading = self._value("heading",trusted=True)
            if heading is not None and self._channels.readings["heading"].reference in ("","T"):
                vessel(p,own,13,heading-self._registration.bearing)
            else:
                p.drawEllipse(disc(own,4))
        point = self.project(self._inspected)
        if point is not None:
            p.setPen(pen("text.primary",1.6))
            p.drawLine(point-QPointF(9,0),point+QPointF(9,0))
            p.drawLine(point-QPointF(0,9),point+QPointF(0,9))

    def _draw(self,p,area):
        super()._draw(p,area)
        if not self._registration:
            return
        # 标尺使用图源同一中心尺度。避开覆盖边界与经纬反查。
        from math import log10
        nm = self._registration.meters_per_pixel/1852
        capacity = min(150,area.width()*.27)*nm
        unit = 10**floor(log10(capacity))
        value = max(k*unit for k in (1,2,5) if k*unit<=capacity*(1+1.e-12))
        length = value/nm
        x,y = area.right()-20,self._face().bottom()-16
        p.fillRect(QRectF(x-max(length,88)-10,y-26,max(length,88)+20,36),ink("bg.elevated",.94))
        p.setPen(pen("text.primary",2))
        p.drawLine(QPointF(x-length,y),QPointF(x,y))
        for xx in (x-length,x):
            p.drawLine(QPointF(xx,y),QPointF(xx,y-4))
        label(p,QRectF(x-max(length,88),y-24,max(length,88),20),
              f"{value:g} "+self._text("unit.range","NM"),"text.primary","sm")


class ChartCoverage(DataInstrument):
    """对比图幅版次和显示比例。可附上按实际视口分区的图幅号矩阵，空字符串代表缺图。"""

    cell_selected = Signal(str,arguments=["cell_id"])
    _title = "R15"
    _fields = {"cell_id":"str","edition":"str","updated":"datetime","compiled_scale":"int",
               "view_scale":"int","coverage":"str","cells":"str[][]?"}
    _defaults = {"show_revision":True,"warn_overscale":True}
    _preferred = (612,290)
    _minimum = (240,196)

    def __init__(self,parent=None,*,clock=None):
        self._cells = ()
        self._cursor = self._pending_cell = None
        super().__init__(parent,clock=clock)

    def is_overscale(self) -> bool:
        """在两档比例尺同为有效正数且显示比例大于编图比例时返回真。"""
        a = self._value("compiled_scale",trusted=True)
        b = self._value("view_scale",trusted=True)
        return a is not None and b is not None and 0<b<a

    def _status(self):
        raw = self._value("coverage",trusted=True)
        if not raw:
            return self._text(self.quality("coverage") if raw is None else "invalid")
        key = {"ok":"map_ok","full":"map_ok","partial":"map_partial","uncovered":"no_chart",
               "none":"no_chart","missing":"no_chart","removed":"chart_removed","stale":"stale",
               "no_license":"no_license","waiting":"waiting","overscale":"map_overscale"}.get(raw)
        return self._text(key) if key else raw

    def _warning(self):
        if self._pending_cell:
            return self._text("waiting")+" · "+self._pending_cell
        if any((self._value(k,trusted=True) or 0)<=0 for k in ("view_scale","compiled_scale")):
            return self._text("chart_scale_error")
        if self.is_overscale() and self._config["warn_overscale"]:
            return self._text("map_overscale")
        return ""

    def _format(self,field):
        if field in ("view_scale","compiled_scale"):
            value = self._value(field,trusted=True)
            return f"1 ∶ {value:,}".replace(","," ") if value and value>0 else self._text("blank")
        if field=="coverage":
            return self._status()
        return super()._format(field)

    def _changed(self,previous):
        cells = self._value("cells",trusted=True)
        if (not isinstance(cells,tuple) or not cells or not isinstance(cells[0],tuple)
                or not cells[0] or any(not isinstance(row,tuple) or len(row)!=len(cells[0])
                or not all(isinstance(name,str) for name in row) for row in cells)
                or self._value("coverage",trusted=True) not in ("ok","partial","full","overscale")):
            cells = ()
        self._cells = cells
        self._cursor = self._value("cell_id",trusted=True)
        self._pending_cell = None
        self._details = False
        self._accessible()

    def _options(self):
        return tuple(dict.fromkeys(v for v in
                      (self._value("cell_id",trusted=True),*(key for row in self._cells for key in row)) if v))

    def _select(self,key):
        if not key or key==self._pending_cell:
            return
        self._cursor = key
        self._details = key==self._value("cell_id",trusted=True)
        self._pending_cell = None if self._details else key
        self._accessible()
        self.update()
        self.cell_selected.emit(key)

    def keyPressEvent(self,event):
        key = event.key()
        if not self._details:
            options = self._options()
            if key in (Qt.Key_Left,Qt.Key_Up,Qt.Key_Right,Qt.Key_Down) and options:
                i = options.index(self._cursor) if self._cursor in options else 0
                self._cursor = options[(i+(1 if key in (Qt.Key_Right,Qt.Key_Down) else -1))%len(options)]
                self._accessible()
                self.update()
                return
            if key in (Qt.Key_Return,Qt.Key_Enter) and self._cursor and not event.isAutoRepeat():
                self._select(self._cursor)
                return
            if key==Qt.Key_Escape:
                self._pending_cell = None
                self._cursor = self._value("cell_id",trusted=True)
                self._accessible()
                self.update()
                return
        super().keyPressEvent(event)

    def _layout(self):
        area = QRectF(self.rect()).adjusted(12,10,-12,-10)
        width = 0 if self.width()<480 else area.width()*.53
        return (QRectF(area.x(),area.y(),width,area.height()),
                area.adjusted(width+(16 if width else 0),0,0,0))

    def _boxes(self,field):
        if field.isEmpty() or not self._cells:
            return
        w,h = field.width()/len(self._cells[0]),field.height()/len(self._cells)
        for r,row in enumerate(self._cells):
            for c,key in enumerate(row):
                yield QRectF(field.x()+c*w,field.y()+r*h,w,h),key

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton and not self._details:
            field,side = self._layout()
            if side.contains(event.position()) and self._value("cell_id",trusted=True):
                self._select(self._value("cell_id",trusted=True))
                return
            for rect,key in self._boxes(field):
                if key and rect.contains(event.position()):
                    self._select(key)
                    return
        super().mouseReleaseEvent(event)

    def _summary(self):
        return " · ".join(filter(None,(self._cursor,self._warning(),super()._summary())))

    def _draw(self,p,area):
        from PySide6.QtGui import QBrush
        field,side = self._layout()
        if not field.isEmpty():
            p.fillRect(field,ink("bg.muted"))
            pattern = QBrush(ink("instrument.uncovered",.72),Qt.BDiagPattern)
            if not self._cells:
                if self._value("coverage") in ("none","missing","uncovered","removed","partial"):
                    p.fillRect(field,pattern)
                box = QRectF(field.x(),field.center().y()-18,field.width(),36)
                p.fillRect(box,ink("bg.elevated"))
                label(p,box,self._status(),weight="medium")
            for rect,key in self._boxes(field):
                active = key and key==self._value("cell_id",trusted=True)
                selected = key and key==self._cursor
                role = "instrument.selected" if selected else "instrument.actual" if active else "text.secondary"
                box = rect.adjusted(2,2,-2,-2)
                if box.isEmpty():
                    continue
                p.fillRect(box,ink("instrument.scope" if active else "bg.elevated") if key else pattern)
                p.setBrush(Qt.NoBrush)
                p.setPen(pen(role,2 if selected else 1))
                p.drawRect(box)
                if box.height()>=26:
                    mid = QRectF(box.x()+3,box.center().y()-13,box.width()-6,26)
                    if not key:
                        p.fillRect(mid,ink("bg.elevated"))
                    label(p,mid,key or self._text("no_chart"),role,"md",weight="semibold")
        title = self._format("cell_id")
        if self._config["show_revision"]:
            title += "   ·   "+self._name("edition")+" "+self._format("edition")
        if field.isEmpty() and self._cursor and self._cursor!=self._value("cell_id"):
            title = self._cursor+"   ·   "+title
        rows = [("title",title),("status",self._status())]
        if self._warning():
            rows.append(("warning",self._warning()))
        for key in ("compiled_scale","view_scale"):
            rows.append((key,self._format(key)))
        if side.height()>210 and self._config["show_revision"]:
            rows.append(("updated",self._format("updated").split("T")[0]))
        h = side.height()/len(rows)
        for i,(key,value) in enumerate(rows):
            row = QRectF(side.x(),side.y()+i*h,side.width(),h)
            if key in self._fields:
                label(p,QRectF(row.x(),row.y(),row.width()*.39,h),self._name(key),"text.secondary","sm",
                      align=Qt.AlignLeft)
                label(p,row.adjusted(row.width()*.39,0,0,0),value,"text.primary","md",align=Qt.AlignRight,
                      weight="medium")
            else:
                role = "instrument.draft" if key=="warning" else "text.primary" if key=="title" else "instrument.actual"
                label(p,row,value,role,"title.sm" if key=="title" else "md",align=Qt.AlignLeft,weight="semibold")


class TargetTrailLayer(DataLayer):
    """分开呈现回波余迹和目标历史，始终只使用一份完整路径，不拼接相邻快照。"""

    history_selected = Signal(str,int,arguments=["track_id","age_s"])
    _title = "R17"
    _fields = {"track_id": "str", "mode": "str", "path_type": "str", "points": "point[]", "age": "s[]", "origin": "point"}
    _hosts = ("R02",)
    _defaults = {"window_s":360,"interval_s":60,"max_skew_ms":500,"jump_nm":1}
    _limits = {"window_s":(.001,1.e8),"interval_s":(.001,1.e8),"max_skew_ms":(0,86400000),
               "jump_nm":(0,100000)}

    def __init__(self):
        super().__init__()
        self._frozen = self._age = self._context = self._anchor = None

    def _deselect(self):
        self._frozen = self._age = None

    def _changed(self):
        meta = self.data().meta if self.data() is not None else None
        origin = self._value("origin")
        context = (self._value("track_id"),self._value("mode"),self._value("path_type"),
                   meta.source if meta else "",meta.session if meta else "")
        movement = east_north(self._anchor,origin) if origin and self._anchor else None
        if (self._context!=context or movement is None or
                hypot(*movement)>1852*self._config["jump_nm"] or not all(
                    state=="valid" for state in self._channels.states.values())):
            self._deselect()
        self._context,self._anchor = context,origin
        if self._age is not None and self._age not in self._samples():
            self._age = None

    def _channel(self):
        return self._frozen or self._channels

    def _read(self,field):
        return self._channel().value(field,trusted=True)

    def is_frozen(self) -> bool:
        """局部回看是否已冻结。宿主仍接收扫描和最新路径。"""
        return self._frozen is not None

    def set_frozen(self,frozen: bool) -> None:
        """冻结当前路径，恢复时直接使用最新完整样本。冻结不延长有效期。"""
        self._check_thread()
        if frozen and not self._frozen and self._samples():
            self._frozen = Channels(self._fields)
            self._frozen.publish(self.data(),self._now())
            self._frozen.refresh(self._now())
        if not frozen:
            self._deselect()
        self._update()

    def _deadline(self,now):
        if self._frozen and self._frozen.deadline is not None:
            return min(self._frozen.deadline,super()._deadline(now) or self._frozen.deadline)
        return super()._deadline(now)

    def _refresh(self,now):
        changed = super()._refresh(now)
        if self._frozen and (self._frozen.refresh(now) or self._frozen.member_expired):
            self._deselect()
            return True
        return changed

    def _problem(self):
        for state in self._channel().states.values():
            if state!="valid":
                return state
        if (not self._read("track_id") or self._read("mode") not in ("relative","true") or
                self._read("path_type") not in ("target","echo") or
                len(sequence(self._read("points")))!=len(sequence(self._read("age")))):
            return "invalid"
        if any(self._channel().readings[k].reference not in ("","WGS84") for k in ("points","origin")):
            return "ref_mismatch"
        host = self._host()
        if host is None or not host.geographic_available():
            return "no_position"
        if host._channels.readings["own"].reference not in ("","WGS84"):
            return "ref_mismatch"
        if not self._frozen:
            stamp = host.echo_frame().meta.sampled_at if host.echo_frame() else None
            received = self.data().meta.sampled_at
            if (stamp or received) and (not stamp or not received or
                    abs((stamp-received).total_seconds())*1000>self._config["max_skew_ms"]):
                return "time_skew"

    def _samples(self):
        if self._problem():
            return {}
        now,points = self._now(),{}
        for pos,seconds in zip(sequence(self._read("points")),sequence(self._read("age"))):
            xy = member(pos,"point",now,trusted=True)[0]
            age = member(seconds,"s",now,trusted=True)[0]
            if (xy and getattr(pos,"reference","") in ("","WGS84") and age is not None
                    and 0<=age<=self._config["window_s"]):
                points[age] = xy if age not in points else None
        result = {}
        for age in sorted(points):
            if points[age] is not None and (not result or age-next(reversed(result))>=self._config["interval_s"]):
                result[age] = points[age]
        return result

    def _locations(self):
        host = self._host()
        axis = host._axis() if host else None
        result = {}
        if axis is None:
            return result
        for age,pos in self._samples().items():
            if self._read("mode")=="true":
                point = host.project_position(pos)
            else:
                delta = east_north(self._read("origin"),pos)
                if delta is None:
                    continue
                point = host.project(degrees(atan2(*delta)),hypot(*delta)/1852)
            if point is not None and hypot(*(point-axis.center).toTuple())<=axis.radius:
                result[age] = point
        return result

    def selected_age(self) -> float | None:
        """返回选中的秒龄，不存在或超出窗口时返回空。"""
        return self._age if self._age in self._samples() else None

    def _select(self,age):
        if age!=self._age:
            self._age = age
            self._update()
            if age is not None:
                self.history_selected.emit(self._read("track_id"),round(age))

    def _input(self,event):
        if event.type()==QEvent.MouseButtonPress and event.button()==Qt.LeftButton:
            hits = [(hypot(*(event.position()-pt).toTuple()),age) for age,pt in self._locations().items()]
            if hits and min(hits)[0]<=self._host()._hit_size()/2:
                self._select(min(hits)[1])
                return True
        if event.type()!=QEvent.KeyPress:
            return False
        key = event.key()
        if key==Qt.Key_Space and not event.isAutoRepeat():
            self.set_frozen(not self.is_frozen())
            return True
        if key==Qt.Key_Escape and self._age is not None:
            self._select(None)
            return True
        if key in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down):
            keys = tuple(reversed(self._locations()))
            if keys:
                step = 1 if key in (Qt.Key_Right,Qt.Key_Down) else -1
                i = keys.index(self._age)+step if self._age in keys else (0 if step>0 else -1)
                self._select(keys[i%len(keys)])
                return True
        return False

    def _summary(self):
        problem = self._problem()
        if problem:
            return self._text("R17")+" · "+self._text(problem)
        kind = self._text("trail_echo" if self._read("path_type")=="echo" else "trail_track")
        mode = self._text("true_motion" if self._read("mode")=="true" else "relative")
        items = [self._read("track_id"),mode,kind]
        if self._frozen:
            items.insert(0,self._text("trail_freeze"))
        if self.selected_age() is not None:
            items.append(f"{self._age:g} "+self._text("unit.s"))
        if not self._samples():
            items.append(self._text("uncovered"))
        return " · ".join(items)

    def _paint(self,p):
        host = self._host()
        _,_,side,foot = host._areas()
        locations = self._locations()
        for age,pt in reversed(locations.items()):
            k = 1-age/self._config["window_s"]
            p.setBrush(ink("instrument.actual",.32+k*.68))
            p.setPen(pen("bg.base",1))
            if age==0:
                p.drawPolygon(QPolygonF([pt+QPointF(a,b) for a,b in ((0,-9),(8,6),(-8,6))]))
                label(p,QRectF(pt.x()+10,pt.y()-16,100,22),self._read("track_id"),
                      "text.primary","sm",align=Qt.AlignLeft,weight="medium")
            elif self._read("path_type")=="echo":
                p.drawRect(disc(pt,2+3*k))
            else:
                p.drawEllipse(disc(pt,3+3*k))
            if self._age==age:
                p.setPen(pen("instrument.selected",2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pt,11))
        # 同一宿主上存在目标表时保留目标表，仅借用底行。
        if not side.isEmpty() and not any(v is not self and v.is_visible() for v in host.layers()):
            p.fillRect(side,ink("bg.base"))
            unit = self._text("unit.s")
            host._panel(p,side,[(self._text("R17"),self._read("track_id") or self._text("blank")),
                               (self._text("trail_interval"),f'{self._config["interval_s"]:g} '+unit),
                               (self._text("trail_window"),f'{self._config["window_s"]:g} '+unit),
                               (self._text("trail_points"),str(len(self._samples())))])
        box = foot.adjusted(foot.width()*.26,0,0,0) if host.width()>500 else foot
        p.fillRect(box,ink("bg.base"))
        label(p,box,self._summary(),"instrument.draft" if self._frozen else "text.primary","sm",
              align=Qt.AlignRight,weight="semibold")


class RadarStatusBar(IntentEditor,DataInstrument):
    """集中显示设备回读。草稿提交只发出本地信号，量程与雷达视口缩放互不影响。"""

    setting_requested = Signal(str,object,int,arguments=["key","value","revision"])
    _title = "R20"
    _fields = {"device": "str", "mode": "str", "range": "nm", "gain": "str", "tilt": "deg?", "sea": "pct?", "rain": "pct?", "revision": "int"}
    _defaults = {"profile":"marine","editable":False,"ranges_nm":(),"gain_modes":("MAN","AUTO"),
                 "tilt_range":(-15,15),"tilt_step":.5,"clutter_step":1}
    _choices = {"profile":("marine","airborne")}
    _limits = {"tilt_step":(.001,360),"clutter_step":(.001,100)}
    _minimum = (252,224)
    _preferred = (612,270)

    def __init__(self,parent=None,*,clock=None):
        self._parameter = "range"
        self._sent = None
        self._sliding = False
        self._modified = ()
        super().__init__(parent,clock=clock)

    def _validate_config(self,opts):
        modes = opts["gain_modes"]
        if (not isinstance(modes,tuple) or len(modes)<1 or not all(isinstance(k,str) and k for k in modes)
                or len(set(modes))!=len(modes)):
            raise ValueError("增益模式必须为非空的不重复文字")
        ranges = opts["ranges_nm"]
        if (not isinstance(ranges,tuple) or not all(finite(n) and 0<n<=1.e6 for n in ranges)
                or any(x>=y for x,y in zip(ranges,ranges[1:]))):
            raise ValueError("量程必须是递增的正海里数")
        limits = opts["tilt_range"]
        if (not isinstance(limits,tuple) or len(limits)!=2 or not all(map(finite,limits))
                or not -360<=limits[0]<limits[1]<=360):
            raise ValueError("倾角范围必须递增")

    def _options(self,key):
        if key=="gain":
            return self._config["gain_modes"]
        if key=="range":
            return self._config["ranges_nm"] or ((1.5,3,6,12,24,48) if self._config["profile"]=="marine"
                                                 else (10,20,40,80,160,320))

    def _parameters(self):
        return (("range","gain","sea","rain") if self._config["profile"]=="marine" else
                ("range","gain","tilt"))

    def selected_parameter(self) -> str:
        """当前查看或编辑的设备字段名。"""
        return self._parameter

    def _context_fields(self):
        return "device","mode","revision",self._parameter

    def _bounds(self,key):
        return self._config["tilt_range"] if key=="tilt" else (0,100)

    def _usable(self,key):
        value = self._value(key,trusted=True)
        if value is None:
            return False
        if key=="range":
            return 0<value<=1.e6
        if key=="gain":
            return bool(value)
        a,b = self._bounds(key)
        return a<=value<=b

    def _available(self):
        rev = self._value("revision",trusted=True)
        return bool(self._config["editable"] and self._value("device",trusted=True)
                    and self._value("mode",trusted=True) and rev is not None and 0<=rev<2**31-1
                    and self._usable(self._parameter))

    def _configured(self,previous):
        if previous["profile"]!=self._config["profile"]:
            self._sliding = False
            self._parameter = "range"
            self._modified = ()
        super()._configured(previous)

    def _changed(self,previous):
        if previous:
            self._modified = tuple(k for k in self._parameters() if
                member(previous.get(k), self._fields[k].rstrip("?"),self._now())[0]!=self._value(k))
        else:
            self._modified = ()
        super()._changed(previous)
        if not self._can_edit():
            self._sliding = False
        self._accessible()

    def _send(self,value):
        revision = self._value("revision",trusted=True)
        self._sent = (self._value("device"),self._value("mode"),revision)
        self.setting_requested.emit(self._parameter,value,revision)

    def _matches_applied(self,get):
        device,mode,rev = self._sent
        return (get("device")==device and get("mode")==mode and type(get("revision")) is int
                and rev<get("revision")<2**31 and get(self._parameter)==self._draft)

    def _select(self,key):
        if key!=self._parameter and not self._pending:
            self.cancel_edit()
            self._parameter = key
            self._finish("idle")

    def _edit(self,value):
        if value==self._value(self._parameter):
            self.cancel_edit()
        else:
            self._stage(value)

    def _step(self,sign):
        if not self._can_edit():
            return
        key = self._parameter
        v = self._draft if self._draft is not None else self._value(key)
        options = self._options(key)
        if options:
            if key=="range":
                order = options if sign>0 else reversed(options)
                value = next((a for a in order if (a-v)*sign>0),v)
            else:
                i = options.index(v) if v in options else (-1 if sign>0 else 0)
                value = options[(i+sign)%len(options)]
        else:
            a,b = self._bounds(key)
            step = self._config["tilt_step" if key=="tilt" else "clutter_step"]
            value = max(a,min(b,round(v+step*sign,6)))
        self._edit(value)

    def focusNextPrevChild(self,next):
        """编辑时依次访问本栏参数，在首尾交还正常 Tab 顺序。"""
        keys = self._parameters()
        i = keys.index(self._parameter)+(1 if next else -1)
        if self.hasFocus() and (self._config["editable"] or self.width()<420) and not self._pending and 0<=i<len(keys):
            self._select(keys[i])
            return True
        return super().focusNextPrevChild(next)

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down):
            self._step(1 if event.key() in (Qt.Key_Right,Qt.Key_Up) else -1)
        elif event.key()==Qt.Key_Escape:
            self._sliding = False
            self.cancel_edit()
        else:
            super().keyPressEvent(event)

    def _summary(self):
        return self._name(self._parameter)+" · "+super()._summary()

    def _items(self):
        keys = self._parameters()
        if self.width()<420:
            keys = tuple(k for k in keys if k==self._parameter or k in self._modified)
        h = min(64,(self.height()-74)/len(keys))
        for i,key in enumerate(keys):
            row = QRectF(8,42+h*i,self.width()-16,h)
            yield key,row,row.adjusted(min(110,row.width()*.25),3,-min(114,row.width()*.30),-3)

    def _from_x(self,key,box,x):
        f = max(0,min(1,(x-box.left())/max(1,box.width())))
        choices = self._options(key)
        if choices:
            self._edit(choices[min(len(choices)-1,int(f*len(choices)))])
        else:
            a,b = self._bounds(key)
            f = max(0,min(1,(x-box.left()-6)/max(1,box.width()-12)))
            step = self._config["tilt_step" if key=="tilt" else "clutter_step"]
            self._edit(min(b,round(a+round(f*(b-a)/step)*step,6)))

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and not self._pending:
            for key,row,box in self._items():
                if row.contains(event.position()):
                    self._select(key)
                    if box.contains(event.position()) and self._can_edit():
                        self._sliding = not self._options(key)
                        self._from_x(key,box,event.position().x())
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self._sliding and event.buttons()&Qt.LeftButton and self._can_edit():
            for key,_,box in self._items():
                if key==self._parameter:
                    self._from_x(key,box,event.position().x())
                    return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        self._sliding = False
        super().mouseReleaseEvent(event)

    def _display(self,key,value):
        if key=="gain":
            return self._text("gain."+value,value)
        return f"{value:g} "+self._unit(key)

    def _draw(self,p,area):
        head = area.adjusted(12,4,-12,38-area.height())
        label(p,head.adjusted(0,0,-head.width()*.35,0),self._format("device")+"   /   "+self._format("mode"),
              "instrument.actual","title.sm",align=Qt.AlignLeft,weight="semibold")
        label(p,head.adjusted(head.width()*.65,0,0,0),self._name("revision")+" "+self._format("revision"),
              "text.secondary","sm",align=Qt.AlignRight)
        for key,row,box in self._items():
            focused = key==self._parameter
            active = self._value(key,trusted=True)
            staged = self._draft is not None and focused
            value = self._draft if staged else active
            p.setPen(pen("border"))
            p.drawLine(row.topLeft(),row.topRight())
            if focused and self._config["editable"]:
                p.fillRect(row.adjusted(0,1,0,0),ink("primary.subtle"))
            left = row.adjusted(6,0,box.left()-row.right()-4,0)
            label(p,left,self._name(key),"text.primary","sm",align=Qt.AlignLeft)
            valid = self._usable(key)
            shown = (self._display(key,active) if valid else
                     self._text(self.quality(key) if self.quality(key)!="valid" else "invalid"))
            label(p,QRectF(box.right()+4,row.y(),row.right()-box.right()-10,row.height()),shown,
                  "text.primary","md",weight="semibold",align=Qt.AlignRight)
            if not valid:
                continue
            choices = self._options(key)
            role = "instrument.draft" if staged else "instrument.actual"
            if choices:
                w = box.width()/len(choices)
                if w<38:
                    label(p,box,"‹  "+self._display(key,value)+"  ›",role,"sm")
                    continue
                for i,choice in enumerate(choices):
                    btn = QRectF(box.left()+w*i+2,box.top()+3,w-4,box.height()-6)
                    selected = value==choice
                    p.setBrush(ink(role,.12) if selected else ink("bg.muted"))
                    p.setPen(pen(role if selected else "border"))
                    p.drawRoundedRect(btn,T("radius.sm"),T("radius.sm"))
                    label(p,btn,self._display(key,choice) if key=="gain" else f"{choice:g}",
                          role if selected else "text.secondary","sm")
            else:
                a,b = self._bounds(key)
                rail = box.adjusted(6,0,-6,0)
                y = rail.center().y()
                x = rail.left()+rail.width()*(value-a)/(b-a)
                p.setPen(pen("border.strong",4))
                p.drawLine(QPointF(rail.left(),y),QPointF(rail.right(),y))
                p.setPen(pen(role,4))
                p.drawLine(QPointF(rail.left(),y),QPointF(x,y))
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(QPointF(x,y),6))
        footer = self._status()
        if self._draft is not None:
            footer += "  ·  "+self._name(self._parameter)+"  "+self._display(self._parameter,self._draft)
        label(p,QRectF(8,area.bottom()-32,area.width()-16,30),footer,
              "instrument.draft" if self._draft is not None else "text.secondary","sm",weight="medium")


class EchoSounder(sonar.SonarViewport, sonar.SonarHistory):
    """以实际时间向右、深度向下显示跨时次回波，也支持只有单值水深的趋势。"""

    column_selected = Signal(int,float,arguments=["index","depth_m"])
    _title = "R21"
    _fields = {"sensor": "str", "at": "datetime[]", "depth": "m[]", "strength": "int[][]", "valid": "bool[]", "datum": "str"}
    _identity_fields = ("sensor","datum")
    _defaults = {"window_s":60,"auto_range":True,"range_m":50,"cadence_s":0}
    _limits = {"window_s":(.01,8640000),"range_m":(.001,1.e8),"cadence_s":(0,864000)}
    _preferred = (692,346)

    def _parse(self,channels):
        return sonar.TimeDepth(self,channels)

    def _box(self):
        return QRectF(self.rect()).adjusted(10,38,-62,-42)

    def _window(self):
        return self._config["window_s"]*(.5 if self.width()<440 else 1.)

    def selected_sample(self) -> tuple | None:
        """返回原始时间列号和所查深度。缺测或未选择时为空。"""
        if self._selection is None:
            return None
        col,row = self._selection
        data = self._scan
        if data is not None and row is not None and data.valid[col]:
            if data.levels is not None and data.levels[row,col]<0:
                return None
            return col,float(data.depth[row])

    def _select(self,index,row):
        data = self._scan
        if data.levels is None:
            row = index if data.valid[index] else None
        if self._selection==(index,row):
            return
        self._selection = (index,row)
        self._accessible()
        self.update()
        result = self.selected_sample()
        if result is not None:
            self.column_selected.emit(*result)

    def keyPressEvent(self,event):
        key = event.key()
        data = self._scan
        if data and not self._details and key in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down):
            low = int(data.seconds.searchsorted(-self._window()))
            index,row = self._selection or (len(data.at)-1,None)
            if key in (Qt.Key_Left,Qt.Key_Right):
                index = min(len(data.at)-1,max(low,index+(1 if key==Qt.Key_Right else -1)))
            if data.levels is not None:
                last = int(data.depth.searchsorted(data.maximum,side="right"))-1
                row = min(last,max(0,(row or 0)+int(key==Qt.Key_Down)-int(key==Qt.Key_Up))) if last>=0 else None
            self._select(index,row)
            return
        super().keyPressEvent(event)

    def _inspect(self,position):
        data = self._scan
        box = self._box()
        if data and not self._details and box.contains(position):
            t = ((position.x()-box.x())/box.width()-1)*self._window()
            depth = (position.y()-box.top())/box.height()*data.maximum
            i,valid = data.columns(t)
            i = int(i)
            if data.seconds[i] < -self._window() or abs(t-data.seconds[i])>data.period*.75:
                self._selection = None
                self._accessible()
                self.update()
                return
            row = None
            if data.levels is not None and data.depth[0]<=depth<=data.depth[-1] and valid:
                row = int(sonar.nearest(data.depth,depth))
                if data.depth[row]>data.maximum:
                    row = None
            self._select(i,row)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self._inspect(event.position())
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if event.buttons()&Qt.LeftButton:
            self._inspect(event.position())
        super().mouseMoveEvent(event)

    def _header(self):
        parts = [self._format("sensor"),self._format("datum")]
        if self.is_frozen():
            parts.insert(0,self._text("trail_freeze"))
        if self._scan is not None:
            parts.append(self._text("depth_trend" if self._scan.levels is None else "depth_echo"))
        return "  ·  ".join(parts)

    def _info(self):
        if not self._scan:
            return self._text(self._reason)
        if self._selection is None:
            data = self._scan
            gaps = any(b-a>1.5*data.period for a,b in zip(data.seconds,data.seconds[1:]))
            return self._text("uncovered") if gaps or not self._scan.valid.all() else ""
        stamp = self._scan.at[self._selection[0]]
        sample = self.selected_sample()
        depth = f"{sample[1]:g} "+self._text("unit.m") if sample else self._text("uncovered")
        return f"{stamp:%H:%M:%S}   ·   "+depth

    def _summary(self):
        return " · ".join(filter(None,(self._header(),self._info(),super()._summary())))

    def _xy(self,index,row):
        box = self._box()
        data = self._scan
        x = box.right()+data.seconds[index]/self._window()*box.width()
        y = box.top()+data.depth[row]/data.maximum*box.height()
        return QPointF(float(x),float(y))

    def _sections(self, dpr):
        box = self._box()
        if not box.isEmpty() and self._scan.levels is not None:
            return (self._scan.section(box, dpr, self._window()),)

    def _marks_key(self):
        if self._scan is not None and self._scan.levels is not None and self._selection is None:
            return self._header(), self._info(), self._scan.maximum, self._window()

    def _raster(self,p):
        data = self._scan
        box = self._box()
        if self._viewport is None or data.levels is None:
            dpr = self.devicePixelRatioF()
            data.section(box, dpr, self._window()).paint(p, dpr)
        if data.levels is None:
            with clipped(p,box):
                prev = None
                for i in range(int(data.seconds.searchsorted(-self._window())),len(data.at)):
                    if not data.valid[i]:
                        prev = None
                        continue
                    point = self._xy(i,i)
                    p.setPen(pen("instrument.actual",2.2))
                    if prev is not None and data.seconds[i]-data.seconds[i-1]<=1.5*data.period:
                        p.drawLine(prev,point)
                    else:
                        p.drawEllipse(disc(point,2.5))
                    prev = point

    def _draw(self,p,area):
        data,box = self._scan,self._box()
        head = QRectF(10,4,area.width()-20,28)
        label(p,head.adjusted(0,0,-42,0),self._header(),"text.primary","md",weight="semibold",align=Qt.AlignLeft)
        label(p,head,self._text("unit.m"),"text.secondary","md",align=Qt.AlignRight)
        if not data or box.isEmpty():
            label(p,area,self._info(),"text.secondary","title.md")
            return
        self._raster(p)
        for i in range(5):
            y = box.top()+box.height()*i/4
            p.setPen(pen("instrument.grid",1,True,.64))
            p.drawLine(QPointF(box.left(),y),QPointF(box.right(),y))
            label(p,QRectF(box.right()+6,y-10,54,20),f"{data.maximum*i/4:.4g}","text.secondary","sm",
                  align=Qt.AlignLeft)
        if self._selection:
            col,row = self._selection
            x = box.right()+data.seconds[col]/self._window()*box.width()
            p.setPen(pen("text.primary",1.5))
            p.drawLine(QPointF(x,box.top()),QPointF(x,box.bottom()))
            if self.selected_sample():
                p.setBrush(ink("bg.base"))
                p.drawEllipse(disc(self._xy(col,row),5))
        foot = QRectF(box.x(),box.bottom()+6,area.width()-24,28)
        unit = self._text("unit.s")
        label(p,foot,f"−{self._window():g} "+unit,"text.secondary","sm",align=Qt.AlignLeft)
        label(p,foot.adjusted(60,0,-38,0),self._info(),"text.primary","sm",weight="medium")
        label(p,foot,"0 "+unit,"text.secondary","sm",align=Qt.AlignRight)


class LightningLayer(DataLayer):
    """真方位闪电叠层。时龄由外部快照给出，筛选不删除较早记录。"""

    window_changed = Signal(int, arguments=["seconds"])
    _title = "R11"
    _hosts = ("R24",)
    _fields = {"events": "record[]"}
    _defaults = {"window_s": 600, "recent_s": 120, "step_s": 60}
    _limits = {"window_s": (1, 86400), "recent_s": (0, 86400), "step_s": (1, 86400)}

    def __init__(self):
        self._selected = None
        super().__init__()

    def _validate_config(self, options):
        if any(type(v) is not int for v in options.values()):
            raise ValueError("时间窗必须为整秒")

    def set_config(self, **options):
        """设置显示窗口和近期分界。更新后移除已不在窗口内的焦点。"""
        super().set_config(**options)
        self._changed()
        self._update()

    def _deselect(self):
        self._selected = None

    def _changed(self):
        if self._selected not in self._records():
            self._deselect()

    def _records(self):
        records = {}
        now = self._now()
        for row in sequence(self._value("events")):
            if not isinstance(row, Mapping):
                continue
            def get(key, kind):
                return member(row.get(key), kind, now, trusted=True)[0]
            key, age = get("id", "str"), get("age", "s")
            angle, distance = get("bearing", "deg"), get("range", "nm")
            if (not key or age is None or not 0 <= age <= self._config["window_s"] or angle is None
                    or getattr(row.get("bearing"), "reference", "") not in ("", "T")
                    or (distance is not None and distance < 0)):
                continue
            records[key] = angle%360, distance, age, get("source", "str")
        return records

    def _circle(self):
        host = self._host()
        if not host or not host.map_transform() or host._own() is None:
            return None, 0
        pos = host.project(host._own())
        if pos is None:
            return None, 0
        face = host._face()
        return pos, min(pos.x()-face.x(), face.right()-pos.x(), pos.y()-face.y(), face.bottom()-pos.y())-14

    def _points(self):
        host = self._host()
        center, radius = self._circle()
        if center is None:
            return {}
        points = {}
        for k, (angle, distance, age, source) in self._records().items():
            if distance is None:
                if radius < 32:
                    continue
                pos = polar(center, radius, angle-host.map_transform().bearing)
            else:
                pos = host.project(destination(host._own(), angle, distance))
            if pos is not None and host._coverage.contains(pos):
                points[k] = pos
        return points

    def _window(self):
        return f"{self._config['window_s']} "+self._text("unit.s")

    def _info(self):
        rows = self._records()
        if self._selected not in rows:
            n = sum(v[2] <= self._config["recent_s"] for v in rows.values())
            return f"{self._text('flash_recent')} {n}   {self._text('flash_older')} {len(rows)-n}"
        a, d, age, source = rows[self._selected]
        dist = self._text("flash_bearing") if d is None else f"{d:g} "+self._text("unit.NM")
        return " · ".join((self._selected, source or self._text("unknown"),
                           f"{age:g} "+self._text("unit.s"), f"{a:g}"+self._text("unit.deg", "°"), dist))

    def _summary(self):
        return " · ".join((self._text("R11"), self._text("flash_window"), self._window(), self._info()))

    def _buttons(self):
        face = self._host()._face()
        h = self._host()._hit_size()
        return QRectF(face.right()-92-2*h, face.top()+4, h, h), QRectF(face.right()-4-h, face.top()+4, h, h)

    def _step(self, delta):
        prev = self._config["window_s"]
        value = min(86400, max(1, prev+delta*self._config["step_s"]))
        if value != prev:
            self.set_config(window_s=value)
            self.window_changed.emit(value)

    def _input(self, event):
        if event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus) and not event.modifiers() & Qt.ControlModifier:
                self._step(-1 if key == Qt.Key_Minus else 1)
                return True
            if key == Qt.Key_Escape and self._selected:
                self._deselect()
            elif key == Qt.Key_L or self._selected and key in (Qt.Key_Left, Qt.Key_Right):
                keys = tuple(self._points())
                if not keys:
                    return False
                i = keys.index(self._selected) if self._selected in keys else -1
                self._selected = keys[(i+(-1 if key == Qt.Key_Left else 1)) % len(keys)]
            else:
                return False
        elif event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            for i, box in enumerate(self._buttons()):
                if box.contains(event.position()):
                    self._step(-1 if i == 0 else 1)
                    return True
            distances = {key: hypot(*(event.position()-pt).toTuple()) for key, pt in self._points().items()}
            if not distances or min(distances.values()) > self._host()._hit_size()/2:
                self._deselect()
                self._update()
                return False
            self._selected = min(distances, key=distances.get)
        else:
            return False
        self._update()
        return True

    def _paint(self, p):
        host = self._host()
        rows = self._records()
        center, radius = self._circle()
        for key, pos in self._points().items():
            angle, distance, age, source = rows[key]
            recent = age <= self._config["recent_s"]
            role = "instrument.draft" if recent else "text.secondary"
            if distance is None:
                arc(p, center, radius, angle-host.map_transform().bearing-7, 14, role, 5 if recent else 2)
            elif recent:
                p.setPen(pen("bg.base", 1.5))
                p.setBrush(ink(role))
                p.drawPolygon(QPolygonF([pos+QPointF(x,y) for x,y in
                                         ((7,-13), (-10,2), (-2,2), (-6,13), (10,-3), (2,-3))]))
            else:
                p.setPen(pen(role, 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pos, 5))
            if key == self._selected:
                p.setPen(pen("focus", 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pos, 15))

    def _paint_status(self, p):
        if not self._visible:
            return
        left, right = self._buttons()
        bar = left.united(right)
        p.fillRect(bar, ink("bg.elevated", .96))
        label(p, left, "−", "instrument.actual", "title.sm", weight="medium")
        label(p, right, "+", "instrument.actual", "title.sm", weight="medium")
        label(p, bar.adjusted(left.width(), 0, -right.width(), 0), self._window(), weight="semibold")
        face = self._host()._face()
        w = min(320, face.width()-8)
        desc = QRectF(face.right()-4-w, face.bottom()-(32 if face.width() >= w+222 else 64), w, 28)
        p.fillRect(desc, ink("bg.elevated", .95))
        label(p, desc, self._info(), "text.secondary", "sm")


class AirportSurfaceView(MapView):
    """外部机场场面视口。用同一份配准元数据进行对象拾取、姿态标注和精度圈绘制。"""

    feature_selected = Signal(str, arguments=["feature_id"])
    _title = "R13"
    _fields = {"airport": "str", "surface_id": "str", "cycle": "str", "own": "point?",
               "accuracy": "m?", "heading": "deg?", "center": "point?"}
    _defaults = {"follow": True, "orientation": "north", "range_nm": 1., "max_accuracy_m": 40,
                 "max_skew_ms": 500, "request_timeout_ms": 5000}
    _limits = {"range_nm": (.02, 80), "max_accuracy_m": (.1, 10000),
               "max_skew_ms": (0, 86400000), "request_timeout_ms": (1, 300000)}
    _choices = {"orientation": ("north", "heading")}

    def __init__(self, parent=None, *, clock=None):
        self._selected = None
        super().__init__(parent, clock=clock)

    def _identity(self):
        return self._value("airport", trusted=True), *super()._identity()

    def _prepare_request(self):
        airport = self._value("airport", trusted=True)
        if not airport or not self._cycle():
            return None, "missing"
        request, error = super()._prepare_request()
        if request is None:
            return None, error
        return ViewState(dict(request) | {"airport": airport}, meta=request.meta), None

    def _own(self):
        accuracy = self._value("accuracy", trusted=True)
        if accuracy is not None and 0 <= accuracy <= self._config["max_accuracy_m"]:
            return super()._own()
        return None

    def _home(self):
        if self._config["follow"] and self._own() is not None:
            return self._own()
        if self._channels.readings["center"].reference in ("", "WGS84"):
            center = self._value("center", trusted=True)
            if center is not None:
                return center
        return self._own()

    def _changed(self, previous):
        if self._context == self._identity() and not self._config["follow"] and self._center is None:
            t = self.map_transform()
            if t is not None:
                self._center = t.center
        super()._changed(previous)

    def _configured(self, previous):
        if previous["follow"] != self._config["follow"]:
            self._center = None
        super()._configured(previous)

    def follow_position(self) -> None:
        """重新启用本机跟随，精度不足时使用宿主给出的参考点。"""
        if self._config["follow"]:
            super().follow_position()
        else:
            self.set_config(follow=True)

    def _clear_selection(self):
        self._selected = None

    def _surface_changed(self):
        super()._surface_changed()
        if self.map_transform() and self._selected not in self._features():
            self._clear_selection()

    def _features(self):
        t = self.map_transform()
        if not t:
            return {}
        features = {}
        duplicate = set()
        for row in t.features:
            if not isinstance(row, Mapping):
                continue
            key = row.get("id")
            if not isinstance(key, str) or not key or key in duplicate:
                continue
            if key in features:
                duplicate.add(key)
                del features[key]
                continue
            path = sequence(row.get("path"))
            if not len(path):
                continue
            points = tuple(self._screen(v) for v in path)
            if any(point is None for point in points):
                continue
            info = row.get("description")
            features[key] = (points, info if isinstance(info, str) else "")
        return features

    def selected_feature(self) -> str | None:
        """当前已配准图面中的选中对象编号。"""
        return self._selected if self._selected in self._features() else None

    def _select(self, key):
        if self._selected == key:
            return
        self._selected = key
        self._accessible()
        self.update()
        if key is not None:
            self.feature_selected.emit(key)

    def _pick(self, point):
        hits = []
        for key, (points, _) in self._features().items():
            if len(points) > 2 and points[0] == points[-1] and QPolygonF(points).containsPoint(point, Qt.OddEvenFill):
                d = 0.
            else:
                d = min((distance_to_segment(point, a, b) for a, b in zip(points, points[1:])),
                        default=distance_to_segment(point, points[0], points[0]))
            if d <= self._hit_size()/2:
                hits.append((d, key))
        self._select(min(hits)[1] if hits else None)

    def keyPressEvent(self, event):
        if not self._details:
            if event.key() == Qt.Key_F:
                keys = tuple(self._features())
                if keys:
                    i = keys.index(self._selected) if self._selected in keys else -1
                    self._select(keys[(i+1) % len(keys)])
                return
            if event.key() == Qt.Key_Escape and self._selected and self._origin is None:
                self._select(None)
                return
        super().keyPressEvent(event)

    def _heading(self):
        flight = self._format("airport")+"   ·   "+self._format("cycle")
        if self.width() < 440:
            return flight
        return flight+"    "+self._text("map_"+self._config["orientation"])+"   "+self._status()

    def _footer(self):
        rows = self._features()
        if self._selected in rows:
            return " · ".join(filter(None, (self._selected, rows[self._selected][1])))
        if self._own() is None:
            return self._text("airport_precision" if super()._own() is not None else "map_no_position")
        return self._name("accuracy")+"  "+self._format("accuracy")+"   ·   "+self._text("airport_no_feature")

    def _annotations(self, p):
        features = self._features()
        if self._selected in features:
            points = features[self._selected][0]
            p.setPen(pen("instrument.selected", 3))
            p.setBrush(Qt.NoBrush)
            if len(points) == 1:
                p.drawEllipse(disc(points[0], 10))
            else:
                p.drawPolyline(QPolygonF(points))
        own = self._own()
        if own is None:
            return
        point = self.project(own)
        if point is None:
            return
        t = self.map_transform()
        accuracy = self._value("accuracy", trusted=True)
        radius = accuracy/t.meters_per_pixel
        heading = self._value("heading", trusted=True)
        if heading is not None and self._channels.readings["heading"].reference in ("", "T"):
            aircraft(p, point, 14, heading-t.bearing)
            aircraft(p, point, 11, heading-t.bearing, role="instrument.actual")
        else:
            p.setPen(pen("instrument.actual", 3))
            p.setBrush(ink("bg.base"))
            p.drawEllipse(disc(point, 5))
        if 0 < radius <= hypot(self.width(), self.height()):
            p.setPen(pen("bg.base", 3))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(disc(point, radius))
            p.setPen(pen("instrument.selected", 1.5))
            p.drawEllipse(disc(point, radius))


class DepthContourLayer(DataLayer):
    """外部等深线和图载水深标注。只接受同图源、同视口版本，独立于换能器读数。"""

    contour_selected = Signal(float, arguments=["depth_m"])
    _title = "R16"
    _hosts = ("R14",)
    _fields = {"requested": "m", "effective": "m", "datum": "str", "contours": "record[]",
               "soundings": "record[]", "revision": "int?", "surface_id": "str?", "source": "str?"}
    _defaults = {"show_soundings": True, "label_step_px": 96}
    _limits = {"label_step_px": (24, 4096)}
    _base_layer = True

    def __init__(self):
        self._bound = self._bound_frame = None
        self._selected = None
        self._requested = None
        self._pending_update = False
        super().__init__()

    def _deselect(self):
        self._selected = None

    def set_requested(self, depth_m: float) -> None:
        """标记宿主正在等待的新设定，同步返回同值、同图源和同版本数据后恢复显示。"""
        self._check_thread()
        if not finite(depth_m) or depth_m < 0:
            raise ValueError("请求的深度必须是非负有限米值")
        self._requested = depth_m
        self._pending_update = True
        self._deselect()
        self._update()

    def _context(self):
        host = self._host()
        if host is None or host.view_state() is None:
            return None
        return host._value("surface_id", trusted=True), host.viewport_revision()

    def set_data(self, payload) -> None:
        """提交完整图层。已有同版结果时，迟到的其他版本不能将其替换。"""
        self._check_thread()
        context = self._context()
        if context and payload and isinstance(payload, Mapping) and self._bound == context and self.data() is not None:
            sid, rev = context
            now = self._now()
            incoming = (member(payload.get("surface_id", sid), "str", now, trusted=True)[0],
                        member(payload.get("revision", rev), "int", now, trusted=True)[0])
            if incoming != context:
                return
            if self._requested is not None and member(payload.get("requested"), "m", now, trusted=True)[0] != self._requested:
                return
        if payload is self._bound_frame and payload is not None:
            payload = type(payload)(dict(payload), meta=payload.meta)
        super().set_data(payload)

    def _changed(self):
        context = self._context()
        data = self.data()
        if not data:
            self._bound = self._bound_frame = self._requested = None
            self._pending_update = False
        elif self._bound_frame is not data:
            self._bound_frame = data
            sid = self._value("surface_id") if "surface_id" in data else (context[0] if context else None)
            rev = self._value("revision") if "revision" in data else (context[1] if context else None)
            self._bound = sid, rev
            if self._bound == context and self._requested == self._value("requested"):
                self._pending_update = False
        self._deselect()

    def _ready(self):
        host = self._host()
        if not host or not host.map_transform() or not self._value("datum") or self._bound != self._context():
            return False
        if self._pending_update or self._requested is not None and self._value("requested") != self._requested:
            return False
        if any(k in self.data() and self.quality(k) != "valid" for k in ("surface_id", "revision")):
            return False
        requested, effective = self._value("requested"), self._value("effective")
        return (requested is not None and requested >= 0 and effective is not None and effective >= 0
                and self._value("contours") is not None)

    def _segments(self):
        if not self._ready():
            return
        host, now = self._host(), self._now()
        for row in sequence(self._value("contours")):
            if not isinstance(row, Mapping):
                continue
            depth = member(row.get("depth"), "m", now, trusted=True)[0]
            if depth is None or getattr(row.get("path"), "reference", "") not in ("", "WGS84"):
                continue
            previous = None
            for raw in sequence(member(row.get("path"), "point[]", now, trusted=True)[0]):
                pt = member(raw, "point", now, trusted=True)[0]
                position = host._screen(pt) if pt and getattr(raw, "reference", "") in ("", "WGS84") else None
                if previous is not None and position is not None:
                    yield float(depth), previous, position
                previous = position

    def _source(self):
        if self.data() is None:
            return self._text("unknown")
        return self._value("source") or self.data().meta.source or self._text("unknown")

    def _info(self):
        value = self._value("requested") if self._requested is None else self._requested
        meter = self._text("unit.m")
        wanted = f"{value:g} "+meter if value is not None else self._text("blank")
        datum = self._value("datum") or self._text("unknown")
        if self._ready():
            adopted = self._text("contour_active")+f" {self._value('effective'):g} "+meter
        else:
            adopted = self._text("contour_pending")
        return datum+"    "+self._text("contour_wanted")+" "+wanted+"    "+adopted

    def _summary(self):
        text = self._info()
        if self._selected is not None and self._ready():
            text += f"   ·   {self._selected:g} "+self._text("unit.m")+"   "+self._source()
        return text

    def _select(self, value):
        self._selected = value
        self._update()
        if value is not None:
            self.contour_selected.emit(value)

    def _input(self, event):
        if event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape and self._selected is not None:
                self._select(None)
                return True
            if event.key() not in (Qt.Key_Tab, Qt.Key_Backtab) or event.modifiers() & Qt.ControlModifier:
                return False
            depths = tuple(dict.fromkeys(d for d, a, b in self._segments()))
            if not depths:
                return False
            step = -1 if event.key() == Qt.Key_Backtab or event.modifiers() & Qt.ShiftModifier else 1
            idx = depths.index(self._selected)+step if self._selected in depths else (0 if step > 0 else len(depths)-1)
            if not 0 <= idx < len(depths):
                self._select(None)
                return False
            self._select(depths[idx])
            return True
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            host = self._host()
            if not host._coverage.contains(event.position()):
                return False
            hits = ((distance_to_segment(event.position(), a, b), d) for d, a, b in self._segments())
            best = min(hits, default=None)
            if best and best[0] <= host._hit_size()/2:
                self._select(best[1])
                return True
            self._select(None)
        return False

    def _paint(self, p):
        if not self._ready():
            return
        host = self._host()
        labels, last = [], {}
        def place(point, text, role):
            box = QRectF(point.x()-21, point.y()-10, 42, 20)
            if host._coverage.contains(box) and not any(r.intersects(box) for r, _, _ in labels):
                labels.append((box, text, role))
        for depth, a, b in self._segments():
            effective = depth == self._value("effective")
            role = "instrument.draft" if effective else "instrument.actual"
            if depth == self._selected:
                p.setPen(pen("instrument.selected", 8, opacity=.4))
                p.drawLine(a, b)
            p.setPen(pen(role, 3.6 if effective else 1.5))
            p.drawLine(a, b)
            point = (a+b)*.5
            if (host._coverage.contains(point) and (depth not in last
                    or hypot(*(point-last[depth]).toTuple()) > self._config["label_step_px"])):
                last[depth] = point
                place(point, f"{depth:g} "+self._text("unit.m"), role)
        if self._config["show_soundings"]:
            now = self._now()
            for row in sequence(self._value("soundings")):
                if not isinstance(row, Mapping):
                    continue
                depth = member(row.get("depth"), "m", now, trusted=True)[0]
                point = member(row.get("pos"), "point", now, trusted=True)[0]
                if getattr(row.get("pos"), "reference", "") not in ("", "WGS84"):
                    continue
                pos = host.project(point)
                if pos is not None and depth is not None:
                    place(pos, f"{depth:g}", "text.primary")
        for box, text, role in labels:
            p.fillRect(box, ink("bg.elevated", .92))
            label(p, box, text, role, "sm", weight="medium")

    def _paint_status(self, p):
        if not self._visible:
            return
        face = self._host()._face()
        bar = QRectF(face.left()+54, face.top()+4, face.width()-58, 26)
        p.fillRect(bar, ink("bg.elevated", .96))
        label(p, bar, self._info(), "text.primary", "sm", weight="medium")
        if self._selected is not None and self._ready():
            row = bar.translated(0, 26)
            p.fillRect(row, ink("bg.elevated", .96))
            label(p, row, f"{self._selected:g} "+self._text("unit.m")+"   ·   "+self._source(),
                  "instrument.selected", "sm")


class ParallelIndexLayer(DataLayer):
    """本地平行标绘。相对基线的垂距以海里保存，视口旋转不改变真方位。"""

    line_edited = Signal(str, float, float, arguments=["key", "angle", "offset_nm"])
    _title = "R18"
    _hosts = ("R02",)
    _fields = {"lines": "record[]", "reference": "str"}
    _defaults = {"offset_step_nm": .1, "angle_step": 1}
    _limits = {"offset_step_nm": (.0001, 100000), "angle_step": (.001, 180)}

    def __init__(self):
        self._lines = {}
        self._current = self._before = None
        super().__init__()

    def _changed(self):
        keys, duplicate = {}, set()
        now = self._now()
        for row in sequence(self._value("lines")):
            if not isinstance(row, Mapping):
                continue
            def get(k, kind):
                return member(row.get(k), kind, now, trusted=True)[0]
            key, side = get("id", "str"), get("side", "str")
            angle, offset = get("angle", "deg"), get("offset", "nm")
            if (not key or angle is None or offset is None or not 0 <= offset <= 1e6
                    or side not in ("port", "starboard")
                    or getattr(row.get("angle"), "reference", "") not in ("", "T")):
                continue
            if key in keys:
                duplicate.add(key)
            keys[key] = angle%360, offset, side
        self._lines = {k: v for k, v in keys.items() if k not in duplicate}
        self._before = None
        if self._current not in self._lines:
            self._current = next(iter(self._lines), None)

    def _deselect(self):
        if self._before is not None and self._current in self._lines:
            self._lines[self._current] = self._before
        self._before = self._current = None

    def line_values(self, key: str) -> tuple:
        """返回一条本地标绘线的真方位、垂距和侧别，不修改原始快照。"""
        return self._lines[key]

    def _axis(self):
        host = self._host()
        if host and host._heading() is not None and self._value("reference") == "T":
            return host._axis()
        return None

    def _geometry(self, key):
        axis = self._axis()
        if axis is None:
            return None
        angle, offset, side = self._lines[key]
        if offset > axis.extent:
            return None
        origin = axis.project(angle+(-90 if side == "port" else 90), offset)
        span = axis.radius*sqrt(max(0., 1-(offset/axis.extent)**2))
        return origin, polar(origin, -span, angle+axis.angle), polar(origin, span, angle+axis.angle)

    def _change(self, angle, offset):
        k = self._current
        value = round(angle%360, 8)%360, min(1e6, max(0., round(offset, 8))), self._lines[k][2]
        if value != self._lines[k]:
            self._lines[k] = value
            self._update()
            self.line_edited.emit(k, value[0], value[1])

    def _choose(self, key):
        if key != self._current:
            self._current = key
            self._before = None
            self._update()

    def _input(self, event):
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape and self._current is not None:
            if self._before:
                angle, offset, _ = self._before
                self._before = None
                self._change(angle, offset)
            else:
                self._choose(None)
            return True
        axis = self._axis()
        if not axis or not self._lines:
            return False
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if self._host().unproject(event.position()) is None:
                return False
            hits = [(distance_to_segment(event.position(), pts[1], pts[2]), k)
                    for k in self._lines if (pts := self._geometry(k))]
            if hits and min(hits)[0] <= self._host()._hit_size()/2:
                self._choose(min(hits)[1])
                return True
        elif event.type() == QEvent.KeyPress:
            key = event.key()
            if key == Qt.Key_P:
                keys = tuple(self._lines)
                i = keys.index(self._current) if self._current in keys else -1
                self._choose(keys[(i+1)%len(keys)])
                return True
            if self._current is None:
                return False
            if key in (Qt.Key_Return, Qt.Key_Enter) and self._before is not None:
                self._before = None
                self._update()
                return True
            if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
                angle, offset, _ = self._lines[self._current]
                if not self._before:
                    self._before = self._lines[self._current]
                self._change(angle+self._config["angle_step"]*(int(key==Qt.Key_Up)-int(key==Qt.Key_Down)),
                             offset+self._config["offset_step_nm"]*(int(key==Qt.Key_Right)-int(key==Qt.Key_Left)))
                return True
        return False

    def _readings(self):
        key = self._current
        if key is None or self._axis() is None:
            return ()
        angle, offset, side = self._lines[key]
        return ((self._text("R18"), key), (self._text("pi_angle"), f"{angle:05.1f}"+self._text("unit.deg", "°")),
                (self._text("pi_offset"), f"{offset:.2f} "+self._text("unit.NM")),
                (self._text("pi_side"), self._text("berth_"+side)))

    def _summary(self):
        if not self._axis():
            return self._text("ref_mismatch")
        rows = self._readings()
        if not rows:
            return self._text("R18")
        values = [v for _, v in rows]
        if not self._geometry(self._current):
            values.append(self._text("out_of_range"))
        if self._before:
            values.append(self._text("target_editing"))
        return "   ·   ".join(values)

    def _paint(self, p):
        axis = self._axis()
        host = self._host()
        _, _, side, foot = host._areas()
        if axis:
            for k in self._lines:
                geometry = self._geometry(k)
                if geometry is None:
                    continue
                origin, a, b = geometry
                selected = self._current == k
                role = "instrument.draft" if selected else "instrument.actual"
                if selected:
                    bearing = self._lines[k][0]+axis.angle
                    p.setPen(pen("text.secondary", 1.5, dashed=True))
                    p.drawLine(polar(axis.center, -axis.radius, bearing), polar(axis.center, axis.radius, bearing))
                    p.setPen(pen(role, 1.5))
                    p.drawLine(axis.center, origin)
                    p.setBrush(ink("bg.base"))
                    p.drawEllipse(disc(origin, 5))
                p.setPen(pen(role, 2.6 if selected else 1.8))
                p.drawLine(a, b)
        if not side.isEmpty() and self._readings() and not any(v != self and v.is_visible() for v in host.layers()):
            p.fillRect(side, ink("bg.base"))
            host._panel(p, side, self._readings())
        if self._current is not None:
            p.fillRect(foot, ink("bg.base"))
            label(p, foot, self._summary(), "text.primary", "sm")


class RadarZoneLayer(DataLayer):
    """船用雷达地理警戒区。只读已采用区与可撤销草稿独立，回车仅发出带版本的请求。"""

    zone_requested = Signal(str, list, int, arguments=["key", "vertices", "version"])
    _hosts = ("R02",)
    _title = "R19"
    _fields = {"zones": "record[]", "version": "int", "editable": "bool"}
    _defaults = {"handle_step_nm": .1, "show_draft": True}
    _limits = {"handle_step_nm": (.0001, 1e4)}

    def __init__(self):
        self._zones = {}
        self._key = self._draft = self._drag = self._context = None
        self._index = 0
        self._pending = False
        super().__init__()

    def set_data(self, payload) -> None:
        """发布设备快照。同来源同会话忽略低于已显示版本的迟到包。"""
        self._check_thread()
        if self.data() and isinstance(payload, Mapping):
            meta = getattr(payload, "meta", None)
            prev = self.data().meta
            ver = member(payload.get("version"), "int", self._now(), trusted=True)[0]
            applied = self._value("version")
            if (prev.source == getattr(meta, "source", "") and prev.session == getattr(meta, "session", "")
                    and ver is not None and applied is not None and ver < applied):
                return
        super().set_data(payload)

    def _records(self):
        zones, duplicates = {}, set()
        now = self._now()
        for row in sequence(self._value("zones")):
            if not isinstance(row, Mapping):
                continue
            key = member(row.get("id"), "str", now, trusted=True)[0]
            raw = row.get("vertices")
            if not key or getattr(raw, "reference", "") not in ("", "WGS84"):
                continue
            values = sequence(member(raw, "point[]", now, trusted=True)[0])
            pts = tuple(member(v, "point", now, trusted=True)[0]
                        if getattr(v, "reference", "") in ("", "WGS84") else None for v in values)
            if None in pts or len(set(pts)) < 3:
                continue
            if key in zones:
                duplicates.add(key)
            enabled = member(row.get("enabled"), "bool", now, trusted=True)[0]
            zones[key] = pts, enabled
        return {k: v for k, v in zones.items() if k not in duplicates}

    def _deselect(self):
        self._drag = None
        if not self._pending:
            self._draft = None
            self._index = 0

    def _changed(self):
        zones = self._records()
        data = self.data()
        ctx = (data.meta.source, data.meta.session, self._value("version")) if data else None
        if ctx != self._context or zones != self._zones or self._value("editable") is not True:
            self._pending = False
            self._deselect()
        self._zones, self._context = zones, ctx
        if self._key not in zones:
            self._key = next(iter(zones), None)

    def _axis(self):
        host = self._host()
        if (host and host.geographic_available() and host._channels.readings["own"].reference in ("", "WGS84")
                and self._channels.readings["zones"].reference in ("", "WGS84")):
            return host._axis()
        return None

    def _editable(self):
        version = self._value("version")
        return (self._key in self._zones and self._config["show_draft"]
                and self._value("editable") is True and self._axis() is not None
                and version is not None and 0 <= version < 2**31 and self._zones[self._key][1] is not None)

    def draft_vertices(self) -> tuple | None:
        """只读的本地顶点副本。草稿未产生或已撤回时为 None。"""
        return self._draft

    def selected_zone(self) -> str | None:
        """当前查看的外部区域编号。"""
        return self._key

    def is_pending(self) -> bool:
        """已发出编辑意图，仍待外部回报或明确拒绝。"""
        return self._pending

    def reject_request(self, key: str, version: int) -> None:
        """宿主拒绝匹配的请求后，解除等待并保留草稿供核对。"""
        self._check_thread()
        if self._pending and (key, version) == (self._key, self._value("version")):
            self._pending = False
            self._update()

    def _points(self, key, draft=False):
        if not self._axis() or key not in self._zones:
            return ()
        vertices = self._draft if draft and self._draft and key == self._key else self._zones[key][0]
        return tuple(self._host().project_position(v) for v in vertices)

    def _move(self, pos):
        value = self._host().position_at(pos)
        if value is None:
            return
        base = self._zones[self._key][0]
        vertices = list(self._draft or base)
        vertices[self._index] = value
        if base[-1] == base[0] and self._index in (0, len(base)-1):
            vertices[0] = vertices[-1] = value
        if len(set(vertices)) < 3:
            return
        self._draft = tuple(vertices) if tuple(vertices) != base else None
        self._update()

    def _choose(self, key, index=0):
        if self._pending or self._draft is not None and self._key != key:
            return
        self._key, self._index = key, index
        self._update()

    def _keys(self, event):
        key = event.key()
        if key == Qt.Key_Escape and self._draft and not self._pending:
            self._deselect()
            self._update()
            return True
        if key == Qt.Key_Z and self._zones:
            keys = tuple(self._zones)
            self._choose(keys[(keys.index(self._key)+1)%len(keys)])
            return True
        if not self._editable() or self._pending:
            return False
        points = self._points(self._key, True)
        if key in (Qt.Key_BracketLeft, Qt.Key_BracketRight):
            count = len(points)-int(points[0] == points[-1])
            self._choose(self._key, (self._index+(1 if key == Qt.Key_BracketRight else -1))%count)
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            axis = self._axis()
            step = self._config["handle_step_nm"]*axis.radius/axis.extent
            offset = QPointF(int(key==Qt.Key_Right)-int(key==Qt.Key_Left),
                             int(key==Qt.Key_Down)-int(key==Qt.Key_Up))
            self._move(points[self._index]+offset*step)
        elif key in (Qt.Key_Enter, Qt.Key_Return) and self._draft and not event.isAutoRepeat():
            self._pending = True
            self._drag = None
            self._update()
            self.zone_requested.emit(self._key, list(self._draft), self._value("version"))
        else:
            return False
        return True

    def _input(self, event):
        if event.type() == QEvent.KeyPress:
            if self._pending and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
                return True
            return self._keys(event)
        axis = self._axis()
        if not axis or not self._editable():
            self._drag = None
        if self._drag is not None and event.type() in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            if event.type() == QEvent.MouseMove and not event.buttons() & Qt.LeftButton:
                self._drag = None
                return False
            if (event.position()-self._drag).manhattanLength() >= 3:
                self._move(event.position())
            if event.type() == QEvent.MouseButtonRelease:
                self._drag = None
            return True
        if (not axis or event.type() != QEvent.MouseButtonPress or event.button() != Qt.LeftButton
                or self._host().unproject(event.position()) is None):
            return False
        hits = []
        for key in self._zones:
            points = self._points(key, True)
            for i, point in enumerate(points):
                distance = hypot(*(point-event.position()).toTuple())
                if distance <= self._host()._hit_size()/2:
                    hits.append((distance, key, i))
            if QPolygonF(points).containsPoint(event.position(), Qt.OddEvenFill):
                hits.append((float("inf"), key, 0))
        if hits:
            distance, key, i = min(hits)
            self._choose(key, i)
            if key == self._key and self._editable() and not self._pending and finite(distance):
                self._drag = event.position()
            return True
        return False

    def _state(self):
        if not self._axis():
            return self._text("no_position")
        if self._pending:
            return self._text("target_pending")
        if not self._editable():
            return self._text("target_locked")
        return self._text("target_editing" if self._draft else "target_idle")

    def _enabled(self):
        enabled = self._zones[self._key][1] if self._key else None
        return self._text("unknown" if enabled is None else "on" if enabled else "off")

    def _summary(self):
        if not self._key:
            return self._text("empty")
        return " · ".join((self._key, self._enabled(), self._state(), self._text("zone_handle")+f" {self._index+1}"))

    def _paint(self, p):
        host, axis = self._host(), self._axis()
        _, _, side, foot = host._areas()
        if axis:
            boundary = QPainterPath()
            boundary.addEllipse(disc(axis.center, axis.radius))
            with clipped(p, boundary):
                for k, (_, enabled) in self._zones.items():
                    role = "instrument.actual" if enabled else "text.secondary"
                    p.setBrush(ink(role, .18) if enabled else Qt.NoBrush)
                    p.setPen(pen(role, 2.5 if k == self._key else 1.5))
                    p.drawPolygon(QPolygonF(self._points(k)))
                if self._editable():
                    pts = self._points(self._key, True)
                    p.setPen(pen("instrument.draft", 2, dashed=True))
                    p.setBrush(Qt.NoBrush)
                    if self._draft:
                        p.drawPolygon(QPolygonF(pts))
                    for i, point in enumerate(pts):
                        p.setPen(pen("instrument.draft", 1.5))
                        p.setBrush(ink("instrument.draft" if i==self._index else "bg.base"))
                        p.drawRect(disc(point, 5 if i == self._index else 3))
        if not side.isEmpty() and not any(v is not self and v.is_visible() for v in host.layers()):
            p.fillRect(side, ink("bg.base"))
            version = self._value("version")
            host._panel(p, side, [(self._text("R19.zones"), self._key or self._text("empty")),
                                  (self._text("zone_enabled"), self._enabled()),
                                  (self._text("zone_edit"), self._state()),
                                  (self._text("R19.version"), str(version) if version is not None else self._text("blank"))])
        p.fillRect(foot, ink("bg.base"))
        label(p, foot, self._summary(), "instrument.draft" if self._draft else "text.primary", "sm")


class SyntheticVisionView(LayeredViewport, ExternalView):
    """外部合成视景与独立姿态。按同一份视场、位姿和设备像素比验证画面。"""

    registration_changed = Signal(bool, arguments=["registered"])
    _title = "R12"
    _fields = {"surface_id": "str", "pose_at": "datetime", "fov": "deg", "pitch": "deg", "roll": "deg", "registered": "bool"}
    _defaults = {"fallback": "attitude", "max_skew_ms": 100, "request_timeout_ms": 2500}
    _choices = {"fallback": ("attitude", "blank")}
    _limits = {"max_skew_ms": (0, 86400000), "request_timeout_ms": (1, 300000)}
    _preferred = (680, 364)
    _minimum = (286, 226)

    def __init__(self, parent=None, *, clock=None):
        self._visible_scene = True
        self._aligned = self._refreshing_scene = False
        self._announced = False
        self._read_registration = False
        super().__init__(parent, clock=clock)

    def _create_viewport(self):
        from .._instruments.vision_canvas import SceneSurface
        return SceneSurface(self)

    def _invalidate(self, *args):
        if getattr(self, "_viewport", None) is not None:
            self._viewport.setFillColor(ink("bg.base"))
        super()._invalidate(*args)

    def _projected_scene(self):
        if self._aligned and not self._details and self.isEnabled() and isinstance(self._surface, ProjectedScene):
            return self._surface

    def _direct_marks(self):
        # 全高清以上反复上传透明标注层的开销超过重画。小窗口保留逐像素的局部更新。
        return (self._large_surface()
                and not self._layers and self._projected_scene() is not None)

    def _marks_key(self):
        if self._projected_scene() is None:
            return None
        plate = (self._format("surface_id"), self._format("pose_at")) if self._read_registration else None
        return plate, self._format("fov"), self._format("pitch"), self._format("roll")

    def _marks_damage(self, before, after):
        # 两帧均为已配准图面。中央基准线固定，只需更新读数格与可选的配准信息。
        face, cells, wide = self._layout_scene()
        dirty = QRegion()
        if before[0] != after[0]:
            plate = QRectF(face.x(), face.bottom()-54, face.width(), 54)
            dirty |= QRegion(plate.adjusted(-2, -2, 2, 2).toAlignedRect())
        for i, rect in enumerate(cells[int(wide):int(wide)+3], start=1):
            if before[i] != after[i]:
                dirty |= QRegion(rect.adjusted(-2, -2, 2, 2).toAlignedRect())
        return dirty

    def _scene_tint(self):
        return None

    def _use_software(self):
        if isinstance(self._surface, ProjectedScene):
            self._surface = raster_scene(self._surface)

    def _frame_in_foreground(self, face):
        # 全幅视景已受视口边界限制。叠加标注时只让前景决定留白，避免两层各自取整。
        return face == QRectF(self.rect()) and not self._foreground.isHidden()

    def _paint_foreground(self, p, region):
        if (self._viewport is not None and self._projected_scene() is not None
                and self._frame_in_foreground(self._layout_scene()[0])):
            area = QRectF(self.rect())
            frame = QPainterPath()
            frame.addRect(area)
            frame.addRect(area.adjusted(2, 2, -2, -2))
            p.fillPath(frame, ink("bg.base"))
        super()._paint_foreground(p, region)

    def _paint_scene(self, p, face):
        if self._viewport is not None and self._projected_scene() is not None:
            return False
        image = self._surface
        if isinstance(image, ProjectedScene):
            image = raster_scene(image)
        p.drawImage(face, image)
        return True

    def is_registered(self) -> bool:
        """当前画面已通过配准，且视景层可见。"""
        return self._aligned

    def scene_visible(self) -> bool:
        """读取本地视景开关。与宿主配准标志独立。"""
        return self._visible_scene

    def set_scene_visible(self, visible: bool) -> None:
        """本地隐藏视景时立即撤图并取消未完成请求，显示时重新核验。"""
        self._check_thread()
        if self._visible_scene != bool(visible):
            self._visible_scene = bool(visible)
            self._request()

    def _layout_scene(self):
        area = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        wide = area.width() >= 494
        if wide:
            return split(area, 4, side=172, breakpoint=494)
        area.adjust(0, 30, 0, 0)
        return split(area, 3, breakpoint=494)

    def _synchronized(self, *stamps):
        times = [s.astimezone(timezone.utc) for s in stamps if s is not None]
        return not times or (max(times)-min(times)).total_seconds()*1000 <= self._config["max_skew_ms"]

    def _pose(self):
        pitch = self._value("pitch", trusted=True)
        roll = self._value("roll", trusted=True)
        if (pitch is not None and abs(pitch) <= 90 and roll is not None
                and self._synchronized(*(self._channels.readings[k].sampled_at for k in ("pitch", "roll")))):
            return pitch, roll

    def _prepare_request(self):
        if not self._visible_scene:
            return None, "svs_hidden"
        for key in self._fields:
            if self.quality(key) != "valid":
                return None, self.quality(key)
        if not self._value("registered"):
            return None, "svs_unaligned"
        if (not self._value("surface_id") or not .01 <= self._value("fov") < 180
                or abs(self._value("pitch")) > 90):
            return None, "invalid"
        state = self._request_fields(self._layout_scene()[0].size().toSize().toTuple())
        state.update({key: self._value(key, trusted=True) for key in self._fields})
        if not self._synchronized(state["pose_at"], state["sampled_at"],
                                  *(r.sampled_at for r in self._channels.readings.values())):
            return None, "time_skew"
        return ViewState(state), None

    def _prepare_surface(self, state, surface):
        if isinstance(surface, ProjectedScene):
            if surface.size != state["size"] or abs(surface.dpr - state["dpr"]) > .001:
                raise ValueError("投影视景与请求尺寸不匹配")
            return raster_scene(surface) if self._viewport is None else surface
        return super()._prepare_surface(state, surface)

    def _validate_surface(self, state, registration):
        if not isinstance(registration, Mapping):
            return "view_mismatch"
        status = registration.get("status", "ok")
        if status != "ok":
            return status if status in ("no_license", "stale", "uncovered", "no_surface") else "view_mismatch"
        if registration.get("registered") is not True:
            return "svs_unaligned"
        for key in ("surface_id", "size", "fov", "pitch", "roll"):
            value = registration.get(key)
            if key in ("fov", "pitch", "roll") and not finite(value):
                return "view_mismatch"
            if value != state[key]:
                return "view_mismatch"
        pose = registration.get("pose_at")
        if not isinstance(pose, datetime) or pose.utcoffset() is None:
            return "view_mismatch"
        if not self._synchronized(pose, state["pose_at"], state["sampled_at"], registration.get("sampled_at"),
                                  *(r.sampled_at for r in self._channels.readings.values())):
            return "time_skew"
        return "ok"

    def _request(self):
        # 同步返回的新视景不会在中间等待态多发一对配准丢失、恢复事件。
        previous = self._refreshing_scene
        self._refreshing_scene = True
        try:
            super()._request()
        finally:
            self._refreshing_scene = previous
            if not previous:
                self._surface_changed()
                self._notify_surface()

    def _notify_surface(self):
        if not self._refreshing_scene:
            super()._notify_surface()

    def _update_data(self):
        # 同步图面、异步等待与异常撤图均已在 _notify_surface 安排绘制。
        pass

    def _surface_changed(self):
        self._aligned = self._surface is not None and self._surface_status == "ok"
        if self._viewport is not None:
            self._viewport.painted_scene = None
        if not self._refreshing_scene and self._announced != self._aligned:
            self._announced = self._aligned
            self.registration_changed.emit(self._aligned)

    def _status(self):
        if not self._visible_scene:
            return self._text("svs_hidden")
        return self._text("svs_aligned" if self._aligned else self._surface_status)

    def _summary(self):
        return " · ".join([self._text("svs_sim"), self._status(),
                           *(self._describe(k) for k in ("surface_id", "pose_at", "fov", "pitch", "roll"))])

    def focusNextPrevChild(self, next):
        """首次向前跳转检查配准信息，再次跳转继续窗口内的键盘导航。"""
        if next and self.hasFocus() and not self._read_registration:
            self._read_registration = True
            self.update()
            return True
        return super().focusNextPrevChild(next)

    def focusOutEvent(self, event):
        self._read_registration = False
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self.set_scene_visible(not self._visible_scene)
        elif event.key() == Qt.Key_Escape and self._read_registration:
            self._read_registration = False
            self.update()
        else:
            super().keyPressEvent(event)

    def _attitude(self, p, face, pitch, roll):
        extent = hypot(face.width(), face.height())
        fov = self._value("fov", trusted=True)
        fov = fov if fov is not None and 1 <= fov < 180 else 60
        y = face.width()*.5*tan(radians(pitch))/tan(radians(fov*.5))
        y = max(-extent, min(extent, y))
        p.save()
        p.translate(face.center())
        p.rotate(-float(roll % 360))
        p.fillRect(QRectF(-extent, -extent, extent*2, extent+y), ink("instrument.sky"))
        p.fillRect(QRectF(-extent, y, extent*2, extent-y), ink("instrument.ground"))
        p.setPen(pen("instrument.horizon", 2))
        p.drawLine(QPointF(-extent, y), QPointF(extent, y))
        p.restore()

    def _draw(self, p, area):
        face, cells, wide = self._layout_scene()
        pose = self._pose()
        with clipped(p, face):
            if self._aligned:
                self._paint_scene(p, face)
            elif pose and self._config["fallback"] == "attitude":
                self._attitude(p, face, *pose)
            else:
                p.fillRect(face, ink("bg.muted"))
                label(p, face, self._status(), "text.secondary", weight="medium")
            if pose and (self._aligned or self._config["fallback"] == "attitude"):
                c = face.center()
                size = min(face.width(), face.height())
                for role, width in (("instrument.outline", 6), ("instrument.airframe", 3)):
                    p.setPen(pen(role, width))
                    for side in (-1, 1):
                        x = size*side
                        p.drawPolyline(QPolygonF([c+QPointF(x*.28, 0), c+QPointF(x*.10, 0),
                                                  c+QPointF(x*.10, size*.048)]))
                    p.drawPoint(c)
            if self._read_registration:
                plate = QRectF(face.x(), face.bottom()-54, face.width(), 54)
                p.fillRect(plate, ink("bg.elevated", .96))
                label(p, plate.adjusted(2, 0, -2, -27), self._format("surface_id")+"  ·  "+self._status(),
                      "text.primary", "sm", weight="medium")
                label(p, plate.adjusted(2, 27, -2, 0), self._format("pose_at"), "text.secondary", "sm")
        head = cells.pop(0) if wide else QRectF(8, 4, area.width()-16, 30)
        role = "instrument.actual" if self._aligned else "instrument.draft"
        if wide:
            label(p, head.adjusted(0, 0, 0, -head.height()*.5), self._text("svs_sim"), "text.secondary", "sm")
            label(p, head.adjusted(0, head.height()*.5, 0, 0), self._status(), role, "title.md", weight="semibold")
        else:
            label(p, head, self._text("svs_sim")+"  ·  "+self._status(), role, weight="semibold")
        for key, box in zip(("fov", "pitch", "roll"), cells):
            readout(self, p, box, key, wide=False)


class ForwardSonar(sonar.SonarViewport, sonar.SonarHistory):
    """换能器原点的前视剖面。拾取始终返回同一物理网格的前距和深度。"""

    point_selected = Signal(float, float, arguments=["ahead_m", "depth_m"])
    _title = "R22"
    _fields = {"sensor": "str", "ahead": "m[]", "depth": "m[]", "bins": "int[][]", "covered": "bool[][]", "pitch": "deg"}
    _identity_fields = ("sensor",)
    _defaults = {"aspect": "equal", "show_cursor": True}
    _choices = {"aspect": ("equal", "stretch")}
    _preferred = (692, 342)
    _minimum = (298, 228)

    def __init__(self, parent=None, *, clock=None):
        self._inspect_point = False
        super().__init__(parent, clock=clock)

    def _parse(self, channels):
        self._inspect_point = False
        if any(channels.states[k] != "valid" for k in ("sensor", "ahead", "depth", "bins", "covered")):
            return None
        return sonar.ForwardScan(self, channels)

    def _box(self):
        box = QRectF(self.rect()).adjusted(48, 60, -26, -72)
        if self._scan and self._config["aspect"] == "equal":
            x, z = self._scan.x[-1], self._scan.z[-1]
            scale = min(box.width()/x, box.height()/z)
            center = box.center()
            box.setWidth(float(scale*x))
            box.setHeight(float(scale*z))
            box.moveCenter(center)
        return box

    def _xy(self, col, row):
        box = self._box()
        x, z = self._scan.x, self._scan.z
        return QPointF(box.x()+box.width()*float(x[col]/x[-1]), box.y()+box.height()*float(z[row]/z[-1]))

    def selected_point(self) -> tuple[float, float] | None:
        """有效测点的前距和深度，单位为米。未扫描区不产生坐标。"""
        if self._selection is not None and min(self._selection) >= 0 and self._scan:
            col, row = self._selection
            if self._scan.levels[row, col] >= 0:
                return float(self._scan.x[col]), float(self._scan.z[row])

    def _select(self, point):
        if point != self._selection:
            self._selection = point
            self._accessible()
            self.update()
            if (coords := self.selected_point()) is not None:
                self.point_selected.emit(*coords)

    def _pick(self, pos):
        data, box = self._scan, self._box()
        if data and not self._details and not box.isEmpty() and box.contains(pos):
            x = (pos.x()-box.x())/box.width()*data.x[-1]
            z = (pos.y()-box.y())/box.height()*data.z[-1]
            if x < data.x[0] or z < data.z[0]:
                self._select((-1, -1))
            else:
                self._select((int(sonar.nearest(data.x, x)), int(sonar.nearest(data.z, z))))
        elif self._selection is not None:
            self._select(None)

    def mouseMoveEvent(self, event):
        self._pick(event.position())
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pick(event.position())
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if self._scan and not self._details:
            if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
                x, y = self._selection or (0, 0)
                x = max(0, min(len(self._scan.x)-1, x+int(key == Qt.Key_Right)-int(key == Qt.Key_Left)))
                y = max(0, min(len(self._scan.z)-1, y+int(key == Qt.Key_Down)-int(key == Qt.Key_Up)))
                self._select((x, y))
                return
            if key in (Qt.Key_Return, Qt.Key_Enter):
                if self._selection is None:
                    self._select((0, 0))
                self._inspect_point = not self._inspect_point
                self._accessible()
                self.update()
                return
            if key == Qt.Key_Escape:
                self._inspect_point = False
        super().keyPressEvent(event)

    def _info(self):
        if not self._scan:
            return self._text(self._reason)
        if self._selection is None:
            return self._text("sonar_unswept") if self._scan.uncovered else ""
        coords = self.selected_point()
        if coords is None:
            return self._text("sonar_unswept")
        x, z = coords
        unit = self._text("unit.m")
        level = self._scan.levels[self._selection[1], self._selection[0]]
        if self._inspect_point:
            return f"{self._text('sonar_slant')} {hypot(x, z):.3g} {unit}   ·   {self._text('sonar_strength')} {level}"
        return f"{self._name('ahead')} {x:g} {unit}   ·   {self._name('depth')} {z:g} {unit}"

    def _header(self):
        pitch = self._read("pitch")
        return "  ·  ".join(filter(None, (self._read("sensor"), self._text("trail_freeze") if self.is_frozen() else "",
                        self._name("pitch")+"  "+(f"{pitch:g}"+self._unit("pitch") if pitch is not None
                                                  else self._text("blank")))))

    def _summary(self):
        return self._header()+"   "+self._info()

    def _sections(self, dpr):
        box = self._box()
        if not box.isEmpty():
            return (self._scan.section(box, dpr),)

    def _marks_key(self):
        data = self._scan
        if data is not None and self._selection is None:
            return self._header(), data.uncovered, data.x[-1], data.z[-1]

    def _raster(self, p):
        dpr = self.devicePixelRatioF()
        self._scan.section(self._box(), dpr).paint(p, dpr)

    def _draw(self, p, area):
        box, data = self._box(), self._scan
        head = QRectF(8, 4, area.width()-16, 28)
        label(p, head.adjusted(0, 0, -90, 0), self._header(), weight="semibold", align=Qt.AlignLeft)
        label(p, head, self._name("ahead")+" / "+self._text("unit.m"), "instrument.actual",
              "sm", weight="medium", align=Qt.AlignRight)
        if not data or box.isEmpty():
            label(p, area, self._info(), "text.secondary")
            return
        if self._viewport is None:
            self._raster(p)
        p.setPen(pen("instrument.actual", 1.5))
        p.drawLine(box.topLeft(), box.topRight())
        p.drawLine(box.topLeft(), box.bottomLeft())
        cols, rows = (4 if box.width() >= 240 else 2), (4 if box.height() >= 122 else 2)
        for i in range(cols+1):
            x = box.x()+box.width()*i/cols
            label(p, QRectF(x-25, box.y()-24, 50, 22), f"{data.x[-1]*i/cols:.3g}", "text.secondary", "sm")
        for i in range(1, rows+1):
            y = box.y()+box.height()*i/rows
            label(p, QRectF(box.left()-46, y-11, 40, 22), f"{data.z[-1]*i/rows:.3g}",
                  "text.secondary", "sm", align=Qt.AlignRight)
        if self._config["show_cursor"] and self._selection and min(self._selection) >= 0:
            pt = self._xy(*self._selection)
            valid = self.selected_point() is not None
            p.setBrush(Qt.NoBrush)
            p.setPen(pen("text.primary", 1.5, not valid))
            p.drawLine(QPointF(box.x(), pt.y()), QPointF(box.right(), pt.y()))
            p.drawLine(QPointF(pt.x(), box.y()), QPointF(pt.x(), box.bottom()))
            if valid:
                p.setPen(pen("instrument.selected", 2))
                p.drawEllipse(disc(pt, 6))
        line = QRectF(10, area.bottom()-66, area.width()-20, 28)
        label(p, line, self._name("depth")+" / "+self._text("unit.m"), "text.secondary", "sm", align=Qt.AlignLeft)
        if self._selection is None and self._scan.uncovered:
            p.setPen(pen("text.secondary"))
            p.setBrush(Qt.NoBrush)
            for i in range(4):
                x = line.right()-72+i*4
                p.drawLine(QPointF(x, line.bottom()-8), QPointF(x+6, line.y()+8))
            label(p, line, self._text("sonar_unswept"), "text.secondary", "sm", align=Qt.AlignRight)
        if self._selection is not None:
            label(p, line.translated(0, 30), self._info(), weight="medium")


class SideScanSonar(sonar.SonarViewport, sonar.SonarHistory):
    """时间行对齐的侧扫回波。原始列从换能器向外增加，左舷显示在左侧。"""

    sample_selected = Signal(str, int, float, arguments=["side", "column", "slant_m"])
    _title = "R23"
    _fields = {"port": "int[][]", "starboard": "int[][]", "times": "datetime[]", "slant_range": "m", "valid": "bool[][]"}
    _defaults = {"palette": "amber", "time_axis": "down"}
    _choices = {"palette": ("amber", "echo"), "time_axis": ("up", "down")}
    _preferred = (718, 346)
    _minimum = (290, 226)

    def __init__(self, parent=None, *, clock=None):
        self._side = "port"
        super().__init__(parent, clock=clock)

    def _parse(self, channels):
        if any(channels.states[k] != "valid" for k in ("times", "valid", "slant_range")):
            return None
        return sonar.SideScan(self)

    def _boxes(self):
        area = QRectF(self.rect()).adjusted(8, 42, -8, -56)
        if self.width() < 440:
            return {self._side: area}
        return {"port": area.adjusted(0, 0, -area.width()/2-19, 0),
                "starboard": area.adjusted(area.width()/2+19, 0, 0, 0)}

    def _time_y(self, box, row):
        data = self._scan
        offset = (data.period*.5-data.seconds[row])/data.duration
        return box.y()+float(1-offset if self._config["time_axis"] == "down" else offset)*box.height()

    def _xy(self, side, row, col):
        box = self._boxes()[side]
        fraction = (col+.5)/self._scan.sides[side].shape[1]
        x = box.x()+box.width()*(1-fraction if side == "port" else fraction)
        return QPointF(x, self._time_y(box, row))

    def selected_sample(self) -> tuple[str, int, int, float] | None:
        """返回舷侧、原始时间行、从换能器起算的原始斜距列与列中心距离。"""
        if self._selection is None or self._scan is None:
            return None
        side, row, col = self._selection
        values = self._scan.sides.get(side)
        if row is not None and values is not None and values[row, col] >= 0:
            return side, row, col, self._scan.distance*(col+.5)/values.shape[1]

    def _choose(self, side, row, col):
        self._side = side
        values = self._scan.sides.get(side)
        col = min(max(0, col), values.shape[1]-1) if values is not None else 0
        if self._selection == (side, row, col):
            return
        self._selection = side, row, col
        self._accessible()
        self.update()
        if (sample := self.selected_sample()) is not None:
            self.sample_selected.emit(sample[0], sample[2], sample[3])

    def _switch(self, side):
        _, row, col = self._selection or (self._side, len(self._scan.times)-1, 0)
        old = self._scan.sides.get(self._side)
        new = self._scan.sides.get(side)
        if old is not None and new is not None:
            col = int((col+.5)/old.shape[1]*new.shape[1])
        self._choose(side, row, col)

    def _pick(self, pos):
        data = self._scan
        if data is None or self._details:
            return
        if pos.y() < 40:
            self._switch("port" if pos.x() < self.width()/2 else "starboard")
            return
        for key, box in self._boxes().items():
            if not box.isEmpty() and box.contains(pos):
                y = (pos.y()-box.y())/box.height()
                t = data.period*.5-data.duration*(1-y if self._config["time_axis"] == "down" else y)
                i, valid = data.rows(t)
                x = (pos.x()-box.x())/box.width()
                count = data.sides[key].shape[1] if key in data.sides else 1
                self._choose(key, int(i) if valid else None, int(count*(1-x if key == "port" else x)))
                return

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pick(event.position())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self._pick(event.position())
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event):
        data = self._scan
        key = event.key()
        if data is not None and not self._details:
            if key in (Qt.Key_Left, Qt.Key_Right):
                self._switch("port" if key == Qt.Key_Left else "starboard")
                return
            if key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End, Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
                last = len(data.times)-1
                side, row, col = self._selection or (self._side, last, 0)
                row = last if row is None else row
                if key in (Qt.Key_Up, Qt.Key_Down):
                    down = self._config["time_axis"] == "down"
                    row = min(last, max(0, row+(1 if (key == Qt.Key_Down) == down else -1)))
                elif key in (Qt.Key_Home, Qt.Key_End):
                    row = 0 if key == Qt.Key_Home else last
                else:
                    col += -1 if key == Qt.Key_Minus else 1
                self._choose(side, row, col)
                return
        super().keyPressEvent(event)

    def _stamp(self, index):
        return self._scan.times[index].astimezone(timezone.utc).strftime("%H:%M:%S")+" "+self._text("unit.UTC", "UTC")

    def _info(self):
        if self._scan is None:
            return self._text(self._reason)
        if not self._selection:
            text = [self._text("scan_"+side+"_gap") for side in ("port", "starboard")
                    if side not in self._scan.sides]
            if not text and not self._scan.valid.any():
                return self._text("uncovered")
            if text:
                return "   ·   ".join(text)
            if not self._scan.valid.all():
                return self._text("uncovered")+"   ·   "+self._stamp(-1)
            return self._stamp(-1)
        side, row, col = self._selection
        if row is None:
            return self._text("uncovered")
        sample = self.selected_sample()
        distance = (f"{sample[3]:.3g} "+self._unit("slant_range") if sample
                    else self._text("uncovered"))
        return "  ·  ".join((self._name(side), self._stamp(row), self._name("slant_range")+" "+distance))

    def _summary(self):
        return "   ·   ".join(filter(None, (self._text("trail_freeze") if self.is_frozen() else "",
                                          self._info())))

    def _sections(self, dpr):
        palette = sonar.AMBER if self._config["palette"] == "amber" else None
        boxes = self._boxes()
        if not any(box.isEmpty() for box in boxes.values()):
            down = self._config["time_axis"] == "down"
            return tuple(self._scan.section(box, dpr, side, down, palette)
                         for side, box in boxes.items() if side in self._scan.sides)

    def _marks_key(self):
        data = self._scan
        if data is not None and self._selection is None:
            return self._side, self._info(), self.is_frozen(), data.distance, tuple(data.sides)

    def _raster(self, p):
        if self._viewport is None:
            dpr = self.devicePixelRatioF()
            for section in self._sections(dpr):
                section.paint(p, dpr)
        for side, box in self._boxes().items():
            if side not in self._scan.sides:
                p.fillRect(box, ink("bg.muted"))
                label(p, box, self._text("scan_"+side+"_gap"), "text.secondary", weight="medium")

    def _draw(self, p, area):
        boxes = self._boxes()
        wide = len(boxes) > 1
        data = self._scan
        if data is not None and not any(box.isEmpty() for box in boxes.values()):
            self._raster(p)
        else:
            label(p, area, self._info(), "text.secondary")
        for i, side in enumerate(("port", "starboard")):
            title = self._name(side)
            if data is not None:
                title += f"   {data.distance:g} "+self._unit("slant_range")
            w = (area.width()-(76 if wide else 8))/2
            cell = QRectF(4 if not i else area.right()-w-4, 5, w, 32)
            chosen = side == self._side and (not wide or self._selection)
            if chosen:
                p.fillRect(cell, ink("primary.subtle"))
            label(p, cell.adjusted(6, 0, -6, 0), title, "instrument.actual" if chosen else "text.primary",
                  "md", weight="semibold", align=Qt.AlignLeft if not i else Qt.AlignRight)
        if wide:
            center = area.center().x()
            label(p, QRectF(center-58, 6, 116, 30), self._text("sonar_tx"), "text.secondary", "sm")
            box = boxes["port"]
            p.setPen(pen("text.secondary", 1.5))
            p.drawLine(QPointF(center, box.y()+6), QPointF(center, box.bottom()-6))
            down = self._config["time_axis"] == "down"
            marker(p, QPointF(center, box.bottom()-4 if down else box.y()+4), 0 if down else 180,
                   0, 4, role="text.secondary")
        if self._selection and self._selection[1] is not None:
            side, row, col = self._selection
            p.setPen(pen("text.primary", 1.5, True))
            for box in boxes.values():
                y = self._time_y(box, row)
                p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            if self.selected_sample():
                pos = self._xy(side, row, col)
                p.setPen(pen("instrument.horizon", 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(disc(pos, 6))
                p.setPen(pen("instrument.outline", 1))
                p.drawEllipse(disc(pos, 8))
        if data is not None:
            title = self._text("sonar_slant")
            if self.is_frozen():
                title = self._text("trail_freeze")+"   ·   "+title
            if not wide:
                title = self._name(self._side)+"   ·   "+title
            line = QRectF(6, area.bottom()-54, area.width()-12, 24)
            label(p, line, title, "text.secondary", "sm")
            label(p, line.translated(0, 24), self._info(), "text.primary", "sm", weight="medium")
