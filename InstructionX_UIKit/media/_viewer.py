# -*- coding: utf-8 -*-
"""画面、透明交互层与取样栏。绘制成功后才替换可取样的映射。"""

from dataclasses import replace

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QWidget

from .planes import NV12, cpu_image, frame_sides
from .._viewport_activity import ViewportActivity
from ..accessibility import _announce
from ..components.button import Button
from ..i18n import bind_text, tr
from ..theme import T, set_font, set_property


class Probe(QWidget):
    """取样值可聚焦、可复制。窄栏时保留紧凑的坐标显示。"""

    def __init__(self, parent):
        super().__init__(parent)
        grid = QGridLayout(self)
        margin = T("layout.gutter")
        grid.setContentsMargins(margin, margin, margin, margin)
        grid.setSpacing(T("layout.inline.gap"))
        title = QLabel(self)
        bind_text(title, "media.pick")
        set_font(title, "md", "semibold")
        grid.addWidget(title, 0, 0, 1, 2)
        self.values = []
        for i, key in enumerate(("x", "y", "u", "v", "frame", "pts", "revision"), 1):
            name = QLabel(self)
            bind_text(name, "media."+key)
            set_property(name, "role", "secondary")
            set_font(name, "sm")
            grid.addWidget(name, i, 0)
            value = QLabel(self)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            name.setBuddy(value)
            set_font(value, "sm")
            grid.addWidget(value, i, 1)
            self.values.append(value)
        grid.setRowStretch(8, 1)
        self.copy = Button(parent=self)
        bind_text(self.copy, "media.copy")
        grid.addWidget(self.copy, 9, 0, 1, 2)
        self.setMinimumWidth(T("layout.control.h.lg") * 5)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T("color.bg.subtle")))
        r = T("radius.md")
        p.drawRoundedRect(self.rect(), r, r)
        p.end()

    def present(self, hit, mapping):
        f = mapping.frame if mapping else None
        values = [*hit.pixel, *(f"{v:.4f}" for v in hit.uv)] if hit else ["—"]*4
        values.extend((f.frame_id, tr(self, "media.valueSeconds", value=f"{float(f.pts):.3f}"),
                       mapping.revision) if f else ("—", "—", "—"))
        for key, value in zip(self.values, values):
            if key.text() != str(value):
                key.setText(str(value))
        self.copy.setEnabled(hit is not None)


class RasterFrame(QWidget):
    """离屏及回退路径，原图和几何共享一次正变换。"""

    def paintEvent(self, event):
        owner = self.parentWidget().owner
        mapping = owner._mapping()
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T("color.bg.muted")))
        if mapping and mapping.valid:
            mapping.unavailable = tuple((side, frame, "raster") for side, frame in frame_sides(mapping)
                                        if cpu_image(frame.image) is None)
        if mapping and getattr(mapping, "unavailable", ()):
            if not hasattr(mapping, "pair") or not mapping.keep_available(mapping.unavailable):
                p.end()
                owner._painted(mapping)
                return
        if mapping and mapping.valid and hasattr(mapping, "paint_raster"):
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            mapping.paint_raster(p)
        elif mapping and mapping.valid:
            f = mapping.frame
            w, h = f.source_size
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.setTransform(mapping.forward)
            p.setClipRect(mapping.source_rect)
            image = cpu_image(f.image)
            if isinstance(image, NV12):
                image = image.to_image()
            if getattr(mapping, "grade", None):
                image = mapping.grade.raster(image)
            p.drawImage(QRectF(0, 0, w, h), image)
            if owner._frame_layers:
                p.resetTransform()
                p.setClipping(False)
                owner._draw_frame_layers(p, mapping, owner._frame_entries(mapping))
        p.end()
        owner._painted(mapping)


