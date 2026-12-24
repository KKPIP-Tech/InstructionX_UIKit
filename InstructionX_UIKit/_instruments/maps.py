# -*- coding: utf-8 -*-
"""图面和叠层共享配准、覆盖裁剪、状态栏和视口手势。"""

from __future__ import annotations

from math import hypot

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QPainter, QPainterPath, QPolygonF

from .drawing import clipped, disc, ink, label, marker, pen, polar
from .layers import LayerHost
from .model import ViewState
from .projection import MapTransform
from .surface import ExternalView


def distance_to_segment(pt, a, b):
    """点到线段的逻辑像素距离。"""
    line = b-a
    size = QPointF.dotProduct(line,line)
    t = min(1.,max(0., QPointF.dotProduct(pt-a,line)/size)) if size else 0
    offset = pt-(a+t*line)
    return hypot(offset.x(),offset.y())


class MapView(LayerHost, ExternalView):
    """地图基座只画外部提供的图像、刻度和叠层。无法配准时撤下空间对象。"""

    def __init__(self, parent=None, *, clock=None):
        self._center = self._origin = self._drag = self._context = None
        self._offset = QPointF()
        self._coverage = QPainterPath()
        super().__init__(parent, clock=clock)

    def _face(self):
        return QRectF(self.rect()).adjusted(4,36,-4,-36)

    def _own(self):
        if self._channels.readings["own"].reference in ("", "WGS84"):
            return self._value("own", trusted=True)

    def _identity(self):
        return (self._value("surface_id", trusted=True), self._cycle())

    def _cycle(self):
        return self._value("cycle",trusted=True) if "cycle" in self._fields else ""

    def _projection(self):
        return "Equirectangular"

    def _home(self):
        return self._own()

    def _direction(self):
        mode = self._config["orientation"]
        if mode == "north":
            return 0.
        if mode in self._fields and self._channels.readings[mode].reference in ("","T"):
            angle = self._value(mode, trusted=True)
            if angle is not None:
                return angle % 360

    def _scale(self):
        return self._config["range_nm"]*1852/max(1., self._face().height()/2)

    def _prepare_request(self):
        projection = self._projection()
        if not self._value("surface_id",trusted=True):
            return None, "missing"
        if projection not in ("Mercator","Equirectangular"):
            return None, "projection_mismatch"
        if self._direction() is None:
            return None, "map_no_direction"
        center = self.center_position()
        if center is None or abs(center[0])>=89.99:
            return None, "map_no_position"
        face = self._face()
        if face.isEmpty():
            return None, "view_mismatch"
        if self._cycle() is None:
            return None, "cycle_mismatch"
        params = self._request_fields((int(face.width()), int(face.height())))
        params.update(center=center, projection=projection, datum="WGS84", cycle=self._cycle(),
                      meters_per_pixel=self._scale(), bearing=self._direction(),
                      orientation=self._config["orientation"])
        return ViewState(dict(self.view_state()) | params, meta=self.view_state().meta), None

    def _validate_surface(self, state, registration):
        if not isinstance(registration,MapTransform):
            return "view_mismatch"
        if registration.surface_id!=state["surface_id"] or registration.cycle!=state["cycle"]:
            return "cycle_mismatch"
        if registration.datum!=state["datum"]:
            return "ref_mismatch"
        if registration.projection!=state["projection"]:
            return "projection_mismatch"
        for key in ("size","center","bearing","meters_per_pixel"):
            if getattr(registration,key)!=state[key]:
                return "view_mismatch"
        stamp, expected = registration.sampled_at, state["sampled_at"]
        if expected and (not stamp or abs((stamp-expected).total_seconds())*1000 > self._config["max_skew_ms"]):
            return "time_skew"
        status = registration.status
        if status=="partial" and not registration.coverage:
            return "uncovered"
        if status in ("ok","partial","overscale","no_license","stale","uncovered","no_surface","cycle_mismatch"):
            return status
        return "provider_failed"

    def map_transform(self) -> MapTransform | None:
        """取得当前通过配准检查的图面变换。局部坐标以底图左上角为原点。"""
        return self._registration

    def center_position(self) -> tuple | None:
        """当前请求的中心纬经度，随动模式取宿主定位。"""
        return self._center if self._center is not None else self._home()

    def _screen(self, point):
        t = self.map_transform()
        pos = t.to_pixel(point) if t is not None else None
        return self._face().topLeft()+pos if pos is not None else None

    def project(self, point: tuple) -> QPointF | None:
        """将覆盖内的位置转为控件坐标。图面未就绪、超界或位置无效时返回空。"""
        pos = self._screen(point)
        return pos if pos is not None and self._coverage.contains(pos) else None

    def position_at(self, point: QPointF) -> tuple | None:
        """反查指针所在的纬经度。覆盖外不提供拾取结果。"""
        if self._registration and self._coverage.contains(point):
            return self._registration.to_geo(point-self._face().topLeft())

    def _surface_changed(self):
        self._coverage = QPainterPath()
        t = self._registration
        if not t:
            return
        self._coverage.addRect(self._face())
        if t.coverage:
            pts = [self._screen(point) for point in t.coverage]
            mask = QPainterPath()
            if all(point is not None for point in pts):
                mask.addPolygon(QPolygonF(pts))
                mask.closeSubpath()
            self._coverage = self._coverage.intersected(mask)
        if self._coverage.isEmpty():
            self._surface_status = "uncovered"
            self._surface = self._registration = None

    def _reuse_static_map(self):
        """只有明确声明为静态底图的提供者才可合并请求，动态叠层总是读取最新观测。"""
        old = self._request_state
        if (old is None or self.view_state() is None or not self._running()
                or getattr(self._provider, "static_map", False) is not True
                or self._pending.revision is None and self._surface is None):
            return False
        state, _ = self._prepare_request()
        if state is None:
            return False
        before, after = old.meta, state.meta
        if (before.source, before.channel, before.session) != (after.source, after.channel, after.session):
            return False
        fields = ("surface_id", "size", "dpr", "theme", "sampled_at", "center", "projection",
                  "datum", "cycle", "meters_per_pixel", "bearing", "orientation", "scale",
                  "revision", "airport")
        if any(state.get(key) != old.get(key) for key in fields):
            return False
        if self._surface is not None and self._validate_surface(state, self._registration) != self._surface_status:
            return False
        self._request_state = state
        return True

    def _changed(self, previous):
        if self._context != self._identity() or not self.view_state():
            self._context = self._identity()
            self._center = None
            self._clear_selection()
        if self._reuse_static_map():
            return
        self._cancel_drag()
        super()._changed(previous)

    def _configured(self, previous):
        self._cancel_drag()
        super()._configured(previous)

    def _clear_selection(self):
        pass

    def _cancel_drag(self):
        self._origin = self._drag = None
        self._offset = QPointF()

    def _suspend(self):
        self._cancel_drag()
        super()._suspend()

    def _pan(self, offset):
        if self._registration is None:
            return
        dest = self._registration.to_geo(self._face().center()-self._face().topLeft()-offset)
        if dest and dest != self.center_position():
            self._center = dest
            self._navigate()

    def _navigate(self):
        self._request()

    def follow_position(self) -> None:
        """回到宿主当前提供的位置，结束手动平移。"""
        self._check_thread()
        self._cancel_drag()
        self._center = None
        self._navigate()

    def _zoom(self, step):
        value = self._config["range_nm"]
        low,high = self._limits["range_nm"]
        self.set_config(range_nm=min(high,max(low,value*2**-step)))

    def _pick(self, point):
        pass

    def wheelEvent(self, event):
        if not self._details and self.hasFocus() and self._face().contains(event.position()) and event.angleDelta().y():
            self._zoom(1 if event.angleDelta().y()>0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if self._details:
            return super().keyPressEvent(event)
        if key == Qt.Key_Home:
            self.follow_position()
        elif key in (Qt.Key_Plus,Qt.Key_Equal,Qt.Key_Minus):
            self._zoom(-1 if key==Qt.Key_Minus else 1)
        elif key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
            self._pan(QPointF(int(key==Qt.Key_Left)-int(key==Qt.Key_Right),
                              int(key==Qt.Key_Up)-int(key==Qt.Key_Down))*self._hit_size())
        elif key==Qt.Key_Escape and self._origin is not None:
            self._cancel_drag()
            self.update()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button()==Qt.LeftButton and not self._details and self._face().contains(event.position()):
            self._origin = event.position()
            self._drag = self._registration
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._origin is not None and event.buttons() & Qt.LeftButton:
            self._offset = event.position()-self._origin
            self.update()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button()==Qt.LeftButton and self._origin is not None:
            offset = event.position()-self._origin
            valid = self._registration is not None and self._drag is self._registration
            self._cancel_drag()
            self.update()
            if valid:
                if offset.manhattanLength() >= 5:
                    self._pan(offset)
                elif self._coverage.contains(event.position()):
                    self._pick(event.position())
            return
        super().mouseReleaseEvent(event)

    def _status(self):
        state = self._surface_status
        return self._text("map_"+state if state in ("ok","partial","overscale") else state)

    def _heading(self):
        return self._title_text()+" · "+self._format("surface_id")

    def _footer(self):
        return self._status()

    def _summary(self):
        return " · ".join((self._heading(), self._footer()))

    def _annotations(self, p):
        pass

    def _base_map(self, p, face):
        p.fillRect(face, ink("bg.muted"))
        # 缺图斜纹锚定在图面逻辑坐标，避免窗口内偏移和分数缩放改变缓存边缘的纹理相位。
        p.save()
        try:
            p.setRenderHint(QPainter.NonCosmeticBrushPatterns)
            p.fillRect(face, QBrush(ink("instrument.uncovered", .46), Qt.BDiagPattern))
        finally:
            p.restore()
        with clipped(p,face):
            p.translate(self._offset)
            if self._surface is not None:
                with clipped(p,self._coverage):
                    p.drawImage(face, self._surface)
                    for layer in self.layers():
                        if layer._visible and getattr(layer,"_base_layer",False):
                            p.save()
                            try:
                                layer._paint(p)
                            finally:
                                p.restore()
                    self._route_marks(p)

    def _route_marks(self, p):
        """在底图之上、本船和地理叠层之下绘制可复用的航线。"""

    def _draw_map(self, p, face):
        self._base_map(p, face)
        with clipped(p, face):
            p.translate(self._offset)
            if self._surface is not None:
                with clipped(p, self._coverage):
                    self._annotations(p)
                    for layer in self.layers():
                        if layer._visible and not getattr(layer,"_base_layer",False):
                            p.save()
                            try:
                                layer._paint(p)
                            finally:
                                p.restore()
            else:
                label(p,face,self._status(),"text.primary","title.sm",weight="medium")

    def _draw(self, p, area):
        face = self._face()
        if face.isEmpty():
            return
        self._draw_map(p, face)
        label(p,QRectF(10,2,area.width()-20,32),self._heading(),"text.primary","md",
              align=Qt.AlignLeft,weight="semibold")
        label(p,QRectF(10,area.bottom()-34,area.width()-20,32),self._footer(),
              "text.secondary","sm",align=Qt.AlignLeft)
        if self._registration:
            c = face.topLeft()+QPointF(29,29)
            p.setPen(pen("border"))
            p.setBrush(ink("bg.elevated",.94))
            p.drawEllipse(disc(c,23))
            marker(p,c,-self._registration.bearing+180,-16,4,role="instrument.actual")
            label(p,disc(c,10),self._text("north"),"text.primary","sm",weight="semibold")

    def _draw_layers(self, p):
        # 地理图层已与底图共同平移。独立状态不受配准、覆盖和图层可见性影响。
        for layer in self.layers():
            status = getattr(layer,"_paint_status",None)
            if status:
                status(p)
