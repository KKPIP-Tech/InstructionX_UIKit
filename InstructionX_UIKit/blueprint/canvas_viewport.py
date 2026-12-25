# -*- coding: utf-8 -*-
"""BlueprintCanvas 的直接 QCanvasPainterWidget RHI 视口。"""

import math
import time

from PySide6.QtCanvasPainter import QCanvasPainter, QCanvasPath
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QTransform

from ..i18n import tr
from ..charts.canvas_item_viewport import CanvasItemLineChartViewport
from ..charts.canvas_static import CanvasStaticScene
from .canvas_scene import (
    _DragNodeScene,
    _EDGE_GROUP_IDS,
    _PanNodeScene,
    _RestNodeScene,
    _local_commands,
    _overlay_scene,
    _prepare_edge_batches,
    blueprint_flow_key,
    blueprint_scene_key,
    build_blueprint_flow,
    build_blueprint_scenes,
)
from .viewport import _ViewportMixin

__all__ = ["CanvasBlueprintViewport"]


class _EdgeGroup:
    """在当前缩放下缓存连线矢量。只让画笔的路径组处理平移。"""

    def __init__(self, path, zoom, number):
        self.source = path
        self.zoom = zoom
        self.number = number
        self.scaled = QCanvasPath()
        self.scaled.addPath(path, QTransform.fromScale(zoom, zoom))

    def draw(self, painter, width):
        transform = painter.getTransform()
        painter.save()
        try:
            # 路径组对缩放后的细线抗锯齿与普通描边不同。路径和线宽都
            # 先换算为视图坐标，保留原始小数偏移，避免线条变粗或变淡。
            painter.resetTransform()
            painter.translate(transform.dx(), transform.dy())
            painter.setLineWidth(width * self.zoom)
            painter.stroke(self.scaled, self.number)
        finally:
            painter.restore()


class _FlowView:
    def __init__(self, scene):
        self._scene = scene
        self._renderer = None
        self._coord = None
        self._plot = None
        self._points = ()
        self._screen_geometry = None
        self._paths = ()
        self._areas = ()
        self._outlines = ()
        self._ripples = ()
        self._dashes = ()
        self._color = QColor(Qt.transparent)
        self._symbol_fill = QColor(Qt.transparent)
        self._symbol_setting = False
        self._symbol_size = 6.0
        self._line_width = 2.0
        self._anim_t = 1.0
        self._visible = True

    def _draw(self, painter, scale=None):
        if self._visible:
            self._scene.draw(painter)

    def close(self):
        pass

    def deleteLater(self):  # noqa: N802
        pass


