# -*- coding: utf-8 -*-
"""独立视频检视器。界面展示由应用提供的帧，不拥有解码器或播放时钟。"""

from dataclasses import replace
from math import isfinite

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media import CropConstraints, MediaTransform, NV12, MediaFrame, MediaMapping, MediaView
from ..media._mask_tool import MaskTool
from ..media.inbox import FrameRelay
from ..media.planes import VideoTexture
from ..media._viewer import Picture, Probe
from ..theme import T, ThemeManager, set_font, set_property
from .button import Button
from ._media_crop import CropPanel
from ._media_pair import PairPanel
from .segmented import SegmentedControl


class _FitModes(SegmentedControl):
    """此处允许再次激活当前项，复位平移和倍率。普通分段控件仍只通知变化。"""

    reselected = Signal(int)

    def __init__(self, parent):
        super().__init__(parent=parent)
        self._pressed = None
        self._group.idPressed.connect(self._remember)
        self._group.idClicked.connect(self._activated)

    def _remember(self, index):
        self._pressed = index if index == self.current() else None

    def _activated(self, index):
        previous, self._pressed = self._pressed, None
        if previous == index == self.current():
            self.reselected.emit(index)

    def set_current(self, index, animate=True, emit=True):
        same = emit and index == self.current() and 0 <= index < self.count() and self._enabled[index]
        super().set_current(index, animate, emit)
        if same:
            self.reselected.emit(index)


