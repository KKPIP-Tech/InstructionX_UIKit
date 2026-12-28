# -*- coding: utf-8 -*-
"""Chart / Blueprint 的局部 QCanvasPainterWidget RHI 绘制视口。"""

import time

from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtCore import QCoreApplication, QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPaintEvent, QPixmap
from shiboken6 import isValid

from ..i18n import tr
from .._viewport_activity import ViewportActivity
from ..theme import T, ThemeManager
from .axes import GridCoord
from .canvas_components import build_tooltip_scene
from .._canvas_labels import window_labels
from .canvas_static import build_static_scene, static_scene_key
from .canvas_viewport import CanvasLineChartViewport, CanvasLineViewport
from .canvas_visuals import build_component_scene, component_scene_key
from .viewport import _ViewportMixin

__all__ = ["CanvasItemLineChartViewport"]


class _CanvasActivity(ViewportActivity):
    """尺寸稳定时，在同窗合成前更新已有的 RHI 纹理。"""

    def __init__(self, viewport):
        super().__init__(viewport)
        self._dispatching = False
        self.invalidate()

    def invalidate(self):
        self._pending = False
        self._request_size = None
        self._target = None
        self._submitted = False

    def painted(self, view):
        self._pending = False
        self._request_size = None
        self._target = (view.size(), view.devicePixelRatioF())
        self._submitted = False

    def submitted(self):
        self._submitted = self._target is not None

    def request(self, view):
        if self._pending:
            return
        window = self._window_ref() if self._window_ref is not None else None
        if (not self._submitted or not view._prepare_on_paint or self._dispatching
                or window is None or window is not view.window()):
            QCanvasPainterWidget.update(view)
            return
        # 同窗 UpdateRequest 由 Qt 合并，保留普通控件的真实更新区域。
        self._pending = True
        self._request_size = window.size()
        QCoreApplication.postEvent(window, QEvent(QEvent.UpdateRequest), Qt.LowEventPriority.value)

    def _can_dispatch(self, view, window):
        handle = window.windowHandle()
        if (not self._submitted or view._static_scene is None
                or self._target != (view.size(), view.devicePixelRatioF())
                or handle is None or not handle.isExposed() or window.isMinimized()
                or view.nativeParentWidget() is not window or view.testAttribute(Qt.WA_NativeWindow)
                or window.testAttribute(Qt.WA_DontShowOnScreen)
                or not view.testAttribute(Qt.WA_OpaquePaintEvent) or view.rhi() is None):
            return False
        widget = view
        while widget is not None:
            if widget.graphicsEffect() is not None or widget.testAttribute(Qt.WA_WState_InPaintEvent):
                return False
            widget = widget.parentWidget()
        return True

    def eventFilter(self, obj, event):  # noqa: N802
        # 顶层窗口循环回收时，Qt 可能仍在给已清空 Python 属性的过滤器投递事件。
        if (getattr(self, "_pending", False) and event.type() == QEvent.UpdateRequest
                and getattr(self, "_window_ref", None) is not None and obj is self._window_ref()):
            self._pending = False
            view = self.parent()
            if (getattr(view, "_ready", False) and view._view is view and view.isVisible()
                    and getattr(view._chart, "_ui_active", False) and view.updatesEnabled()):
                if self._request_size is not None and obj.size() != self._request_size:
                    # 顶层尺寸已改变，子布局可能还未收到 resizeEvent。让布局
                    # 先更新纹理。每次最多让出一次，连续缩放也能更新固定视口。
                    self.request(view)
                    self._request_size = None
                elif self._can_dispatch(view, obj):
                    # 仅更新 QRhiWidget 已有的离屏目标，Qt 随后执行原有的合成和提交。
                    self._dispatching = True
                    self.invalidate()
                    try:
                        QCoreApplication.sendEvent(view, QPaintEvent(view.rect()))
                    finally:
                        self._dispatching = False
                    # 绘制被外部过滤或目标失效，交还给 Qt 的正常更新流程。
                    if self._target is None and isValid(view) and view._ready:
                        QCanvasPainterWidget.update(view)
                else:
                    QCanvasPainterWidget.update(view)
        return super().eventFilter(obj, event)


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


