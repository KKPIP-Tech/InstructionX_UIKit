# -*- coding: utf-8 -*-
"""Chart / Blueprint 的局部 QCanvasPainterWidget RHI 绘制视口。"""

import time
import weakref

from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPixmap

from ..theme import T, ThemeManager
from .axes import GridCoord
from .canvas_components import build_tooltip_scene
from .canvas_static import build_static_scene, static_scene_key
from .canvas_viewport import CanvasLineChartViewport, CanvasLineViewport
from .canvas_visuals import build_component_scene, component_scene_key
from .viewport import _ViewportMixin

__all__ = ["CanvasItemLineChartViewport"]


class _CanvasPaintModel:
    _draw = CanvasLineViewport._draw
    _draw_symbols = CanvasLineViewport._draw_symbols

    def __init__(self, model):
        self._coord = None
        self._last_symbol_count = 0
        self._draw = getattr(type(model), "_draw").__get__(self, _CanvasPaintModel)
        self._sources = {}
        self._update_from(model, initial=True)

    def _update_from(self, model, *, initial=False):
        """从拥有者模型同步不可变绘制快照。

        Canvas 模型在布局或流式更新时会替换自己的几何列表。只在这些
        拥有者对象确实替换后才复制 tuple，避免每次 paint 都重复遍历同一
        组路径，同时保留绘制线程只读快照的生命周期边界。
        """
        def copy_sequence(name, value):
            if initial or self._sources.get(name) is not value:
                setattr(self, name, tuple(value))
                self._sources[name] = value

        plot = model._plot
        if initial or self._plot != plot:
            self._plot = QRectF(plot) if plot is not None else None

        copy_sequence("_points", model._points)
        geometry = model._screen_geometry
        if initial or self._sources.get("_screen_geometry") is not geometry:
            self._screen_geometry = geometry
            self._sources["_screen_geometry"] = geometry
        copy_sequence("_paths", model._paths)
        copy_sequence("_areas", model._areas)
        copy_sequence("_outlines", getattr(model, "_outlines", ()))
        copy_sequence("_ripples", getattr(model, "_ripples", ()))
        copy_sequence("_dashes", model._dashes)
        copy_sequence("_label_commands", getattr(model, "_label_commands", ()))

        color = model._color
        if initial or self._color != color:
            self._color = QColor(color)
        symbol_fill = model._symbol_fill
        if initial or self._symbol_fill != symbol_fill:
            self._symbol_fill = QColor(symbol_fill)
        background = getattr(model, "_background", None)
        if initial or self._background != background:
            self._background = QRectF(background) if background is not None else None
        background_color = getattr(model, "_background_color", color)
        if initial or self._background_color != background_color:
            self._background_color = QColor(background_color)

        self._symbol_setting = model._symbol_setting
        self._symbol_size = model._symbol_size
        self._line_width = model._line_width
        self._anim_t = model._anim_t
        self._scene = getattr(model, "_scene", None)
        self._visible = model._visible


class _CanvasItemRenderer:
    def __init__(self):
        self._views = ()
        self._snapshot_cache = {}
        self._static_scene = None
        self._component_scene = None
        self._overlay_scene = None
        self._grid_cache = {}
        self.symbol_counts = ()
        self.paint_times = []

    def synchronizeData(self, item):  # noqa: N802
        views = []
        active_ids = set()
        for model in item._line_views:
            key = id(model)
            active_ids.add(key)
            cached = self._snapshot_cache.get(key)
            if cached is None or cached[0] is not model:
                snapshot = _CanvasPaintModel(model)
                self._snapshot_cache[key] = (model, snapshot)
            else:
                snapshot = cached[1]
                snapshot._update_from(model)
            views.append(snapshot)
        for key in tuple(self._snapshot_cache):
            if key not in active_ids:
                del self._snapshot_cache[key]
        self._views = tuple(views)
        self._static_scene = item._static_scene
        self._component_scene = getattr(item, "_component_scene", None)
        self._overlay_scene = item._overlay_scene
        if self._static_scene is not None:
            self._static_scene.grid_renderer = self

    def grid_pattern(self, rect, path, ox, oy, step, color, painter):
        """以有界 path group 复用点阵几何，不生成纹理。"""
        key = (step, color.rgba())
        geometry = (rect.width(), rect.height())
        cached = self._grid_cache.get(key)
        if cached is not None and cached[1:] == geometry:
            group = cached[0]
        else:
            if cached is not None:
                group = cached[0]
                painter.removePathGroup(group)
            elif len(self._grid_cache) >= 8:
                oldest = self._grid_cache.pop(next(iter(self._grid_cache)))
                group = oldest[0]
                painter.removePathGroup(group)
            else:
                group = len(self._grid_cache) + 1
            self._grid_cache[key] = (group, *geometry)
        painter.save()
        try:
            painter.translate(ox, oy)
            painter.setFillStyle(color)
            painter.fill(path, group)
        finally:
            painter.restore()

    def paint(self, painter):
        started = time.perf_counter()
        if self._static_scene is not None:
            self._static_scene.draw(painter)
        for model in self._views:
            model._draw(painter, scale=1.0)
        if self._component_scene is not None:
            self._component_scene.draw(painter)
        if self._overlay_scene is not None:
            self._overlay_scene.draw(painter)
        self.symbol_counts = tuple(model._last_symbol_count for model in self._views)
        self.paint_times.append((time.perf_counter() - started) * 1000)
        del self.paint_times[:-120]