class VideoViewer(QWidget):
    """可独立或嵌入使用的媒体画面。所有方法均在 GUI 线程调用。"""

    pointer_clicked = Signal(object)
    pointer_moved = Signal(object)
    view_changed = Signal(object)
    transform_previewed = Signal(object)
    transform_requested = Signal(object)
    sample_requested = Signal(str, object)
    split_changed = Signal(float)
    reference_requested = Signal(str, object, object)
    reference_changed = Signal(object)
    comparison_changed = Signal(str, bool, bool)
    comparison_view_changed = Signal(str, object)
    mask_previewed = Signal(object)
    mask_edit_requested = Signal(object)
    mask_stack_requested = Signal(object)
    mask_selection_changed = Signal(str, object)
    cancelled = Signal(object)
    edit_rejected = Signal(object, str)
    frame_drawn = Signal(object)
    texture_requested = Signal(str, object, str)
    activity_changed = Signal(bool)
    backend_changed = Signal(str)

    _fits = ("contain", "cover", "native")

    def __init__(self, parent=None, *, controls=True, inspector=True, backend="auto"):
        super().__init__(parent)
        if backend not in ("auto", "rhi", "raster"):
            raise ValueError("backend 须为 auto、rhi 或 raster")
        self._frame = self._shown = self._hit = None
        self._revision = 0
        self._missing_textures = self._sent_textures = ()
        self._replacement = QTimer(self)
        self._replacement.setSingleShot(True)
        self._replacement.timeout.connect(self._request_textures)
        self._state = "loading"
        self._label = ""
        self._confirmed = None
        self._active = False
        self._layers = []
        self._frame_layers = []
        self._layer_version = 0
        self._tool = "pick"
        self._view = MediaView()
        self._grade = None
        platform = QApplication.platformName()
        software = backend == "raster" or platform in ("minimal", "offscreen")
        self._backend = "raster" if software else "rhi"
        self._reason = ("raster" if backend == "raster" else platform) if software else ""
        self._draws = self._discarded = 0
        self._source = self._relay = None
        self._controls, self._inspector = bool(controls), bool(inspector)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.inline.gap"))
        self._bar = QWidget(self)
        row = QHBoxLayout(self._bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(T("layout.inline.gap"))
        self._title = QLabel(self._bar)
        self._title.setTextFormat(Qt.PlainText)
        bind_text(self._title, "media.viewer")
        set_font(self._title, "title.sm", "semibold")
        self._info = QLabel(self._bar)
        self._info.setTextFormat(Qt.PlainText)
        set_font(self._info, "sm")
        set_property(self._info, "role", "secondary")
        self._info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._mode = _FitModes(self._bar)
        self._mode.reselected.connect(self._select_fit)
        bind_text(self._mode, "media.viewMode", "accessibleName")
        self._mode.currentChanged.connect(self._select_fit)
        row.addWidget(self._title)
        row.addWidget(self._info, 1)
        row.addWidget(self._mode)
        self._retry = None
        layout.addWidget(self._bar)
        self._crop = self._compare = self._single = self._mask_panel = None
        body = self._body = QHBoxLayout()
        body.setSpacing(T("layout.gutter"))
        self._masks = MaskTool(self)
        self._picture = Picture(self)
        self.backend_changed.connect(self._backend_status)
        self._backend_status()
        self._probe = Probe(self)
        self._probe.copy.clicked.connect(self.copy_coordinates)
        body.addWidget(self._picture, 1)
        body.addWidget(self._probe)
        layout.addLayout(body, 1)
        self._foot = QLabel(self)
        self._foot.setTextFormat(Qt.PlainText)
        self._foot.setWordWrap(True)
        self._foot.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        set_property(self._foot, "role", "secondary")
        set_font(self._foot, "sm")
        layout.addWidget(self._foot)
        self.set_controls(controls, inspector=inspector)
        watch(self)
        self._retranslate()
        ThemeManager.instance().theme_changed.connect(self._refresh)

    def event(self, event):
        # 宿主可直接 deleteLater()。在 C++ 开始析构前先完成子控件的隐藏与暂停。
        if event.type() == QEvent.DeferredDelete and not self.isHidden():
            self.hide()
        return super().event(event)

    def sizeHint(self):
        return QSize(960, 510)

    def viewport(self):
        """取得画面交互子控件。map_to_source 使用该子控件的局部逻辑坐标。"""
        return self._picture.overlay

    @property
    def view(self):
        return self._view

    @property
    def view_revision(self):
        """当前请求的视图版本。新画面绘制后，可与取点返回的 view_revision 核对。"""
        return self._revision

    @property
    def tool(self):
        return self._tool

    @property
    def displayed_frame(self):
        """最后完成画面绘制的帧。此标识不代表操作系统的实显采样。"""
        return self._shown.frame if self._shown else None

    def set_controls(self, visible=True, *, inspector=True):
        """按需隐藏界面装饰。关闭全部控件时整个矩形都属于视频视口。"""
        self._controls, self._inspector = bool(visible), bool(inspector)
        self._bar.setVisible(self._controls)
        self._foot.setVisible(self._controls)
        self._responsive()

    def _responsive(self):
        editing_mask = self.tool in MaskTool.names
        if editing_mask and self._controls and self._inspector and self._mask_panel is None:
            from ._media_mask import MaskPanel
            self._mask_panel = MaskPanel(self)
            self._body.addWidget(self._mask_panel)
        if self._mask_panel:
            show = self._controls and self._inspector and editing_mask and self._masks.visible
            self._mask_panel.setVisible(show)
            if show:
                self._mask_panel.refresh()
        self._probe.setVisible(self._controls and self._inspector and not editing_mask
                               and self.tool not in ("crop", "compare") and self.width() >= 640
                               and self.height() >= T("layout.control.h.md")*12)
        pair = self.tool == "compare"
        # 先移除旧模式，再显示新模式。Qt 可能在 show() 中同步扩大顶层最小宽度。
        if self._compare and not pair:
            self._compare.place(False)
        self._mode.setVisible(not pair)
        if self._crop:
            self._crop.setVisible(self.tool == "crop" and self._controls)
        self._title.setVisible(self.width() >= (580 if pair else 400))
        self._info.setVisible(self.width() >= (680 if pair else 520))
        if self._compare and pair:
            self._compare.place(self._controls)

    def resizeEvent(self, event):
        self._responsive()
        super().resizeEvent(event)

    def _resize_view(self):
        self._revision += 1
        self.viewport().cancel()
        self._show_probe(None)
        self._refresh()

    def _refresh(self, *_):
        self._layer_version += 1
        self._picture.refresh_frame()
        self._masks._key = None
        self.viewport().update()
        self._probe.update()

    def _retranslate(self):
        self._mode.set_items([tr(self, "media."+key) for key in self._fits], emit=False)
        self._mode.set_current(self._fits.index(self.view.fit), animate=False, emit=False)
        self._show_probe(self._hit)
        if self._frame_layers:
            self.refresh_frame_layers()

    def set_title(self, title):
        """可改写工具栏标题，传空字符串可隐藏标题文本。"""
        self._title.setTextFormat(Qt.PlainText)
        self._title.setText(str(title))

    def set_source_label(self, label):
        self._label = str(label)
        self._show_probe(self._hit)

    def set_source(self, source_id, epoch=0):
        """选定接收的来源与世代，定位或重连后拒绝旧回调。"""
        if type(epoch) is not int or epoch < 0:
            raise ValueError("世代无效")
        self._source = (source_id, epoch)
        self.clear()

    def open_inbox(self, source_id, epoch=0):
        """在 GUI 线程为一次播放创建单帧入口。仅将返回值传给工作线程。

        新入口取代旧入口并锁定来源。相同素材和世代保留停帧，换源时清空画面。
        """
        if type(epoch) is not int or epoch < 0:
            raise ValueError("世代无效")
        source = (source_id, epoch)
        if self.tool == "compare":
            self.set_tool("pick")
        if self._frame and (self._frame.source_id, self._frame.epoch) == source:
            self._source = source
        else:
            self.set_source(*source)
        if self._relay is None:
            self._relay = FrameRelay(self._active)
            self._relay.wake.ready.connect(self._receive_frame, Qt.QueuedConnection)
            self.destroyed.connect(self._relay.shutdown)
        return self._relay.open(source)

    @Slot()
    def _receive_frame(self):
        frame = self._relay.take()
        if frame is not None:
            self._accept(frame, playback=True)

    def _stop_delivery(self):
        if self._relay is not None:
            self._relay.close()

    def clear(self):
        """清除画面与手势，保留显式的来源约束。"""
        self._stop_delivery()
        if self.tool == "compare":
            self.set_tool("pick")
        self._masks.invalidate_frame()
        self._masks.sync((), 0, None, True)
        if self._crop:
            self._crop.clear()
        self._frame = self._shown = self._confirmed = None
        self._wait_for_textures(())
        self._state = "loading"
        self._resize_view()

    def set_state(self, state):
        """loading、seeking、offline 暂停精确拾取，ready 恢复。"""
        if state not in ("loading", "seeking", "offline", "ready"):
            raise ValueError("未知状态")
        if state != "ready":
            self._stop_delivery()
        self._state = state
        if self._crop:
            self._crop._display()
        if self._frame_layers:
            self.refresh_frame_layers()
        if self._masks.current():
            self._masks.refresh()
        self._confirmed = None
        self.viewport().cancel()
        if state != "ready":
            self._masks.invalidate_frame()
        self._sync_mask_panel(reset=True)
        self._show_probe(None)

    def set_frame(self, frame, **metadata):
        """替换待绘制帧，接受 MediaFrame 或图像、纹理与元数据。无播放副作用。"""
        if frame is None:
            self.clear()
            return True
        if isinstance(frame, (QImage, NV12, VideoTexture)):
            frame = MediaFrame(frame, **metadata)
        elif not isinstance(frame, MediaFrame) or metadata:
            raise TypeError("请传入 MediaFrame、VideoTexture、NV12 或 QImage")
        return self._accept(frame, playback=False)

    def _accept(self, frame, *, playback):
        # 对比模式中 _frame 暂指向比较侧。迟到的播放结果不能先退出对比再判断世代。
        prev = self._single[0] if self.tool == "compare" else self._frame
        if ((self._source is not None and self._source != (frame.source_id, frame.epoch))
                or (prev and prev.source_id == frame.source_id and frame.epoch < prev.epoch)):
            self._discarded += 1
            return False
        if not playback:
            self._stop_delivery()
        if self.tool == "compare":
            self.set_tool("pick")
        if self._crop and self._crop.drag and prev is not frame:
            self._crop.cancel_drag()
        if (prev and (self._masks.tracking or self._masks.proposal or self._masks.draft
                      or self._masks.session.pending or self._masks.session.last_rejected)
                and (prev.identity != frame.identity or prev.source_size != frame.source_size)):
            self._masks.invalidate_frame()
        if prev and (prev.source_id, prev.epoch, prev.clip_id) != (
                frame.source_id, frame.epoch, frame.clip_id):
            self.viewport().cancel()
            self._masks.sync((), 0, None, True)
            self._shown = self._confirmed = None
            self._revision += 1
        if prev is not None and (self._shown is None or prev is not self._shown.frame):
            self._discarded += 1
        reset_crop = prev and (frame.source_id, frame.clip_id, frame.source_size) != (
            prev.source_id, prev.clip_id, prev.source_size)
        if self._missing_textures and self._frame is not frame:
            self._wait_for_textures(())
        self._frame = frame
        if self._crop and (reset_crop or self._crop.base is None):
            self._crop.clear()
            self._start_transform()
        was_waiting = self._state != "ready"
        self._state = "ready"
        if was_waiting and self._crop:
            self._crop._display()
        if self._active:
            self._picture.refresh_frame()
            # RHI 更新平面不会改变透明交互层。空层重绘会迫使窗口逐帧上传整张光栅背板。
            if was_waiting:
                self.viewport().update()
        return True

    def set_view(self, view=None, **changes):
        """静默设置视图状态，或传 fit、zoom、pan、transform 的部分更新。"""
        self._apply_view(replace(self._view if view is None else view, **changes))

    def _apply_view(self, view, *, user=False, panning=False):
        if not isinstance(view, MediaView):
            raise TypeError("需要 MediaView")
        if self.view == view:
            return
        self._view = view
        self._revision += 1
        if not panning:
            self.viewport().cancel()
        self._mode.set_current(self._fits.index(view.fit), animate=user, emit=False)
        self._show_probe(None, refresh=self._overlay_needed())
        self._picture.refresh_frame()
        if user:
            self.view_changed.emit(view)

    def _select_fit(self, index):
        self._apply_view(replace(self.view, fit=self._fits[index], pan=(0, 0), zoom=1), user=True)

    def set_tool(self, tool):
        """切换画面工具。返回 False 表示有待决定的蒙版草稿，原工具和路径保留。"""
        if tool == "compare" and (not self._compare or not self._compare.enabled):
            raise ValueError("请先指定对比帧")
        if tool not in ("pick", "pan", "crop", "compare", *MaskTool.names):
            raise ValueError("未知工具")
        if self.mask_draft() is not None:
            # 仅切换输入工具不能视为同意放弃草稿。由宿主选择继续、提交或取消。
            return tool == self.tool
        self.viewport().cancel()
        self._masks.cancel()
        old, self._tool = self.tool, tool
        if old == "compare" and tool != old:
            self._compare.close_mode()
            self._wait_for_textures(())
            self._frame, self._state = self._single
            self._single = self._shown = self._confirmed = None
        if tool == "crop":
            self._start_transform()
            self._crop._display()
        if old != tool and (old in MaskTool.names or tool in MaskTool.names):
            self._responsive()
            if self._mask_panel:
                self._mask_panel.refresh(reset=True)
        if old != tool and {"crop", "compare"}.intersection((old, tool)):
            self._responsive()
            self._revision += 1
            self._refresh()
        if old != tool and self._masks.current():
            self._masks.refresh()
        self._show_probe(None)
        return True

    def _pair_panel(self):
        if self._compare is None:
            self._compare = PairPanel(self)
            self._body.addWidget(self._compare)
        return self._compare

    def set_pair(self, a, b, *, request_id=None):
        """进入对比模式。两侧为 ComparisonFrame 或 MediaFrame，缺少一侧可传 None。"""
        if self.mask_draft() is not None:
            return False
        return self._pair_panel().set_pair(a, b, request_id)

    def set_mode(self, mode):
        """对比模式 wipe、side_by_side、difference。回到普通画面用 set_tool("pick")。"""
        self._pair_panel().set_mode(mode)

    def set_split(self, ratio):
        self._pair_panel().set_split(ratio)

    def split(self):
        return self._compare.split if self._compare else .5

    def set_locks(self, *, time=True, view=True):
        self._pair_panel().locks(time, view)

    def pin_reference(self, pinned=True):
        return self._pair_panel().pin_reference(pinned)

    def reference_failed(self, request_id):
        panel = self._compare
        if not panel or not request_id or request_id != panel.pending:
            return False
        panel.pending, panel.offline = None, True
        panel._labels()
        self._show_probe(None)
        return True

    def comparison(self):
        """取得上一张已绘制的 ComparisonMapping，允许原始两侧取点和差值核对。"""
        if self.tool == "compare" and hasattr(self._shown, "pair"):
            return self._shown
        return None

    def set_grade_preview(self, preview):
        """可选的线性工作域预览。传 None 清除，不覆盖源帧身份。"""
        from ..media.grading import GradePreview
        if preview is not None and not isinstance(preview, GradePreview):
            raise TypeError("需要 GradePreview")
        if preview != self._grade:
            self._grade = preview
            self._revision += 1
            self._refresh()

    def _crop_panel(self):
        if self._crop is None:
            self._crop = CropPanel(self)
            self._body.addWidget(self._crop)
        return self._crop

    def _start_transform(self):
        editor = self._crop_panel()
        if self._frame and editor.base is None and self.tool != "compare":
            x, y, w, h = self._frame.crop
            try:
                initial = editor.limits.resolve((x, y, w, h), self._frame.source_size)
                editor.sync(MediaTransform(initial), 0, reset=True)
            except ValueError as exc:
                editor._error(exc)

    def set_constraints(self, constraints, *, busy=False):
        """设置像素步长、起点、比例及最小尺寸。busy 由宿主的同路径编辑仲裁决定。"""
        if not isinstance(constraints, CropConstraints):
            raise TypeError("需要 CropConstraints")
        editor = self._crop_panel()
        if busy or constraints != editor.limits:
            editor.cancel_drag()
        editor.limits, editor.busy = constraints, bool(busy)
        editor._retranslate()
        if self.tool == "crop":
            self._foot.setText(editor.status())

    def set_transform(self, value, *, revision=0, operation_id=None, reset=False):
        """用 MediaTransform 或源到项目的仿射矩阵同步。屏幕缩放保留。"""
        editor = self._crop_panel()
        try:
            if not isinstance(value, MediaTransform):
                self._start_transform()
                if editor.base is None:
                    return False
                value = replace(editor.base, matrix=value)
            return editor.sync(value, revision, operation_id, reset)
        except ValueError as exc:
            editor._error(exc)
            return False

    def set_bounds(self, bounds, **sync):
        self._start_transform()
        if self._crop.base is None:
            return False
        return self.set_transform(replace(self._crop.base, bounds=bounds), **sync)

    def transform_draft(self):
        return self._crop.draft if self._crop else None

    def preview_transform(self, value):
        """数值检查器可直接提供裁切、转轴、旋转与镜像的联动草稿。"""
        self._start_transform()
        if not self._crop.base or not self._crop.can_edit() or self._crop.drag:
            return False
        try:
            self._crop._preview(value)
            return True
        except ValueError as exc:
            self._crop._error(exc)
            return False

    def reset_transform(self):
        self._start_transform()
        return self._crop.reset_draft()

    def apply_transform(self):
        return bool(self._crop and self._crop.submit())

    def set_masks(self, paths, *, revision=0, operation_id=None, reset=False):
        """用宿主确认的 MediaMask 序列替换路径。低版本或过期回执返回 False。"""
        return self._masks.sync(paths, revision, operation_id, reset)

    def masks(self):
        return self._masks.paths

    def set_mask_options(self, *, visible=True, read_only=False):
        self._masks.cancel()
        if read_only or not visible:
            self._masks.tracking = self._masks.proposal = None
        self._masks.visible, self._masks.read_only = bool(visible), bool(read_only)
        self._masks.refresh()
        if self._mask_panel:
            self._responsive()
            self._mask_panel.refresh(reset=True)

    def select_node(self, mask_id, node_id):
        """允许宿主列表选择重叠节点。"""
        if not any(m.id == mask_id and any(n.id == node_id for n in m.nodes)
                   for m in self.masks()):
            raise KeyError(node_id)
        self._masks.select(mask_id, node_id)

    def request_mask(self, mask):
        """数值面板可与画面共用提交通道。"""
        return self._masks.edit(mask)

    def move_mask(self, mask_id, index):
        """将图层移到从零开始的目标位置，发出一次完整的图层变更请求。"""
        return self._masks.move_layer(mask_id, index)

    def begin_mask_tracking(self):
        """为宿主的异步计算取得凭证。新凭证替代本视图的上一个请求。"""
        return self._masks.request_tracking()

    def offer_mask_result(self, request, paths):
        """将宿主的跟踪建议放入待确认区，不覆盖手工草稿。请回传原凭证。"""
        return self._masks.offer(request, paths)

    def mask_proposal(self):
        return self._masks.proposal

    def resolve_mask_result(self, accept):
        """保留手工修改或请求应用跟踪结果。最终由宿主确认版本。"""
        return self._masks.resolve(accept)

    def mask_draft(self):
        return self._masks.draft

    def commit_mask(self):
        draft = self._masks.draft
        return bool(draft and self._masks.edit(draft))

    def cancel_edit(self):
        if self._crop and self.tool == "crop":
            self._crop.cancel()
        self._masks.cancel()
        self.viewport().cancel()
        self._sync_mask_panel(reset=True)

    def _sync_mask_panel(self, *, reset=False):
        if self._mask_panel and self.tool in MaskTool.names:
            self._mask_panel.refresh(reset=reset)

    def reject_edit(self, operation_id, reason):
        if self._crop and self._crop.session.reject(operation_id, reason):
            self._crop.cancel()
            self._foot.setText(str(reason))
            return True
        if self._masks.session.reject(operation_id, reason):
            self._masks.refresh()
            self._sync_mask_panel(reset=True)
            return True
        return False

    def add_frame_layer(self, paint, *, bounds=None, cache_key=None):
        """将只读绘制回调与视频一起提交。bounds 可返回局部逻辑矩形，cache_key 可按内容复用。"""
        if not callable(paint) or any(f is not None and not callable(f) for f in (bounds, cache_key)):
            raise TypeError("需要可调用的绘制、范围与版本函数")
        self._frame_layers[:] = [item for item in self._frame_layers if item[0] != paint]
        self._frame_layers.append((paint, bounds, cache_key))
        self.refresh_frame_layers()

    def remove_frame_layer(self, paint):
        """移除同步叠层，不改变宿主的其余回调。"""
        for i, item in enumerate(self._frame_layers):
            if item[0] == paint:
                del self._frame_layers[i]
                self.refresh_frame_layers()
                return True
        return False

    def refresh_frame_layers(self):
        """主题之外的宿主样式或停帧内容发生变化时调用。"""
        self._layer_version += 1
        self._picture.refresh_frame()

    def _frame_entries(self, mapping):
        if self._state != "ready" or hasattr(mapping, "pair") or not self._frame_layers:
            return ()
        full = QRectF(0, 0, *mapping.viewport)
        result = []
        for paint, bounds, key in tuple(self._frame_layers):
            region = full if bounds is None else full.intersected(QRectF(bounds(mapping)))
            if not region.isEmpty():
                result.append((paint, region, key(mapping) if key is not None else None))
        return result

    @staticmethod
    def _draw_frame_layers(painter, mapping, entries):
        for paint, region, _ in entries:
            painter.save()
            try:
                painter.setClipRect(region, Qt.IntersectClip)
                paint(painter, mapping)
            finally:
                painter.restore()

    def add_layer(self, paint):
        """注册只读叠层回调 paint(painter, mapping)，绘制坐标为逻辑像素。"""
        if not callable(paint):
            raise TypeError("叠层须为可调用对象")
        if paint not in self._layers:
            self._layers.append(paint)
            self.viewport().update()

    def remove_layer(self, paint):
        if paint in self._layers:
            self._layers.remove(paint)
            self.viewport().update()

    def _mapping(self):
        viewport = self.viewport()
        if self._frame and viewport.width() and viewport.height():
            if self.tool == "compare":
                return self._compare.mapping(viewport)
            mapping = MediaMapping(self._frame, (viewport.width(), viewport.height()), self.view,
                                dpr=viewport.devicePixelRatioF(), revision=self._revision,
                                composition=self._crop.draft if self._crop and self.tool == "crop" else
                                self._crop.base if self._crop else None, editing=self.tool == "crop")
            mapping.grade = self._grade
            return mapping
        return None

    def _overlay_needed(self):
        shown = self._shown
        return bool(self._layers or not shown or not shown.valid or hasattr(shown, "pair") or
                    self._masks.current() and not self._masks.gpu(shown))

    def supply_texture(self, side, requested, image):
        """按 texture_requested 的侧别和帧对象补交画面，过期回调返回 False，保留固定参考。"""
        if not self._active or not any(tag == side and f is requested for tag, f, _ in self._missing_textures):
            return False
        if self.tool == "compare":
            pair = list(self._compare.pair)
            i = int(side == "B")
            item = pair[i]
            if item is None or item.frame is not requested:
                return False
            pair[i] = replace(item, frame=replace(requested, image=image))
            self._compare.pair = tuple(pair)
            self._compare.thumb_keys[i] = None
            self._compare._labels()
            self._compare._update()
        else:
            if self._frame is not requested:
                return False
            self._frame = replace(requested, image=image)
            self._wait_for_textures(())
            self._picture.refresh_frame()
        return True

    def _wait_for_textures(self, pending):
        """每侧只记录当前凭证。发送回调可以同步补图、撤下另一侧或切换来源。"""
        if self._missing_textures == pending:
            return
        self._missing_textures = pending
        self._sent_textures = tuple(item for item in self._sent_textures if item in pending)
        if self._active and len(self._sent_textures) < len(pending):
            self._replacement.start(0)
        else:
            self._replacement.stop()

    def _request_textures(self):
        for item in self._missing_textures:
            if not self._active:
                return
            if item not in self._missing_textures or item in self._sent_textures:
                continue
            self._sent_textures += (item,)
            self.texture_requested.emit(*item)

    def _painted(self, mapping):
        self._draws += 1
        if mapping is None or mapping.revision != self._revision:
            return
        if self._frame is not getattr(mapping, "requested_frame", mapping.frame):
            return
        missing = getattr(mapping, "unavailable", ())
        changed = missing != self._missing_textures
        if changed:
            self._wait_for_textures(missing)
        if missing and not hasattr(mapping, "requested_frame"):
            if changed or self._shown:
                self._shown = self._confirmed = None
                self.viewport().cancel()
                self._masks.invalidate_frame()
                self._show_probe(None)
            return
        if (self._shown and self._shown.frame is mapping.frame and self._shown.revision == self._revision
                and getattr(self._shown, "unavailable", ()) == missing):
            return
        last = self._shown
        self._confirmed = None
        changed_frame = not last or last.frame is not mapping.frame
        if changed_frame or self._masks.gesture:
            self._masks.cancel()
        self._shown = mapping
        self._sync_mask_panel(reset=changed_frame)
        self._show_probe(None, refresh=self._overlay_needed() or not last or not last.valid
                         or self._masks.current() and not self._masks.gpu(last))
        # 清除取样的回调可同步换源，不能再将旧画面作为当前帧发布。
        if self._shown is mapping and mapping.revision == self._revision:
            self.frame_drawn.emit(mapping.frame)

    def _ready(self):
        return (self._active and self._state == "ready" and self._shown is not None
                and self._shown.revision == self._revision and self._shown.valid)

    def map_to_source(self, position):
        """返回 MediaHit 或 None。外部回填不会触发点击信号。"""
        if self._ready():
            xy = position.toTuple() if isinstance(position, (QPoint, QPointF)) else position
            return self._shown.hit(*xy)
        return None

    def map_from_source(self, position):
        if self._ready():
            return self._shown.project(*position)
        return None

    def zoom_at(self, position, factor):
        """以指针源点为锚缩放，返回是否消费该次操作。"""
        if not self._shown or not self._shown.valid or not isfinite(factor) or factor <= 0:
            return False
        x, y = position.toTuple() if isinstance(position, (QPoint, QPointF)) else position
        anchor = self._shown.source_at(x, y)
        if anchor is None:
            return False
        old = self._shown.view
        zoom = min(64, max(1/32, self.view.zoom*factor))
        scale = zoom/old.zoom
        w, h = self._shown.viewport
        pan = (x-w/2-(x-w/2-old.pan[0])*scale, y-h/2-(y-h/2-old.pan[1])*scale)
        self._apply_view(replace(self.view, zoom=zoom, pan=pan), user=True)
        return True

    def _message(self):
        if self._state != "ready":
            return tr(self, "media."+self._state)
        if self._missing_textures and not getattr(self._shown, "requested_frame", None):
            return tr(self, "media.textureMissing")
        if self._shown and not self._shown.valid:
            if hasattr(self._shown, "pair") and self._shown.reason:
                return tr(self, "media."+self._shown.reason)
            return tr(self, "media.unmapped")
        return ""

    def _show_probe(self, hit, *, refresh=True):
        previous = self._hit
        self._hit = hit
        shown = self._shown
        self.viewport().describe(self._confirmed if self.tool == "pick" and self._ready() else None)
        if self._controls:
            self._probe.present(hit or self._confirmed, shown)
            info = ""
            if shown:
                w, h = shown.frame.source_size
                info = tr(self, "media.source", width=w, height=h)
            label = "   ".join(filter(None, (self._label, info)))
            self._info.setToolTip(label)
            self._info.setText(self._info.fontMetrics().elidedText(label, Qt.ElideMiddle, self._info.width()))
            text = self._message() or tr(self, "media.live" if hit else "media.outside")
            if hit:
                text += f"   {hit.pixel[0]} × {hit.pixel[1]}    UV {hit.uv[0]:.4f}, {hit.uv[1]:.4f}"
            elif self._confirmed and self.tool == "pick" and self._ready():
                point = self._confirmed
                text = self.viewport()._detail + f"    UV {point.uv[0]:.4f}, {point.uv[1]:.4f}"
            if shown:
                text += f"    {float(shown.frame.pts):.3f} s"
            if self.tool == "compare" and (not self._missing_textures or shown):
                text = self._compare.status(shown)
                self._compare.describe(shown, text)
            if self.tool == "crop" and self._crop:
                text = self._crop.status()
            if self.tool != "compare" and (self.view.zoom != 1 or any(self.view.pan)):
                ratio = f"{self.view.zoom*100:.2f}".rstrip("0").rstrip(".")
                text = tr(self, "media.viewZoom", value=ratio)+"    "+text
            self._foot.setText(text)
        if refresh or hit is not None or previous is not None:
            self.viewport().update()
        if hit is None and previous is not None:
            self.viewport().end_sample()

    def copy_coordinates(self):
        """将最近一次有效源坐标写入剪贴板。"""
        if hit := self._hit or self._confirmed:
            QApplication.clipboard().setText(", ".join(map(str, hit.pixel)))

    def on_ui_activated(self):
        if not self._active:
            self._active = True
            if self._missing_textures:
                self._replacement.start(0)
            if self._relay is not None:
                self._relay.activate(True)
            self._refresh()
            self.activity_changed.emit(True)

    def on_ui_deactivated(self):
        if self._active:
            self._active = False
            self._replacement.stop()
            self._sent_textures = ()
            if self._relay is not None:
                self._relay.activate(False)
            self.viewport().cancel()
            if self._hit is not None:
                self._show_probe(None)
            self.activity_changed.emit(False)

    def _backend_status(self):
        available = self._picture.can_accelerate and self._backend == "raster"
        if available and self._retry is None:
            self._retry = Button(parent=self._bar, size="sm")
            bind_text(self._retry, "media.retryGpu")
            bind_text(self._retry, "media.softwareReason", "toolTip")
            self._retry.clicked.connect(self.retry_backend)
            self._bar.layout().addWidget(self._retry)
        if self._retry is not None:
            self._retry.setVisible(available)

    def retry_backend(self):
        """原生视口异常回退后由宿主显式重试。返回 True 仅表示已发起重建。"""
        started = self._picture.retry()
        self._backend_status()
        return started

    def render_stats(self):
        extra = getattr(self._picture.surface, "stats", {})
        return dict(**extra, backend=self._backend, reason=self._reason, retrying=self._picture.retrying,
                    draws=self._draws, discarded=self._discarded,
                    unavailable=tuple((side, frame.identity, why) for side, frame, why in self._missing_textures),
                    active=self._active, pending=int(bool(self._missing_textures) or
                                                     self._frame is not self.displayed_frame))