class _LayerImages:
    """当前窗口画笔持有纹理。本帧仍要用的图像在提交后才可释放。"""

    def __init__(self):
        self.painter = None
        self.images = {}
        self.used = set()

    def reset(self):
        self.painter = None
        self.images.clear()
        self.used.clear()

    def begin(self, painter):
        if self.painter is not painter:
            self.reset()
            self.painter = painter
        for key in tuple(self.images):
            if key not in self.used:
                painter.removeImage(self.images.pop(key))
        self.used.clear()

    def draw(self, painter, texture):
        from PySide6.QtCanvasPainter import QCanvasPainter
        key = texture.image.cacheKey(), texture.smooth
        image = self.images.get(key)
        if image is None:
            image = (painter.addImage(texture.image) if texture.smooth
                     else painter.addImage(texture.image, QCanvasPainter.ImageFlag.Nearest))
            if image.isNull():
                raise RuntimeError("场图纹理创建失败")
            self.images[key] = image
        self.used.add(key)
        painter.drawImage(image, *texture.rect.getRect())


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
    _prepare_on_paint = False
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
        self._layer_images = _LayerImages()
        self._activity = _CanvasActivity(self)
        self._view = self
        self.sync_times = []
        self._sync_dirty = True
        self._waiting_for_frame = False
        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.timeout.connect(self._sync_now)
        # 同窗多图复用 Qt 画笔，避免大批视口各自初始化字体资源。
        self.setSharedPainter(True)
        self._apply_canvas_background()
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

    def _suspend(self):
        self._activity.invalidate()
        self._sync_timer.stop()
        self._waiting_for_frame = False
        self._chart.on_ui_deactivated()

    def _restore(self):
        if not self._ready or not self.isVisible():
            return
        self._view = self
        self._sync_dirty = True
        if not self._chart._ui_active:
            self._chart.on_ui_activated()
        if not self._sync_timer.isActive():
            self._sync_timer.start(0)

    def _apply_canvas_background(self):
        # 图表和蓝图都以底色清空整个目标。不透明时，无需再在视口下铺一层父控件。
        color = QColor(T("color.bg.base"))
        self.setFillColor(color)
        self.setAttribute(Qt.WA_OpaquePaintEvent, color.isValid() and color.alphaF() == 1.0)

    def _on_theme_changed(self, *_args):
        self._activity.invalidate()
        self._apply_canvas_background()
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
        # QRhiWidget 可在 setGeometry 返回前绘制新尺寸，不能在其后重新标脏。
        self._sync_dirty = True
        super().setGeometry(rect)

    def _resize_from_owner(self, rect):
        """已同步绘制新尺寸时直接等待合成，避免额外构建同一帧。"""
        stable = (self._prepare_on_paint and self._activity._submitted
                  and not self._waiting_for_frame and self.size() != rect.size())
        self.setGeometry(rect)
        if (not stable or self._sync_dirty
                or self._activity._target != (rect.size(), self.devicePixelRatioF())):
            self.update()

    def resizeEvent(self, event):  # noqa: N802
        self._activity.invalidate()
        self._sync_dirty = True
        super().resizeEvent(event)

    def graphicsResourcesInvalidated(self):  # noqa: N802
        self._activity.invalidate()
        self._layer_images.reset()
        super().graphicsResourcesInvalidated()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not self._ready:
            return
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):  # noqa: N802
        # Qt 销毁顶层窗口时可能晚于 Python 清理属性才隐藏子视口。
        if not getattr(self, "_ready", False):
            super().hideEvent(event)
            return
        if not event.spontaneous():
            self._activity.detach()
        self._suspend()
        super().hideEvent(event)

    def closeEvent(self, event):  # noqa: N802
        self._closing = True
        self._ready = False
        self._sync_timer.stop()
        self._canvas_renderer._views = ()
        self._canvas_renderer._snapshot_cache.clear()
        self._canvas_renderer._grid_cache.clear()
        self._activity.invalidate()
        self._activity.detach()
        self._view = None
        for model in self._line_views:
            model.close()
        super().closeEvent(event)

    def _emit_frames(self):
        if self._view is None:
            return
        self._activity.submitted()
        self._waiting_for_frame = False
        if self.isVisible() and self._chart._ui_active:
            animation = getattr(self._chart, "anim", None)
            animating = animation is not None and animation.is_running()
            # 同窗其他控件也能触发提交。已有待处理的同步必须保留排队位置。
            if ((self._sync_dirty or self._continuous_sync or animating)
                    and not self._sync_timer.isActive()):
                self._sync_timer.start(0)
            self.frameSwapped.emit()

    def paint(self, painter):
        if not self._ready or self._view is None:
            return
        self._canvas_renderer.synchronizeData(self)
        if not self.hasSharedPainter():
            self._draw_canvas(painter)
            self._activity.painted(self)
            return
        # 共享资源随窗口持有。画笔切换后不能向新设备传入旧纹理句柄。
        cache = window_labels(self, painter)
        previous = getattr(painter, "_uikit_labels", None)
        painter._uikit_labels = cache
        try:
            self._draw_canvas(painter)
            self._activity.painted(self)
        finally:
            painter._uikit_labels = previous

    def _draw_canvas(self, painter):
        images = self._layer_images
        images.begin(painter)
        previous = getattr(painter, "_chart_images", None)
        painter._chart_images = images
        try:
            self._canvas_renderer.paint(painter)
        finally:
            painter._chart_images = previous
        # 蓝图也复用这条绘制路径，只有完成图表场景准备后才有配置版本。
        # 命令计时不含图形设备执行及窗口合成。
        if self._prepared_version is not None:
            self._draw_times["commands"] = (self._prepared_version, self.paint_times[-1])

    def update(self, *_args):
        """连续写入或指针移动复用首次排队的同步，执行时读取最新内容。"""
        if not self._ready:
            return
        first = not self._sync_dirty
        self._sync_dirty = True
        if not self._chart._ui_active or not self.isVisible():
            return
        if first and self._prepare_on_paint:
            # 同窗进度条等控件可能在零时定时器前触发合成。提前标脏，
            # 只有能在绘制前同步场景的视口才可加入本次绘制。
            self._activity.request(self)
        if not self._waiting_for_frame and not self._sync_timer.isActive():
            self._sync_timer.start(0)

    def _sync_series_model(self, model):
        renderer = model._renderer
        model._visible = renderer.visible
        model._plot = QRectF(model._coord.plot) if isinstance(model._coord, GridCoord) else None
        model._anim_t = self._chart.anim.t
        geometry = renderer._gpu_geometry
        if geometry is not None:
            if model._screen_geometry is not geometry:
                model.set_arrays(geometry)
            return
        # 与软件视口共用旧数据配对、断点和插值。完成帧恢复原始点列，
        # 避免继续持有中间帧，也不为静止或流式折线重复构造路径。
        points = renderer._animated_points(model._anim_t)
        if model._source_points is not points:
            model.set_paths(points)

    def _sync_now(self):
        self._sync_chart_scene(painting=False)

    def _sync_chart_scene(self, *, painting):
        """定时器和 Qt 已要求的绘制共用一次准备，后者无需再申请下一帧。"""
        # 父图已显示而子视口尚未收到 showEvent 时，Qt 也会请求首帧。
        # 仅在真实绘制调用中以父图可见性为准，定时器仍须等视口显示。
        visible = self._chart.isVisible() if painting else self.isVisible()
        active = self._chart._ui_active
        if not visible or self._view is None or (not active and not painting):
            return
        self._sync_timer.stop()
        self._sync_dirty = False
        self._waiting_for_frame = active
        started = time.perf_counter()
        try:
            self._prepare_chart_scene()
        except NotImplementedError as exc:
            if painting:
                # 退出 Qt 绘制栈后再由常规同步替换视口，避免在这里销毁自身。
                self._waiting_for_frame = False
                self._sync_dirty = True
                if active:
                    self._sync_timer.start(0)
                return
            self._fallback_to_rhi(exc)
            return
        if not painting:
            self._activity.request(self)
        self.sync_times.append((time.perf_counter() - started) * 1000)
        del self.sync_times[:-120]

    def _prepare_chart_scene(self):
        """在 GUI 线程准备当前尺寸的绘制数据，不发起重绘或替换视口。"""
        started = time.perf_counter()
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
        self._draw_times["prepare"] = (self._prepared_version, (time.perf_counter() - started) * 1000)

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
            chart._backend_fallback_reason += tr(chart, "chart.snapshot_failed", error=exc)
            viewport = _RasterViewport(chart)
        self._replace_viewport(viewport)

    def _fallback_to_raster(self):
        """没有可用的 QRhi 时直接使用软件视口，保留图表和流式会话。"""
        chart = self._chart
        if not self._ready or chart._viewport is not self:
            return
        from .viewport import _RasterViewport
        chart._backend_fallback_reason = tr(chart, "chart.no_rhi")
        chart.invalidate_all_caches()
        self._replace_viewport(_RasterViewport(chart))

    def _replace_viewport(self, viewport):
        chart = self._chart
        focused = self.hasFocus()
        chart._viewport = viewport
        if chart._keyboard:
            chart._keyboard.attach(viewport)
        self.close()
        self.deleteLater()
        viewport.setGeometry(chart.rect())
        viewport.show()
        viewport.raise_()
        if focused:
            (chart if chart._keyboard else viewport).setFocus(Qt.OtherFocusReason)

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