class CanvasItemLineChartViewport(_ViewportMixin, QCanvasPainterWidget):
    """保持既有 QWidget 公共接口的局部 RHI 视口。"""

    _continuous_sync = False
    supports_direct_resize = True

    frameSwapped = Signal()

    def __init__(self, chart, parent=None):
        super().__init__(parent)
        self._init_viewport(chart)
        self._ready = True
        self._renderer = None
        self._renderer_ids = ()
        self._line_views = []
        self._static_scene = None
        self._prepared_size = None
        self._prepared_version = None
        self._component_scene = None
        self._overlay_scene = None
        self._tooltip_scene = None
        self._canvas_renderer = _CanvasItemRenderer()
        self._window_ref = None
        self._view = self
        self.sync_times = []
        self._sync_dirty = True
        self._waiting_for_frame = False
        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.timeout.connect(self._sync_now)
        self.setSharedPainter(True)
        self.setFillColor(QColor(T("color.bg.base")))
        self.frameSubmitted.connect(self._emit_frames)
        ThemeManager.instance().theme_changed.connect(self._on_theme_changed)
        self.destroyed.connect(self._disconnect_theme)
        self.setGeometry(chart.rect())

    layout_line = CanvasLineChartViewport.layout_line
    _line_models = staticmethod(CanvasLineChartViewport._line_models)

    def _model_for(self, renderer, coord):
        model = CanvasLineViewport(renderer, coord, self)
        # 此处只复用折线几何，实际绘制由外层视口完成。父级首次显示时
        # Qt 会连带显示未显式隐藏的子控件，不能让它多叠一层小画布。
        model.hide()
        return model

    def _sync_structure(self):
        current = self._line_models(self._chart.series_renderers)
        if tuple(current) == self._renderer_ids:
            return
        for model in self._line_views:
            model.close()
            model.deleteLater()
        self._line_views = [self._model_for(renderer, self._chart.coord_for(renderer.opt))
                            for renderer in current]
        self._renderer_ids = tuple(current)
        self._renderer = current[0] if current else None

    @property
    def paint_times(self):
        return self._canvas_renderer.paint_times

    def symbol_count(self, index):
        counts = self._canvas_renderer.symbol_counts
        return counts[index] if index < len(counts) else 0

    def _attach(self):
        if not self._ready:
            return
        self._view = self
        window = self.window()
        previous = self._window_ref() if self._window_ref is not None else None
        if previous is not window:
            if previous is not None:
                try:
                    previous.removeEventFilter(self)
                except RuntimeError:
                    pass
            self._window_ref = weakref.ref(window)
            window.installEventFilter(self)
        self._sync_dirty = True
        self._sync_timer.start(0)

    def _detach(self):
        self._view = None
        window = self._window_ref() if self._window_ref is not None else None
        if window is not None:
            try:
                window.removeEventFilter(self)
            except RuntimeError:
                pass
        self._window_ref = None

    def _suspend(self):
        self._sync_timer.stop()
        self._chart.on_ui_deactivated()

    def _restore(self):
        if not self.isVisible() or not self._ready:
            return
        self._attach()
        self._chart.on_ui_activated()
        self._sync_timer.start(0)

    def eventFilter(self, obj, event):  # noqa: N802
        window = self._window_ref() if self._window_ref is not None else None
        if obj is window and event.type() == QEvent.Type.WindowStateChange:
            if window.windowState() & Qt.WindowMinimized:
                self._suspend()
            else:
                QTimer.singleShot(0, self, self._restore)
        return super().eventFilter(obj, event)

    def _on_theme_changed(self, *_args):
        self.setFillColor(QColor(T("color.bg.base")))
        self._static_scene = None
        self._component_scene = None
        self._overlay_scene = None
        self.update()

    def _disconnect_theme(self, *_args):
        try:
            ThemeManager.instance().theme_changed.disconnect(self._on_theme_changed)
        except (RuntimeError, TypeError):
            pass

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._sync_dirty = True

    def resizeEvent(self, event):  # noqa: N802
        self._sync_dirty = True
        super().resizeEvent(event)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not self._ready:
            return
        self._attach()
        self._chart.on_ui_activated()
        self._sync_timer.start(0)

    def hideEvent(self, event):  # noqa: N802
        if not self._ready:
            super().hideEvent(event)
            return
        self._sync_timer.stop()
        self._chart.on_ui_deactivated()
        super().hideEvent(event)

    def closeEvent(self, event):  # noqa: N802
        self._closing = True
        self._ready = False
        self._sync_timer.stop()
        self._canvas_renderer._views = ()
        self._canvas_renderer._snapshot_cache.clear()
        self._canvas_renderer._grid_cache.clear()
        self._detach()
        for model in self._line_views:
            model.close()
        super().closeEvent(event)

    def _emit_frames(self):
        if self._view is None:
            return
        self._waiting_for_frame = False
        if self.isVisible() and self._chart._ui_active:
            animation = getattr(self._chart, "anim", None)
            animating = animation is not None and animation.is_running()
            if self._sync_dirty or self._continuous_sync or animating:
                self._sync_timer.start(0)
            self.frameSwapped.emit()

    def paint(self, painter):
        if not self._ready or self._view is None:
            return
        self._canvas_renderer.synchronizeData(self)
        self._canvas_renderer.paint(painter)

    def update(self, *_args):
        if not self._ready:
            return
        self._sync_dirty = True
        if self._chart._ui_active and self.isVisible() and not self._waiting_for_frame:
            self._sync_timer.start(0)

    def _sync_series_model(self, model):
        model._visible = model._renderer.visible
        model._plot = QRectF(model._coord.plot) if isinstance(model._coord, GridCoord) else None
        geometry = model._renderer._gpu_geometry
        if geometry is not None:
            if model._screen_geometry is not geometry:
                model.set_arrays(geometry)
        elif model._source_points is not model._renderer._points:
            model.set_paths(model._renderer._points)

    def _sync_now(self):
        if not self._chart._ui_active or not self.isVisible() or self._view is None:
            return
        self._sync_timer.stop()
        self._sync_dirty = False
        self._waiting_for_frame = True
        started = time.perf_counter()
        try:
            self._prepare_chart_scene()
        except NotImplementedError as exc:
            self._fallback_to_rhi(exc)
            return
        super().update()
        self.sync_times.append((time.perf_counter() - started) * 1000)
        del self.sync_times[:-120]

    def _prepare_chart_scene(self):
        """在 GUI 线程准备当前尺寸的绘制数据，不发起重绘或替换视口。"""
        self._sync_structure()
        component_scene_key(self._chart)
        self._chart._layout_all()
        for model in self._line_views:
            self._sync_series_model(model)
        if self._static_scene is None or self._static_scene.key != static_scene_key(self._chart):
            self._static_scene = build_static_scene(self._chart)
        if self._component_scene is None \
                or self._component_scene.key != component_scene_key(self._chart):
            self._component_scene = build_component_scene(self._chart)
        tooltip_scene = build_tooltip_scene(self._chart)
        if tooltip_scene is None:
            self._tooltip_scene = None
        elif self._tooltip_scene is None or self._tooltip_scene.key != tooltip_scene.key:
            self._tooltip_scene = tooltip_scene
        self._overlay_scene = self._tooltip_scene
        self._prepared_size = self._chart.size()
        self._prepared_version = self._chart._opt_version

    def _fallback_to_rhi(self, reason):
        chart = self._chart
        if not self._ready or chart._viewport is not self:
            return
        chart._backend_fallback_reason = str(reason)
        try:
            from .rhi_viewport import create_rhi_viewport
            viewport = create_rhi_viewport(chart)
        except Exception as exc:
            from .viewport import _RasterViewport
            chart._backend_fallback_reason += f"。RHI 快照视口初始化失败，使用软件绘制：{exc}"
            viewport = _RasterViewport(chart)
        self._replace_viewport(viewport)

    def _fallback_to_raster(self):
        """没有可用的 QRhi 时直接使用软件视口，保留图表和流式会话。"""
        chart = self._chart
        if not self._ready or chart._viewport is not self:
            return
        from .viewport import _RasterViewport
        chart._backend_fallback_reason = "Canvas 无可用 QRhi，使用软件绘制"
        chart.invalidate_all_caches()
        self._replace_viewport(_RasterViewport(chart))

    def _replace_viewport(self, viewport):
        chart = self._chart
        focused = self.hasFocus()
        chart._viewport = viewport
        self.close()
        self.deleteLater()
        viewport.setGeometry(chart.rect())
        viewport.show()
        viewport.raise_()
        if focused:
            viewport.setFocus(Qt.OtherFocusReason)

    def mean_sync_ms(self, window=60):
        samples = self.sync_times[-window:]
        return sum(samples) / len(samples) if samples else 0.0

    def rhi_api(self):
        return getattr(self.api(), "name", str(self.api()))

    def active_backend(self):
        return "canvas-widget"

    @staticmethod
    def _capture_widget(widget):
        from PySide6.QtWidgets import QWidget
        return QWidget.grab(widget).toImage().convertToFormat(
            QImage.Format_ARGB32_Premultiplied)

    def grab_canvas(self, callback):
        if self._view is None or not self.isVisible():
            QTimer.singleShot(0, self, lambda: callback(QImage()))
            return
        self._sync_now()
        QTimer.singleShot(0, self, lambda: callback(
            self._capture_widget(self) if self._ready and self.isVisible() else QImage()))

    def _grab_sync(self):
        if self._view is None or not self.isVisible():
            return QImage()
        self._sync_now()
        return self._capture_widget(self)

    def grab(self):
        if self._view is None:
            return super().grab()
        return QPixmap.fromImage(self._grab_sync())

    def grabFramebuffer(self):  # noqa: N802
        return self._grab_sync()
