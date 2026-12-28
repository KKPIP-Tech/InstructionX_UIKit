# -*- coding: utf-8 -*-
"""地图系列与支持全部既有系列的共享 Scene Graph 视口。"""

from PySide6.QtCanvasPainter import QCanvasPainter
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor

from ..theme import T
from ._utils import ON_FILL_WHITE
from .axes import chart_font
from .canvas_hierarchy import _CanvasHierarchyView, _stroke
from .canvas_network import CanvasNetworkChartViewport
from .canvas_paths import line_path
from .canvas_static import _text
from .components import MapSeriesRenderer
from .extensions import direct

__all__ = ["CanvasMapView", "CanvasComponentsChartViewport"]


class _CanvasLayer(_CanvasHierarchyView):
    """使用已裁剪的扩展几何，渲染线程不读取可变的宿主记录。"""

    def _sync_key(self, renderer):
        return (renderer._geometry_version, renderer._stream_revision,
                renderer.chart.anim.t, renderer.chart._opt_version)

    def set_geometry(self, renderer, anim_t):
        self._reset(renderer, anim_t)
        self._scene = renderer.geometry(anim_t).canvas()
        if getattr(renderer,"components",0) in (1,2):
            self._scene.field_planes = tuple(c[1] for c in self._scene.commands if c[0]=="field_plane")
        self._signature = self._sync_key(renderer)


class _CanvasStyled(_CanvasHierarchyView):
    """旧渲染器仍负责布局、索引和事件，两条绘制路径读同一组已布局记录。"""

    def _sync_key(self, r):
        return (r.chart._opt_version,r._stream_revision,r.chart.anim.t,
                id(getattr(r,"_cells",None)),id(getattr(r,"_polys",None)),
                id(getattr(r,"_bars",None)),id(getattr(r,"_dots",None)),getattr(r,"_phase",None),
                id(getattr(r,"_points",None)),id(getattr(r,"_segments",None)),id(getattr(r,"_items",None)),
                r.chart._label_revision,r.color().getRgb())

    def set_geometry(self,renderer,anim_t):
        from .cartesian_style import geometry
        self._reset(renderer,anim_t)
        self._scene = geometry(renderer,anim_t).canvas()
        self._signature = self._sync_key(renderer)


class CanvasMapView(_CanvasHierarchyView):
    def _sync_key(self, renderer):
        visual_maps = tuple(repr(getattr(component, "opt", None))
                            for component in renderer.chart.components
                            if callable(getattr(component, "map_color", None)))
        return super()._sync_key(renderer) + (
            id(renderer._polys), repr(renderer._rect),
            repr(renderer.chart._option_ref().get("geo")), visual_maps)

    def set_geometry(self, renderer, anim_t):
        self._reset(renderer, anim_t)
        self._area = QRectF(renderer._rect)
        self._source_polys = renderer._polys
        commands = []
        values = renderer._value_map()
        numeric = [value for value in values.values() if value is not None]
        vmin = min(numeric) if numeric else 0.0
        vmax = max(numeric) if numeric else 1.0
        visual_map = next((component for component in renderer.chart.components
                           if callable(getattr(component, "map_color", None))), None)
        font = chart_font(T("font.xs"))
        for name, polygon in renderer._polys:
            points = [polygon[index] for index in range(len(polygon))]
            path = line_path(points + [points[0]])
            color = renderer._fill_color(name, values, vmin, vmax, visual_map)
            self._areas.append((path, QColor(color)))
            self._outlines.append((path, QColor(T("color.border.strong")), 1.0))
            commands.append(("fill", path, QColor(color)))
            _stroke(commands, path, QColor(T("color.border.strong")))
            center = polygon.boundingRect().center()
            text_color = QColor(ON_FILL_WHITE) if color.lightness() < 130 \
                else QColor(T("color.text.primary"))
            _text(commands, name, QRectF(center.x() - 40, center.y() - 8, 80, 16),
                  font, text_color, QCanvasPainter.TextAlign.Center,
                  QCanvasPainter.TextBaseline.Middle)
        self._finish(renderer, commands)


class CanvasComponentsChartViewport(CanvasNetworkChartViewport):
    """支持地图及全部既有系列的共享 Scene Graph 视口。"""

    _prepare_on_paint = True

    def __init__(self,chart,parent=None):
        from .field_rhi import FieldPasses
        self.field_passes = FieldPasses()
        super().__init__(chart,parent)
        self.destroyed.connect(self.field_passes.clear)

    def render(self, *args, **kwargs):
        from PySide6.QtGui import QRhiCommandBuffer
        if args and isinstance(args[0],QRhiCommandBuffer) and self._ready:
            frames = {}
            for model in self._line_views:
                if isinstance(model,_CanvasLayer) and model._visible and model._scene is not None:
                    for plane in getattr(model._scene,"field_planes",()):
                        frames[plane.key] = plane
            if frames or self.field_passes.layers:
                self.field_passes.prepare(self.rhi(),args[0],frames)
        super().render(*args,**kwargs)

    def graphicsResourcesInvalidated(self):  # noqa: N802
        self.field_passes.clear()
        super().graphicsResourcesInvalidated()

    def releaseResources(self):  # noqa: N802
        self.field_passes.clear()
        super().releaseResources()

    def _draw_canvas(self,painter):
        previous = getattr(painter,"_chart_fields",None)
        painter._chart_fields = self.field_passes
        try:
            super()._draw_canvas(painter)
        finally:
            painter._chart_fields = previous

    def paintEvent(self, event):  # noqa: N802
        # 流式入图不改变 option 版本，常规同步和真正开画之间也可能有新数据。
        # 换肤后恢复的第一次绘制可能早于页面激活，先保证场景和尺寸有效。
        if (self._ready and self._view is not None
                and ((self._sync_dirty and self._chart._ui_active) or self._static_scene is None
                     or self._prepared_size != self._chart.size()
                     or self._prepared_version != self._chart._opt_version)):
            self._sync_chart_scene(painting=True)
        super().paintEvent(event)

    @staticmethod
    def _line_models(renderers):
        existing = [renderer for renderer in renderers
                    if type(renderer) is not MapSeriesRenderer and not direct(renderer)]
        CanvasNetworkChartViewport._line_models(existing)
        return list(renderers)

    def _model_for(self, renderer, coord):
        if direct(renderer):
            return _CanvasLayer(renderer, coord)
        if renderer.chart._option.get("chartStyle"):
            from .cartesian_style import enabled
            if enabled(renderer):
                return _CanvasStyled(renderer,coord)
        if type(renderer) is MapSeriesRenderer:
            return CanvasMapView(renderer, coord)
        return super()._model_for(renderer, coord)