class CanvasBlueprintViewport(CanvasItemLineChartViewport):
    supports_node_proxy = True
    _prepare_on_paint = True
    _prepare_node_commands = staticmethod(_local_commands)
    # 直接 Canvas 绘制节点框和引脚，嵌入的 QWidget 保留原生合成与输入。
    live_node_children = True

    def __init__(self, canvas, parent=None):
        super().__init__(canvas, parent)
        # 独立持有蓝图画笔与网格路径组，防止切页后缺少中文引脚字形。
        self.setSharedPainter(False)
        self._scene_key = None
        self._flow_key = None
        self._selection_synced = False
        self._reveal_pending = False
        self._direct_drag = None
        self._edge_groups = {}
        self._reset_drag_layer()

    def _reset_drag_layer(self):
        self._settling = ()
        self._release_on_submit = False
        self._drag_canvas = None
        self._drag_image = None
        self._drag_source = None
        self._drag_size = None
        self._drag_pieces = None

    def graphicsResourcesInvalidated(self):  # noqa: N802
        # Qt 已销毁原画笔管理的图形资源，禁止向新画笔传入旧句柄。
        self._reset_drag_layer()
        self._direct_drag = None
        self._edge_groups.clear()
        self._canvas_renderer._grid_cache.clear()
        super().graphicsResourcesInvalidated()

    def _release_drag_layer(self, painter):
        if self._drag_image is not None:
            painter.removeImage(self._drag_image)
        if self._drag_canvas is not None:
            painter.destroyCanvas(self._drag_canvas)
        self._reset_drag_layer()

    def _prepare_edge_groups(self, painter):
        """仅在画笔有效期间增删路径组，不将旧句柄带入设备重建后的画笔。"""
        scene = self._static_scene
        paths = getattr(scene, "edge_paths", ())
        if not paths and not self._edge_groups:
            return
        keep = {id(path): path for path in paths}
        zoom = scene.key[1].view[2] if paths else None
        groups = self._edge_groups
        for key, group in tuple(groups.items()):
            if keep.get(key) is not group.source or group.zoom != zoom:
                painter.removePathGroup(group.number)
                del groups[key]
        if keep:
            available = set(_EDGE_GROUP_IDS) - {group.number for group in groups.values()}
            for key, path in keep.items():
                if key not in groups:
                    groups[key] = _EdgeGroup(path, zoom, available.pop())
        if scene is not None:
            scene.stroke_groups = groups or None

    def prePaint(self, painter):  # noqa: N802
        """静止、拖动、平移和框选共用至多一张原生分辨率透明节点层。"""
        self._prepare_edge_groups(painter)
        scene = self._component_scene
        rest = isinstance(scene, _RestNodeScene)
        if not rest and not isinstance(scene, _DragNodeScene):
            if self._canvas._drag is None:
                self._direct_drag = None
            if self._drag_canvas is not None:
                self._release_drag_layer(painter)
            return
        scene.image = None
        scene.pieces = None
        if rest:
            scene.foreground = None
        gesture = scene if rest else self._canvas._drag
        if gesture is None and self._canvas._band is not None:
            # 框选起点在整个手势内保持同一对象，终点逐帧更新。
            gesture = self._canvas._band[0]
        size = self.renderTarget().pixelSize()
        ratio = self.devicePixelRatioF()
        target = QRectF(self.rect())
        shift = QPointF()
        if isinstance(scene, _PanNodeScene):
            if not (self._canvas._panning or self._canvas._rpan):
                return
            if self.size().isEmpty() or size.isEmpty():
                return
            gesture = self._canvas._pan_start
            # 预取区的边距取整到物理像素，绘制密度仍取当前帧实际目标尺寸。
            sx, sy = size.width() / self.width(), size.height() / self.height()
            dx, dy = scene.delta.x() * sx, scene.delta.y() * sy
            if abs(dx - round(dx)) > 1e-6 or abs(dy - round(dy)) > 1e-6:
                # 半像素平移会二次采样文字，直接按该帧的位置绘制。
                return
            x, y = math.ceil(scene.margin * sx), math.ceil(scene.margin * sy)
            shift = QPointF(x / sx, y / sy)
            target = target.adjusted(-shift.x(), -shift.y(), shift.x(), shift.y())
            target.translate(scene.delta)
            size = size + QSize(2 * x, 2 * y)
        geometry = (size, ratio, self.sampleCount())
        if rest and self._direct_drag is not scene:
            self._direct_drag = None
        # 平移有预取边距，不能把静止层的正常换尺寸当成手势中途调整窗口。
        if ((rest or isinstance(self._drag_source, _RestNodeScene))
                and self._drag_size is not None and self._drag_size != geometry):
            self._release_drag_layer(painter)
        if gesture is None:
            # 松手帧只能沿用已就绪、静止节点和尺寸均匹配的透明层。
            # 主题、布局或目标失效时仍由场景完整重放所有节点。
            if (self._drag_source is scene.background and self._drag_size == geometry
                    and scene.view_size == self.size()):
                scene.image = self._drag_image
                scene.destination = QRectF(self.rect())
                scene.pieces = self._drag_pieces
            return
        if self._direct_drag is gesture:
            return
        # 同一手势中调整窗口时，Qt 可能先更新目标纹理再同步场景。
        # 该手势剩余帧直接执行完整命令，避免沿用旧尺寸或反复切换目标。
        if ((self._drag_size is not None and self._drag_size != geometry)
                or scene.view_size != self.size()):
            self._direct_drag = gesture
            self._release_drag_layer(painter)
            return
        if self._drag_canvas is None:
            # 超过单层显存边界或设备分配失败时，用相同命令直接绘制。
            if (self.size().isEmpty() or size.isEmpty()
                    or size.width() * size.height() > 4096 * 2304):
                self._direct_drag = gesture
                return
            layer = painter.createCanvas(size, self.sampleCount())
            if layer.isNull():
                self._direct_drag = gesture
                return
            layer.setFillColor(QColor(Qt.transparent))
            self._drag_canvas = layer
            self._drag_size = geometry
        source = scene if rest else scene.background
        if (rest and self._drag_source is not scene and self._drag_image is not None
                and isinstance(self._drag_source, _RestNodeScene)
                and scene.reuse_selection(self._drag_source, size)):
            # 透明层本身没有写入选中描边，继续以原内容判断后续拖动能否复用。
            scene.image = self._drag_image
            scene.destination = target
            return
        if (not rest and isinstance(self._drag_source, _RestNodeScene)
                and self._drag_image is not None and not isinstance(scene, _PanNodeScene)):
            # 按下后立即移动时，合成旧层中不含原节点的至多四块矩形，
            # 新位置仍用前景矢量绘制。同一份静止命令只检查一次。
            pieces = self._drag_source.without_node(source.drag_state, size)
            if pieces is not None:
                self._drag_pieces = pieces
                self._drag_source = source
        if self._drag_source is not source:
            self._drag_pieces = None
            self.beginCanvasPainting(self._drag_canvas)
            try:
                # 离屏目标以物理像素为单位，最终按 1:1 合成，保留小数 DPR。
                commands = (("scale", size.width() / target.width(),
                             size.height() / target.height()), ("translate", shift),
                            *source.commands)
                CanvasStaticScene(commands, None).draw(painter)
            finally:
                self.endCanvasPainting()
            self._drag_source = source
        if self._drag_image is None:
            image = painter.addImage(self._drag_canvas, QCanvasPainter.ImageFlag.Premultiplied)
            if image.isNull():
                self._direct_drag = gesture
                self._release_drag_layer(painter)
                return
            self._drag_image = image
        scene.image = self._drag_image
        scene.destination = target
        if not rest:
            scene.pieces = self._drag_pieces

    def _init_viewport(self, canvas):
        _ViewportMixin._init_viewport(self, canvas)
        self._chart = canvas

    def _prepare_edge_batches(self, batch_size):
        return _prepare_edge_batches(self, batch_size)

    def _fallback_to_raster(self):
        """设备不可用后迁移现有节点，保留调用方创建的控件及其输入状态。"""
        canvas = self._canvas
        if not self._ready or canvas._viewport is not self:
            return
        from .viewport import _RasterViewport

        canvas._backend_fallback_reason = tr(canvas, "blueprint.no_rhi")
        canvas._cancel_wire()
        canvas._cancel_drag()
        canvas._stop_view_input()
        canvas._cancel_resize_preview()
        focused = self.focusWidget()
        viewport = _RasterViewport(canvas)
        viewport.setGeometry(canvas.rect())
        canvas._viewport = viewport
        # setParent 会令节点隐藏。按叠放顺序迁移后，由画布统一恢复可见范围。
        for widget in sorted(canvas._node_widgets.values(), key=lambda item: item._stack_order):
            widget._move_to_raster(viewport)
        canvas._canvas_grid_scene = None
        canvas._canvas_drag_edges = None
        canvas._canvas_view_edges = None
        canvas._canvas_drag_background = None
        canvas._canvas_pan_nodes = None
        canvas._canvas_node_vectors = None
        for edge in canvas._edge_widgets.values():
            edge._canvas_path = None
        self.close()
        self.deleteLater()
        canvas._update_view()
        viewport.show()
        viewport.raise_()
        if focused is self:
            viewport.setFocus(Qt.OtherFocusReason)
        elif focused is not None and viewport.isAncestorOf(focused) and focused.isVisible():
            focused.setFocus(Qt.OtherFocusReason)

    def _on_theme_changed(self, *_args):
        # 相同模式下也允许重新应用令牌，不能复用已清空的旧场景。
        self._drag_source = None
        self._drag_pieces = None
        self._scene_key = None
        self._flow_key = None
        self._canvas._canvas_drag_edges = None
        self._canvas._canvas_view_edges = None
        self._canvas._canvas_drag_background = None
        self._canvas._canvas_pan_nodes = None
        self._canvas._canvas_node_vectors = None
        super()._on_theme_changed(*_args)

    def finish_node_drag(self, starts):
        """松手有待画的坐标时先提交落点，再结束静止层的生命周期。"""
        self._selection_synced = False
        if self._drag_image is not None and self._sync_dirty:
            self._settling = dict.fromkeys(starts)
        # 最后一个移动事件可能已经提交，仍需安排一次常规同步释放手势资源。
        if (self._canvas._selection_unsettled
                or self._drag_canvas is not None or self._direct_drag is not None
                or getattr(self._canvas, "_canvas_drag_edges", None) is not None):
            self.update()

    def _emit_frames(self):
        # 一次窗口合成可能先刷新纹理，再因子控件移动收到第二次绘制。
        # 落点场景实际提交前，两次绘制都要沿用同一静止层。
        if (self._release_on_submit
                and self._canvas_renderer._component_scene is self._component_scene):
            self._release_on_submit = False
            self._sync_dirty = True
        # 其他控件也可能触发整窗提交。只接收本次松手后实际绘制过的帧，
        # 并在退出绘制调用栈后通知宿主，避免在提交期间增删控件。
        if self._selection_synced:
            self._selection_synced = False
            timer = self._canvas._selection_timer
            if timer.isActive():
                timer.start(0)
        super()._emit_frames()

    def _sync_now(self):
        self._sync_blueprint_scene(painting=False)

    def hideEvent(self, event):  # noqa: N802
        # 画布停用时不投递 update，坐标等变化也可能不会推进图结构版本。
        self._reveal_pending = True
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802
        # 同窗控件可能在定时器之前触发重绘，输入也可能在同步和绘制之间到达。
        # 重新显示时也可能先绘制再收到激活通知，不能复用隐藏前的旧帧。
        if (self._ready and (self._reveal_pending or self._static_scene is None
                            or (self._sync_dirty and self._canvas._ui_active))):
            self._sync_blueprint_scene(painting=True)
        super().paintEvent(event)

    def _draw_canvas(self, painter):
        super()._draw_canvas(painter)
        timer = self._canvas._selection_timer
        self._selection_synced = timer.isActive() and timer.interval() > 0

    def _sync_blueprint_scene(self, *, painting):
        # 首次显示或换肤时，父画布可见后可能先绘制再收到子视口激活通知。
        visible = self._canvas.isVisible() if painting else self.isVisible()
        active = self._canvas._ui_active
        if not visible or self._view is None or (not active and not painting):
            return
        self._reveal_pending = False
        self._sync_timer.stop()
        self._sync_dirty = False
        self._release_on_submit = False
        self._waiting_for_frame = active
        started = time.perf_counter()
        key = blueprint_scene_key(self._canvas)
        settling = self._settling if self._canvas._drag is None else ()
        self._settling = ()
        previous = self._scene_key
        if (self._canvas._band is not None and not settling and previous is not None
                and previous.band != key.band and previous._replace(band=key.band) == key
                and isinstance(self._component_scene, _DragNodeScene)
                and not self._component_scene.commands and not key.dragging):
            # 只改变框选末端时，沿用已提交的网格、路径和节点命令。
            # 选区、尺寸、主题、节点内容或任何边状态变化均走完整同步。
            static = self._static_scene
            self._static_scene = CanvasStaticScene(static.commands, (static.key[0], key))
            self._static_scene.edge_paths = static.edge_paths
            self._component_scene = _DragNodeScene(
                self._component_scene.background, (), key, self._canvas.size())
            self._overlay_scene = _overlay_scene(self._canvas)
            self._scene_key = key
        elif key != previous:
            static, component, overlay, key = build_blueprint_scenes(
                self._canvas, key, settling=settling)
            self._static_scene = static
            self._component_scene = component
            self._overlay_scene = overlay
            self._scene_key = key
            if settling and isinstance(component, _DragNodeScene):
                # 这里不能直接标脏，否则开画时会把待提交的落点误当成旧帧。
                self._release_on_submit = True
            elif settling:
                self._canvas._canvas_drag_edges = None
        elif (not key.panning and not self._canvas._drag_moved and self._canvas._band is None
              and isinstance(self._component_scene, _DragNodeScene)):
            # 已提交的落点没有再变化，沿用最终的连线和节点命令，
            # 不再扫描空间索引构建一份相同的场景。
            scene = self._component_scene
            self._component_scene = CanvasStaticScene(
                scene.background.commands + scene.commands, key)
            self._canvas._canvas_drag_edges = None
            self._canvas._canvas_drag_background = None
        flow_key = blueprint_flow_key(self._canvas, key)
        if flow_key != self._flow_key:
            for model in self._line_views:
                model.close()
                model.deleteLater()
            scene = build_blueprint_flow(self._canvas, flow_key)
            self._line_views = () if scene is None else (_FlowView(scene),)
            self._flow_key = flow_key
        if not painting:
            self._activity.request(self)
        # 节点均为视口的直接子控件，Qt 在视口上层合成它们。
        # 逐帧重新排列整个子控件树会产生多余的层级和重绘事件。
        self.sync_times.append((time.perf_counter() - started) * 1000)
        del self.sync_times[:-120]