class Picture(QWidget):
    """固定的逻辑视口。画面后端重建不改变外部坐标系。"""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.can_accelerate = owner._backend == "rhi"
        self.retrying = False
        if self.can_accelerate:
            try:
                self.surface = self._gpu_surface()
            except (ImportError, RuntimeError) as exc:
                owner._backend = "raster"
                owner._reason = str(exc)
                self.surface = RasterFrame(self)
        else:
            self.surface = RasterFrame(self)
        self._screen_ratio = self.devicePixelRatioF()
        self.overlay = Interaction(self)
        self.activity = ViewportActivity(self)
        self.setMinimumSize(T("layout.control.h.md")*3, T("layout.control.h.md")*3)

    def refresh_frame(self):
        if isinstance(self.surface, RasterFrame):
            self.surface.update()
        else:
            self.surface.refresh_frame()

    def _gpu_surface(self):
        from ._video_rhi import VideoSurface
        view = VideoSurface(self)
        view.failed.connect(self._fallback, Qt.QueuedConnection)
        return view

    def _replace(self, surface, backend, reason):
        old, self.surface = self.surface, surface
        self.owner._backend, self.owner._reason = backend, reason
        surface.setGeometry(self.rect())
        surface.stackUnder(self.overlay)
        self.owner._resize_view()
        surface.show()
        old.hide()
        old.deleteLater()

    def _fallback(self, reason):
        if self.sender() is not self.surface or isinstance(self.surface, RasterFrame):
            return
        self.retrying = False
        self._replace(RasterFrame(self), "raster", reason)
        self.owner.backend_changed.emit("raster")

    def retry(self):
        if not self.can_accelerate or not isinstance(self.surface, RasterFrame):
            return False
        try:
            view = self._gpu_surface()
        except (ImportError, RuntimeError) as exc:
            self.owner._reason = str(exc)
            return False
        self.retrying = True
        self._replace(view, "rhi", self.owner._reason)
        return True

    def recovered(self):
        if self.retrying:
            self.retrying = False
            self.owner._reason = ""
            self.owner.backend_changed.emit("rhi")

    def _restore(self):
        self.owner.on_ui_activated()

    def _suspend(self):
        self.owner.on_ui_deactivated()

    def showEvent(self, event):
        super().showEvent(event)
        if self._sync_density(self.devicePixelRatioF()):
            self.owner._resize_view()
        if self.activity.attach():
            self._restore()

    def hideEvent(self, event):
        activity = getattr(self, "activity", None)
        if activity is not None:
            activity.detach()
            self._suspend()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.surface.setGeometry(self.rect())
        self.overlay.setGeometry(self.rect())
        self.owner._resize_view()

    def _sync_density(self, ratio):
        """原大模式只有物理平移量不变时，视口中心才继续对应同一处素材。"""
        before, self._screen_ratio = self._screen_ratio, ratio
        if before == ratio:
            return False

        def convert(view):
            if view.fit != "native" or not any(view.pan):
                return view
            return replace(view, pan=tuple(value*before/ratio for value in view.pan))

        owner = self.owner
        owner._view = convert(owner.view)
        pair = owner._compare
        if pair and pair.enabled:
            pair.drag = None
            pair.views = tuple(convert(view) for view in pair.views)
        return True

    def event(self, event):
        if event.type() == QEvent.DevicePixelRatioChange and hasattr(self, "overlay"):
            self._sync_density(self.devicePixelRatioF())
            self.owner._resize_view()
        return super().event(event)


