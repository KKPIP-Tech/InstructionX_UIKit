# -*- coding: utf-8 -*-
"""医学影像视口，分离原始帧、显示变换和源像素读数。"""

from math import floor, hypot, isfinite

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QTransform

from .._draw import draw_arc
from ._image_geometry import draw_compass, orientation, spacing, texcoords, transform
from ._render.controls import ActionView, box
from ._render.layers import Plane
from ._render.pixels import default_window, frame_image, plane_window
from ._render.view import clipped, ink, label, pen
from ._wave_scene import line
from .documents import FrameRef
from .models import DocumentRef

_TOOLS = ("slice", "pan", "zoom", "level", "rotate", "probe", "measure")
_LEFT = Qt.AlignLeft | Qt.AlignVCenter
_RIGHT = Qt.AlignRight | Qt.AlignVCenter


class ImageViewport(ActionView):
    """以单帧或同源帧集合为输入。公开坐标均以零基像素中心和逻辑屏幕点表示。"""

    _preferred = "rhi"
    frame_changed = Signal(object)
    frame_requested = Signal(object)
    probe_changed = Signal(object)
    window_changed = Signal(object)
    view_changed = Signal(object)
    measurement_changed = Signal(object)
    tool_changed = Signal(str)

    def __init__(self, parent=None, *, backend="auto", controls=True):
        super().__init__(parent, backend=backend)
        self._presentation = self._prior_view = None
        self._controls = bool(controls)
        self._ticket = 0
        self._index = -1
        self._refs = self._frames = ()
        self._title = ""
        self._current = self._cached = None
        self._problem = ""
        self._tool = "probe"
        self._drag = self._probe = self._measure = None
        self._window = None
        self._invert = False
        self._linear = False
        self._zoom, self._rotate = 1., 0.
        self._flip = (False, False)
        self._offset = QPointF()
        self._layers = []
        self._axis = self._markup = None
        self._caption = True
        self._slider = QRectF()

    @property
    def frame(self):
        """当前装入的只读帧。缺帧或等待异步数据时为 None。"""
        return self._current

    @property
    def frame_index(self):
        """当前零基位置，未装入序列时为 −1。"""
        return self._index

    @property
    def frame_count(self):
        """当前可选的帧数。"""
        return len(self._refs)

    @property
    def tool(self):
        """当前左键动作。"""
        return self._tool

    def set_controls(self, visible=True, *, captions=True):
        """控制工具栏、层号条和四角信息，便于装配到组合视图。"""
        self._controls, self._caption = bool(visible), bool(captions)
        self._buttons.clear()
        self._changed()

    def set_source_label(self, title):
        """设定宿主已授权的序列名。不会自动读取文件名或身份信息。"""
        self._title = str(title)
        self._refresh()

    def add_layer(self, layer):
        """附加一个支持当前视口的独立交互或显示层。"""
        if layer not in self._layers:
            layer._attach(self)
            self._layers.append(layer)
            self._refresh()
        return layer

    def remove_layer(self, layer):
        """取消层的绘制和输入，解除与本视口的信号关联。"""
        if layer in self._layers:
            self._layers.remove(layer)
            layer._detach(self)
            self._refresh()

    def set_document(self, document, *, index=0, title=""):
        """装入已解码帧或同一来源的一组帧。切换时清除旧的探针、调整和挂起请求。"""
        if document is None:
            self.clear()
            return
        frames = (document,) if isinstance(document, FrameRef) else tuple(document)
        if not all(isinstance(f, FrameRef) for f in frames):
            raise TypeError("image.frame")
        self._install(tuple(f.ref for f in frames), frames, index, title)

    def set_sequence(self, refs, *, index=0, title=""):
        """只装入帧引用。由宿主接收 frame_requested，在 GUI 线程调用 present_frame。"""
        self._install(tuple(refs), (), index, title)

    def _install(self, refs, frames, index, title):
        if not refs:
            self.clear()
            return
        if (not all(isinstance(r, DocumentRef) and r.token == refs[0].token for r in refs)
                or type(index) is not int or not 0 <= index < len(refs)):
            raise ValueError("image.sequence")
        self._clear()
        self._title = str(title)
        self._refs, self._frames = refs, frames
        self.set_frame_index(index)

    def _clear(self):
        self._presentation = self._prior_view = None
        self._ticket += 1
        self._current = self._cached = self._window = self._drag = self._probe = self._measure = None
        self._title = self._problem = ""
        self._refs = self._frames = ()
        self._index = -1
        self._invert = False
        self._zoom, self._rotate = 1., 0.
        self._flip = False, False
        self._offset = QPointF()

    def clear(self):
        self._clear()
        self._publish()

    def set_frame_index(self, index, *, prepared=None):
        """请求零基位置。可将宿主已就绪的同源帧与位置一起交付，避免发布临时空态。"""
        if type(index) is not int or not 0 <= index < self.frame_count:
            raise ValueError("image.index")
        if prepared is not None and (self._frames or not isinstance(prepared, FrameRef)
                                     or prepared.ref != self._refs[index]):
            raise ValueError("image.prepared")
        if self._index == index and self.frame is not None:
            return
        self._restore_display()
        self._ticket += 1
        self._index = index
        self._current = self._cached = self._probe = self._measure = None
        if self._drag and self._drag[0] not in ("slice", "slider"):
            self._drag = None
        self._problem = "reading"
        if self._frames or prepared is not None:
            self.present_frame(self._ticket, self._frames[index] if self._frames else prepared)
            return
        request = dict(ticket=self._ticket, ref=self._refs[index], index=index)
        self._publish()
        if request["ticket"] == self._ticket:
            self.frame_requested.emit(request)

    def present_frame(self, ticket, frame):
        """核对请求、来源、帧键和修订后装入。传 None 表示读取失败。迟到时返回 False。"""
        if (ticket != self._ticket or self._index < 0 or self.frame is not None
                or self._problem == "readFailed"):
            return False
        if frame is not None and (not isinstance(frame, FrameRef) or frame.ref != self._refs[self._index]):
            return False
        if frame is not None and (frame.pixels.ndim == 3 and frame.pixels.dtype != np.uint8
                                  or frame.dimensions.get("voi", "LINEAR") != "LINEAR"
                                  or frame.window is not None and frame.window[1] < 1):
            frame = None
        self._current = frame
        self._problem = "" if frame else "readFailed"
        if frame and self._window is None:
            self._window = default_window(frame)
        self._publish()
        return frame is not None

    def _publish(self):
        self._changed()
        frame = self.frame
        self.frame_changed.emit(dict(index=self._index, count=self.frame_count,
                                     ref=frame.ref if frame else None, version=self._version,
                                     series=frame.dimensions.get("series") if frame else None,
                                     dimensions=frame.dimensions if frame else None, state=self._problem))

    def set_tool(self, tool):
        """选择 slice、pan、zoom、level、rotate、probe 或 measure。"""
        if tool not in _TOOLS:
            raise ValueError("image.tool")
        self._tool = tool
        self._drag = self._probe = None
        self._refresh()
        self.tool_changed.emit(tool)

    def window_level(self):
        """返回当前中心、宽度、反相标志。无影像时返回 None。"""
        if not self._window:
            return None
        return dict(center=self._window[0], width=self._window[1], invert=self._invert)

    def set_window(self, center, width, *, invert=None):
        """显示域的中心和宽度，宽度最小为 1。不会改动源像素。"""
        plane_window(center, width)
        self._window = float(center), float(width)
        if invert is not None:
            self._invert = bool(invert)
        self._cached = None
        self._refresh()
        self.window_changed.emit(self.window_level())

    def set_inverted(self, value):
        """对光度解释后的显示结果附加反相。"""
        self._invert = bool(value)
        self._cached = None
        self._refresh()
        self.window_changed.emit(self.window_level())

    def set_interpolation(self, linear):
        """选择线性或最近邻图像采样。探针始终读取最近的原像素。"""
        self._linear = bool(linear)
        self._refresh()

    def set_view(self, *, zoom=None, rotation=None, pan=None, flip=None):
        """设置适配倍率、顺时针角度、逻辑像素平移和水平、垂直镜像。"""
        z = float(zoom) if zoom is not None else self._zoom
        a = float(rotation) if rotation is not None else self._rotate
        pos = QPointF(*pan) if pan is not None else self._offset
        flags = tuple(map(bool, flip)) if flip is not None else self._flip
        if (not .01 <= z <= 256 or not all(map(isfinite, (a, pos.x(), pos.y()))) or len(flags) != 2):
            raise ValueError("image.view")
        self._zoom, self._rotate, self._offset, self._flip = z, a % 360, pos, flags
        self._changed()

    @property
    def presentation(self):
        """当前帧已绑定的灰阶呈现状态，未启用时为空。"""
        return self._presentation.state if self._presentation else None

    def _restore_display(self):
        if self._presentation:
            (self._window, self._invert, self._zoom, self._rotate,
             self._offset, self._flip) = self._prior_view
            self._presentation = self._prior_view = self._cached = None

    def set_presentation(self, state=None, *, pixels_per_mm=None):
        """应用显式关联的 GSPS。TRUE SIZE 须另给当前屏幕校准后的物理像素每毫米。传空恢复。"""
        from ._presentation import Presentation
        from .dicom.presentation import PresentationState
        from .source import MedicalError
        if state is None:
            if not self._presentation:
                return
            self._restore_display()
        else:
            if not isinstance(state, PresentationState):
                raise TypeError("gsps.type")
            current = self.presentation
            if current and current.ref.key == state.ref.key and current.ref.token == state.ref.token and (
                    current.ref.revision > state.ref.revision):
                raise MedicalError("stale")
            prepared = Presentation(self, state, pixels_per_mm)
            if not self._presentation:
                self._prior_view = (self._window, self._invert, self._zoom, self._rotate,
                                    self._offset, self._flip)
            self._presentation = prepared
            self._rotate, self._flip = state.rotation, (state.flip, False)
            self._zoom, self._offset = 1., QPointF()
            self._window = state.window or default_window(self.frame)
            self._invert = bool(state.inverse) != (self.frame.photometric == "MONOCHROME1")
        self._drag = self._probe = self._measure = self._cached = None
        self._changed()
        self.window_changed.emit(self.window_level())

    def presentation_point(self, units, point):
        """将 PIXEL 外缘坐标或 DISPLAY 相对坐标映射到逻辑屏幕点。"""
        return self._presentation.project(self, units, point) if self._presentation else None

    def event(self, event):
        if (event.type() in (QEvent.DevicePixelRatioChange, QEvent.ScreenChangeInternal)
                and (pr := getattr(self, "_presentation", None)) and pr.state.mode == "TRUE SIZE"
                and (self.screen() != pr.screen or self.devicePixelRatioF() != pr.dpr)):
            self.set_presentation(None)
        return super().event(event)

    def reset_view(self):
        """保留层号，恢复适配、方向与该帧原始窗。"""
        self._restore_display()
        self._drag = self._probe = self._measure = None
        if self.frame:
            self.set_window(*default_window(self.frame), invert=False)
        self.set_view(zoom=1., rotation=0., flip=(False, False), pan=(0., 0.))

    def view_state(self):
        """读取视图变换、方向字母、标尺与源帧引用。"""
        marks, ratio = self._orientation()
        return dict(zoom=self._zoom, rotation=self._rotate, pan=self._offset.toTuple(),
                    flip=self._flip, marks=marks, units_per_pixel=ratio,
                    ref=self.frame.ref if self.frame else None)

    def _changed(self):
        self._refresh()
        self.view_changed.emit(self.view_state())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_current"):
            self.view_changed.emit(self.view_state())

    def image_rect(self):
        """当前有效的绘图区，逻辑像素。"""
        if self._markup is not None and self._markup.visible and self._markup._panel:
            return self._markup._region()
        room = 46 if self._controls and self.height() >= 138 else 0
        return QRectF(0, room, self.width(), self.height()-room*2)

    def _mapping(self):
        if not self.frame:
            return QTransform()
        if self._presentation:
            return self._presentation.geometry(self)[0]
        return transform(self.image_rect(), self.frame.pixels.shape, spacing(self.frame.geometry),
                         self._zoom, self._offset, self._rotate, self._flip)

    def _orientation(self):
        if not self.frame:
            return (), None
        return orientation(self.frame.geometry, self._mapping(), self._text)

    def image_to_view(self, x, y):
        """将含小数的零基列、行坐标映射到视口。"""
        if not self.frame:
            return None
        return self._mapping().map(QPointF(x, y))

    def view_to_image(self, point, *, bounded=True):
        """反算视口逻辑点。默认拒绝超出图像或被工具栏盖住的点。"""
        if not self.frame or bounded and not self.image_rect().contains(point):
            return None
        pt = self._mapping().inverted()[0].map(QPointF(point))
        h, w = self.frame.pixels.shape[:2]
        if bounded and not (-.5 <= pt.x() < w-.5 and -.5 <= pt.y() < h-.5):
            return None
        return pt

    def probe_at(self, point):
        """返回有效源像素、标定值、坐标与单位。无标定时不报告世界坐标。"""
        pt = self.view_to_image(point)
        if pt is None:
            return None
        x, y = floor(pt.x()+.5), floor(pt.y()+.5)
        f = self.frame
        value = f.probe(x, y)
        if value is None:
            return None
        geo = f.geometry
        return dict(ref=f.ref, x=x, y=y, raw=f.pixels[y, x].tolist(), value=value,
                    world=tuple(geo.to_world((x, y, 0))) if geo.calibrated else None,
                    unit=f.unit, space=geo.space if geo.calibrated else "")

    def _layer(self):
        f = self.frame
        if not f:
            return None
        window = plane_window(*self._window)
        inv = self._invert != (f.photometric == "MONOCHROME1")
        return Plane(f, *window, inv, self._linear, *texcoords(self._mapping(), f.pixels.shape, self),
                     background="medical.image")

    def _paint(self, p):
        p.fillRect(QRectF(self.rect()), ink("medical.image"))
        if self.frame:
            if self._cached is None:
                self._cached = frame_image(self.frame, window=self._window, invert=self._invert)
            with clipped(p, self.image_rect()):
                p.setTransform(self._mapping())
                p.setRenderHint(QPainter.SmoothPixmapTransform, self._linear)
                p.drawImage(QPointF(-.5, -.5), self._cached)
            for layer in self._layers:
                if layer.visible and hasattr(layer, "_paint_reference"):
                    layer._paint_reference(p, self._layer())
        self._overlay(p)

    def _overlay(self, p):
        self._buttons.clear()
        rect = self.image_rect()
        if not self.frame:
            p.fillRect(rect, ink("medical.image"))
            label(p, rect, self._text(self._problem or "emptyImage"), "medical.caption")
        else:
            with clipped(p, rect):
                if self._caption:
                    self._captions(p, rect)
                if self._axis:
                    self._axis._draw(p, rect)
                else:
                    draw_compass(p, rect, self._orientation(), self.frame.geometry.unit)
                for layer in self._layers:
                    if layer is not self._axis and layer.visible:
                        layer._draw(p, rect)
                if self._presentation:
                    self._presentation.paint(self, p)
                if self._measure:
                    self._draw_measure(p)
                if self._probe:
                    self._draw_probe(p, rect)
                if self.frame.dimensions.get("lossy"):
                    length = min(182, rect.width()-8)
                    tag = QRectF(rect.center().x()-length*.5, rect.bottom()-36, length, 26)
                    box(p, tag, "medical.bar")
                    label(p, tag, self._text("lossy"), "medical.amber", "sm", weight="semibold")
        if self._markup is not None and self._markup.visible and self._markup._panel:
            self._markup._chrome(p, rect)
        elif rect.top():
            self._bars(p, rect)

    def leaveEvent(self, event):
        for layer in self._layers:
            if layer.visible and hasattr(layer, "_leave"):
                layer._leave()
        super().leaveEvent(event)

    def _captions(self, p, rect):
        left = rect.left()+15
        top = rect.top()+8
        w = rect.width()*.5-40
        if w < 70:
            return
        f = self.frame
        title = self._title or f.dimensions.get("modality", "")
        if f.dimensions.get("lossy") and rect.height() > 190:
            box(p, QRectF(left-6, top-2, min(w+12, 174), 48), "medical.image", alpha=.84)
            box(p, QRectF(rect.right()-99, rect.bottom()-35, 91, 24), "medical.image", alpha=.84)
        label(p, QRectF(left, top, w, 22), title, "medical.bright", "sm",
              align=_LEFT, weight="semibold")
        right = rect.right()-w-15
        if self.frame_count > 1:
            label(p, QRectF(right, top, w, 22), self._counter(), "medical.caption", "sm", align=_RIGHT)
        if self._markup and self._markup.visible and self._markup._panel:
            return
        if rect.height() > 190:
            h, cols = f.pixels.shape[:2]
            size = f"{cols} × {h}"
            if f.geometry.calibrated:
                sx, sy = spacing(f.geometry)
                size += f"  ·  {sx:g} × {sy:g} {f.geometry.unit}"
            label(p, QRectF(left, top+22, w, 22), size, "medical.caption", "sm", align=_LEFT)
            if f.pixels.ndim == 2:
                c, width = self._window
                value = self._text("grayWindow", w=f"{width:.5g}", l=f"{c:.5g}")
                label(p, QRectF(right, top+22, w, 22), value, "medical.caption", "sm", align=_RIGHT)
        if rect.height() > 126:
            value = self._text("magnification", percent=f"{self._zoom*100:.0f}")
            label(p, QRectF(right, rect.bottom()-34, w, 22), value, "medical.caption", "sm", align=_RIGHT)

    def _counter(self):
        return f"{self._index+1:0{len(str(self.frame_count))}d} / {self.frame_count}"

    def _draw_probe(self, p, rect):
        probe = self._probe
        pt = self.image_to_view(probe["x"], probe["y"])
        if not rect.contains(pt):
            return
        x, y = pt.toTuple()
        role = "medical.mint"
        p.setPen(pen(role, 1.2))
        p.drawEllipse(QRectF(x-9, y-9, 18, 18))
        line(p, x-14, y, x+14, y)
        line(p, x, y-14, x, y+14)
        info = probe["unit"] and probe["value"] != probe["raw"]
        w, h = min(172, rect.width()-12), 86 if info else 64
        if w < 40:
            return
        side = 1 if x+w+46 < rect.right() or x < rect.center().x() else -1
        left = x+max(42, rect.width()*.12) if side == 1 else x-w-max(42, rect.width()*.12)
        left = min(rect.right()-w-6, max(rect.left()+6, left))
        top = min(rect.bottom()-h-6, max(rect.top()+6, y-90 if y > rect.top()+96 else y+30))
        edge = left if side == 1 else left+w
        mid = top+24
        line(p, x+side*7, y+(7 if mid > y else -7), edge-32*side, mid)
        line(p, edge-32*side, mid, edge, mid)
        box(p, QRectF(left, top, w, h), "medical.bar", "medical.grid", 6)
        label(p, QRectF(left+12, top+5, w-24, 24), self._text("pixel", x=probe["x"], y=probe["y"]),
              "medical.bright", "sm", align=_LEFT)
        label(p, QRectF(left+12, top+29, w-24, 26), self._text("originalValue", value=probe["raw"]),
              role, "md", align=_LEFT, weight="bold")
        if info:
            label(p, QRectF(left+12, top+54, w-24, 22), f'{probe["value"]:g} {probe["unit"]}',
                  "medical.caption", "sm", align=_LEFT)

    def _distance(self):
        a, b = self._measure
        geo = self.frame.measurement_geometry((a.toTuple(), b.toTuple()))
        d = (b-a).toTuple()
        if geo.calibrated:
            length = float(np.linalg.norm(geo.affine[:3, :2] @ d))
            unit = geo.unit
        else:
            length, unit = hypot(*d), self._text("pixelUnit")
        return dict(ref=self.frame.ref, start=a.toTuple(), end=b.toTuple(),
                    value=length, unit=unit, calibration=geo.calibration)

    def _draw_measure(self, p):
        a, b = (self.image_to_view(*pt.toTuple()) for pt in self._measure)
        p.setPen(pen("medical.amber", 1.6))
        p.drawLine(a, b)
        for pt in (a, b):
            p.drawEllipse(QRectF(pt.x()-4, pt.y()-4, 8, 8))
        value = self._distance()
        r = QRectF(0, 0, 144, 26)
        r.moveCenter((a+b)*.5+QPointF(0, -19))
        box(p, r, "medical.bar")
        label(p, r, self._text("distance", value=f'{value["value"]:.4g}', unit=value["unit"]),
              "medical.amber", "sm")

    def _symbol(self, p, name, x, y, role):
        p.setPen(pen(role, 1.4))

        def edge(a, b, c, d):
            line(p, x+a, y+b, x+c, y+d)

        square = QRectF(x-7, y-7, 14, 14)
        if name == "slice":
            for dy in (0, 4, 8):
                edge(-8, dy-4, 0, dy)
                edge(0, dy, 8, dy-4)
            edge(-8, -4, 0, -8)
            edge(0, -8, 8, -4)
        elif name in ("zoom", "probe", "pan"):
            if name == "pan":
                for sign in (-1, 1):
                    for tip in (-3, 3):
                        edge(8*sign, 0, 5*sign, tip)
                        edge(0, 8*sign, tip, 5*sign)
            else:
                p.drawEllipse(square)
            n = 3 if name == "zoom" else 9
            edge(-n, 0, n, 0)
            edge(0, -n, 0, n)
            if name == "zoom":
                edge(5, 5, 10, 10)
        elif name == "rotate":
            draw_arc(p, square, 138, -285, pen(role, 1.4))
            edge(-6, -7, -6, -2)
            edge(-6, -2, -2, -2)
        elif name == "measure":
            edge(-8, 3, 3, -8)
            edge(-3, 8, 8, -3)
            edge(-8, 3, -3, 8)
            edge(3, -8, 8, -3)
            for i in (-5, -2, 1):
                edge(i, -5-i, i+2, -3-i)
        else:
            p.drawEllipse(square)
            edge(0, -7, 0, 7)
            for i in (-3, 0, 3):
                edge(0, i, 6, i)

    def _bars(self, p, rect):
        w, bar = rect.width(), rect.y()
        p.fillRect(QRectF(0, 0, w, bar), ink("bg.base"))
        p.fillRect(QRectF(0, rect.bottom(), w, bar), ink("medical.bar"))
        if w < 540:
            self._button(p, QRectF(10, 8, min(138, w*.52), 30), "tools",
                         self._text(self._tool), arrow=True)
        else:
            step = min(104, (w-104)/len(_TOOLS))
            for i, name in enumerate(_TOOLS):
                x = 10+i*step
                r = QRectF(x, 8, step-4, 30)
                value = self._text(name)
                self._buttons[name] = r, value
                active = self._tool == name
                focused = self._focus == name and self.hasFocus()
                role = "primary" if active else "medical.muted"
                if active or self._hover == name or focused:
                    box(p, r, "primary.subtle" if active else "bg.muted",
                        "primary" if focused else None)
                if step >= 83:
                    self._symbol(p, name, x+17, 23, role)
                    r = r.adjusted(26, 0, -4, 0)
                label(p, r, value, role, "sm", weight="semibold" if active else "medium")
        self._button(p, QRectF(w-82, 8, 68, 30), "reset", self._text("reset"))
        y = rect.bottom()+bar*.5
        label(p, QRectF(6, y-13, 56, 24), self._text("sliceIndex"), "medical.caption", "sm")
        self._slider = QRectF(68, y-12, max(2, w-200), 24)
        x = self._slider.x()+self._slider.width()*max(0, self._index)/max(1, self.frame_count-1)
        p.setPen(pen("medical.grid", 3))
        line(p, self._slider.x(), y, self._slider.right(), y)
        if self.frame_count:
            p.setPen(pen("medical.cyan", 3))
            line(p, self._slider.x(), y, x, y)
            p.setPen(pen("medical.cyan", 1.5))
            p.setBrush(ink("medical.bright"))
            p.drawEllipse(QRectF(x-6, y-6, 12, 12))
            p.setBrush(Qt.NoBrush)
        label(p, QRectF(w-120, y-13, 100, 26), self._counter(), "medical.bright", "sm",
              align=_RIGHT, weight="semibold")

    def _action(self, key):
        if key in _TOOLS:
            self.set_tool(key)
        elif key == "tools":
            self._choice(key, [(k, self._text(k)) for k in _TOOLS], self._tool, self.set_tool)
        elif key == "reset":
            self.reset_view()
        else:
            for layer in reversed(self._layers):
                if layer.visible and hasattr(layer, "_action") and layer._action(key):
                    return

    def _zoom_at(self, point, zoom):
        ratio = max(.01, min(256., zoom))/self._zoom
        anchor = point-self.image_rect().center()
        self.set_view(zoom=self._zoom*ratio, pan=(anchor+(self._offset-anchor)*ratio).toTuple())

    def _move_to(self, index):
        if self.frame_count:
            i = max(0, min(self.frame_count-1, index))
            if i != self._index:
                self.set_frame_index(i)

    def _layer_event(self, kind, event):
        return any(layer.visible and hasattr(layer, "_handle") and layer._handle(kind, event)
                   for layer in reversed(self._layers))

    def _slide(self, point):
        position = (point.x()-self._slider.x())/self._slider.width()
        self._move_to(round((self.frame_count-1)*position))

    def _sample(self, point):
        self._probe = self.probe_at(point)
        self.probe_changed.emit(self._probe)
        self._refresh()

    def mousePressEvent(self, event):
        pt = event.position()
        if self._hit(pt) or not self.frame_count:
            return super().mousePressEvent(event)
        self.setFocus(Qt.MouseFocusReason)
        if self._controls and self._slider.contains(pt) and event.button() == Qt.LeftButton:
            self._drag = ("slider", pt, self._index)
            self._slide(pt)
            return
        if not self.image_rect().contains(pt):
            return super().mousePressEvent(event)
        if self._layer_event("press", event):
            return
        mode = {Qt.LeftButton: self._tool, Qt.RightButton: "level", Qt.MiddleButton: "pan"}.get(
            event.button())
        if mode is None or mode != "slice" and not self.frame:
            return
        if mode == "level" and self.frame.pixels.ndim == 3:
            return
        if mode == "measure":
            a = self.view_to_image(pt)
            if self._readonly or a is None or not self.frame.allows("geometry"):
                return
            self._measure = (a, a)
        self._drag = mode, pt, self._index, self._offset, self._zoom, self._rotate, self._window
        if mode == "probe":
            self._sample(pt)

    def _move(self, pt):
        mode, start, index, *params = self._drag
        delta = pt-start
        if mode == "slider":
            self._slide(pt)
        elif mode == "slice":
            self._move_to(index+round(delta.y()/6))
        elif mode == "probe":
            self._sample(pt)
        elif mode == "pan":
            self.set_view(pan=(params[0]+delta).toTuple())
        elif mode == "rotate":
            self.set_view(rotation=params[2]+delta.x()*.5)
        elif mode == "zoom":
            self._zoom_at(start, params[1]*2**max(-15., min(15., -delta.y()/130)))
        elif mode == "level":
            center, width = params[3]
            step = max(1., width)/300
            self.set_window(center-delta.y()*step, max(1., width+delta.x()*step))
        elif mode == "measure" and (end := self.view_to_image(pt)) is not None:
            self._measure = self._measure[0], end
            self._refresh()

    def mouseMoveEvent(self, event):
        if self._drag:
            self._move(event.position())
        elif not self._layer_event("move", event):
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag:
            self._move(event.position())
            self._drag = None
            if self._measure and self._tool == "measure":
                self.measurement_changed.emit(self._distance())
            return
        if self._press is not None or not self._layer_event("release", event):
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if self._layer_event("wheel", event):
            return
        if self.frame_count:
            delta = event.angleDelta().y() or event.pixelDelta().y()
            if event.modifiers() & Qt.ControlModifier or self.frame_count == 1:
                self._zoom_at(event.position(), self._zoom*2**max(-6., min(6., delta/600)))
            elif delta:
                self._move_to(self._index + (-1 if delta > 0 else 1))
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        if self._layer_event("key", event):
            return
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp):
            self._move_to(self._index-1)
        elif key in (Qt.Key_Right, Qt.Key_Down, Qt.Key_PageDown):
            self._move_to(self._index+1)
        elif key == Qt.Key_Home:
            self._move_to(0)
        elif key == Qt.Key_End:
            self._move_to(self.frame_count-1)
        elif key == Qt.Key_I:
            self.set_inverted(not self._invert)
        elif key == Qt.Key_R:
            self.set_view(rotation=self._rotate+90)
        elif key in (Qt.Key_H, Qt.Key_V):
            self.set_view(flip=(self._flip[0] != (key == Qt.Key_H), self._flip[1] != (key == Qt.Key_V)))
        elif key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self._zoom_at(self.image_rect().center(), self._zoom*(.8 if key == Qt.Key_Minus else 1.25))
        elif key == Qt.Key_0:
            self.reset_view()
        elif key == Qt.Key_Escape:
            self._drag = self._probe = self._measure = None
            self._refresh()
        else:
            super().keyPressEvent(event)