class Interaction(QWidget):
    """仅在有效帧和视图版本内派发鼠标动作。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.owner = parent.owner
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_NoSystemBackground)
        bind_text(self, "media.videoArea", "accessibleName")
        self.press = None
        self.point = None
        self._sample_active = False
        self._detail = ""
        self._move = QTimer(self)
        self._move.setSingleShot(True)
        self._move.timeout.connect(self._publish)

    def cancel(self):
        self.press = None
        if self.owner._crop and self.owner._crop.drag:
            self.owner._crop.cancel_drag()
        if self.owner._masks.gesture is not None:
            self.owner._masks.cancel()
        self._move.stop()
        self.point = None
        self.unsetCursor()
        if self.owner._hit or self.owner._layers:
            self.update()

    def event(self, event):
        # 交互层按当前工具分派输入。属性栏不会在视口析构时继续过滤事件。
        kind = event.type()
        cancel = kind in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.Hide, QEvent.FocusOut)
        if cancel or kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseMove,
                              QEvent.MouseButtonRelease, QEvent.Wheel):
            viewer = getattr(self, "owner", None)
            name = getattr(viewer, "_tool", None)
            panel = viewer._crop if name == "crop" else viewer._compare if name == "compare" else None
            if panel is not None and panel.handle_input(self, event):
                event.accept()
                return True
            if cancel and hasattr(self, "_move") and hasattr(viewer, "_masks"):
                self.cancel()
                if viewer._hit is not None:
                    viewer._show_probe(None)
        return super().event(event)

    def mousePressEvent(self, event):
        o = self.owner
        self.press = None
        if event.button() not in (Qt.LeftButton, Qt.MiddleButton) or not o._ready():
            event.ignore()
            return
        point = event.position()
        if event.button() == Qt.LeftButton and o.tool in o._masks.names:
            o._masks.press(point)
            event.accept()
            return
        pan = event.button() == Qt.MiddleButton or o.tool == "pan"
        if not pan and o.map_to_source(point) is None:
            event.ignore()
            return
        self.press = (point, o.view, o._shown, pan, event.button())
        if pan:
            self.setCursor(Qt.ClosedHandCursor)
        event.accept()

    def _drag(self, point):
        if not self.press:
            return False
        start, view, mapping, pan, _ = self.press
        delta = point-start
        if pan:
            offset = view.pan[0]+delta.x(), view.pan[1]+delta.y()
            self.owner._apply_view(replace(view, pan=offset), user=True, panning=True)
            return True
        if delta.manhattanLength() >= QApplication.startDragDistance():
            self.press = None
        return False

    def mouseMoveEvent(self, event):
        if self.owner.tool in self.owner._masks.names and not self.press:
            self.owner._masks.move(event.position())
            return
        if not self._drag(event.position()):
            self.point = event.position()
            if not self._move.isActive():
                self._move.start(16)

    def mouseDoubleClickEvent(self, event):
        if self.owner.tool == "mask" and self.owner._ready():
            self.owner._masks.insert(event.position())
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        o = self.owner
        point = event.position()
        if event.button() == Qt.LeftButton and o._masks.gesture:
            o._masks.release(point)
            return
        if not self.press or event.button() != self.press[-1]:
            return
        panned = self._drag(point)
        record = self.press
        self.press = None
        self.unsetCursor()
        self._move.stop()
        if panned or not record or not o._ready() or record[2] is not o._shown:
            return
        hit = o.map_to_source(point)
        if hit:
            o._confirmed = hit
            o._show_probe(hit)
            _announce(self, self._detail)
            o.pointer_clicked.emit(hit)

    def describe(self, hit):
        """确认后保留坐标。指针悬停、语言更新和撤销旧帧都不触发公告。"""
        if not hit and not self._detail:
            return
        text = tr(self, "media.probeDetail", frame=hit.frame_id,
                  x=hit.pixel[0], y=hit.pixel[1]) if hit else ""
        if text or self.accessibleDescription() == self._detail:
            self.setAccessibleDescription(text)
        self._detail = text

    def _publish(self):
        if self.point is None:
            return
        hit = self.owner.map_to_source(self.point)
        if hit:
            self.owner._show_probe(hit)
            self._sample_active = True
            self.owner.pointer_moved.emit(hit)
        elif self.owner._hit is not None:
            self.owner._show_probe(None)

    def end_sample(self):
        # 点击确认与悬停取样独立，不让一次点击生成多余的移动信号。
        if self._sample_active:
            self._sample_active = False
            self.owner.pointer_moved.emit(None)

    def leaveEvent(self, event):
        self._move.stop()
        self.point = None
        if self.owner._hit is not None:
            self.owner._show_probe(None)
        super().leaveEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if not delta or not self.owner.zoom_at(event.position(), 1.2**max(-6, min(6, delta/120))):
            event.ignore()
            return
        event.accept()

    def paintEvent(self, event):
        o = self.owner
        p = QPainter(self)
        try:
            if message := o._message():
                p.setPen(QColor(T("color.text.primary")))
                p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, message)
                return
            if o._shown and hasattr(o._shown, "pair"):
                if o._compare and o._compare.enabled:
                    o._compare.paint_layer(p, o._shown)
                return
            if o._shown:
                o._masks.paint(p, o._shown)
                for layer in tuple(o._layers):
                    p.save()
                    try:
                        layer(p, o._shown)
                    finally:
                        p.restore()
            if o._hit is not None:
                self._crosshair(p, o._hit)
        finally:
            p.end()

    def _crosshair(self, p, hit):
        x, y = hit.logical
        pos = QPointF(x, y)
        p.setRenderHint(QPainter.Antialiasing)
        ink = QColor(T("color.text.primary"))
        plate = QColor(T("color.bg.elevated"))
        for color, stroke in ((plate, 2), (ink, 1)):
            p.setPen(QPen(color, stroke, Qt.DashLine))
            p.drawLine(QPointF(0, y), QPointF(self.width(), y))
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
            p.setPen(QPen(color, stroke))
            p.drawEllipse(pos, 9, 9)
        text = f"{hit.pixel[0]}  ·  {hit.pixel[1]}"
        gap = T("layout.inline.gap")
        width = p.fontMetrics().horizontalAdvance(text)+2*gap
        height = T("layout.control.h.md")
        rect = QRectF(max(0, min(x+gap*2, self.width()-width)),
                      max(0, min(y-height-gap, self.height()-height)), width, height)
        plate.setAlphaF(0.9)
        p.setPen(Qt.NoPen)
        p.setBrush(plate)
        p.drawRoundedRect(rect, T("radius.sm"), T("radius.sm"))
        p.setPen(ink)
        p.drawText(rect, Qt.AlignCenter, text)
