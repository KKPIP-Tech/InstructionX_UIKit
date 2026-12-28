# -*- coding: utf-8 -*-
"""媒体组合工作台。宿主演示本地时间、原片坐标、原声和字幕如何共用同一份工程。"""

from dataclasses import replace
from fractions import Fraction
from math import cos, sin
from time import perf_counter

import numpy as np
from PySide6.QtCore import QPointF, QSignalBlocker, Qt, QTimer, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QSplitter, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import LIGHT, T, set_font
from InstructionX_UIKit.theme import set_property
from InstructionX_UIKit.components import (
    Button, CaptionEditor, CheckBox, ClipInspector, ComboBox, ExportPanel, IconButton, MediaBin,
    MediaTimeline, MediaTransport, SegmentedControl, VideoScopes, VideoViewer,
)
from InstructionX_UIKit.media import (
    AnalysisKey, AudioChange, ClipParameter, ComparisonFrame, EditConflict, ExportAudio,
    ExportCapability, ExportJob, ExportPreset, ExportVideo, MediaFrame, MediaTrack,
    SignalRange,
)
from demo.manual.examples.media import _media_still
from demo.media_project import _LIGHTHOUSE, _Project, _Shot


def _coast(size, frame, key):
    """同一景别使用固定镜位。时间、光线与海浪依据素材帧号运动。"""
    image = _media_still(size, frame, int(key[1:]))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size[0]/320, size[1]/180)
    navy, mist, amber = (QColor(LIGHT["color."+k]) for k in ("primary", "bg.base", "warning"))
    deep = navy.darker(244)
    p.setPen(Qt.NoPen)
    p.setBrush(navy.darker(182))
    p.drawRect(0, 140, 320, 40)
    for i in range(58):
        x, y = ((i*43+frame*.26)%348)-22, 141+(i*13)%38
        pale = QColor(mist)
        pale.setAlpha(28+int(20*sin(i+frame*.04)))
        p.setPen(QPen(pale, .6))
        p.drawLine(QPointF(x, y), QPointF(x+9+i%14, y))
    p.setPen(Qt.NoPen)
    if key != "C1":
        if key == "C3":
            p.translate(-194, -24)
            p.scale(1.54, 1.54)
        elif key == "C4":
            p.translate(44, 54)
            p.scale(.66, .66)
        p.setBrush(deep)
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in (
            (116, 220), (137, 160), (174, 149), (192, 131), (238, 131), (258, 138),
            (269, 145), (288, 143), (304, 155), (480, 172), (480, 240))]))
        p.setBrush(mist)
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in _LIGHTHOUSE]))
        p.setBrush(amber)
        p.drawPolygon(QPolygonF([QPointF(198, 51), QPointF(211, 38), QPointF(224, 51)]))
        p.drawPolygon(QPolygonF([QPointF(201, 83), QPointF(221, 83), QPointF(223, 99), QPointF(199, 99)]))
        p.setBrush(amber.lighter(142+int(20*cos(frame*.06))))
        p.drawRect(203, 52, 16, 13)
        p.setBrush(deep)
        p.drawRect(209, 52, 2, 13)
        p.drawRect(197, 68, 28, 3)
        p.drawRect(207, 124, 8, 12)
        p.drawRect(209, 106, 4, 6)
        p.drawRect(187, 140, 48, 5)
    p.end()
    return image


def _box(parent, *, card=False, row=False):
    shell = QFrame(parent)
    if card:
        set_property(shell, "role", "card")
    layout = (QHBoxLayout if row else QVBoxLayout)(shell)
    gap = T("layout.inline.gap")
    margin = gap if card else 0
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return shell, layout


def _row(layout):
    row = QHBoxLayout()
    row.setSpacing(T("layout.inline.gap"))
    layout.addLayout(row)
    return row


def _button(layout, text, callback, primary=False):
    button = Button(text, variant="primary" if primary else "default", parent=layout.parentWidget())
    button.clicked.connect(callback)
    layout.addWidget(button)
    return button


def _step_button(layout, symbol, label, callback):
    button = IconButton(text=symbol, variant="default", parent=layout.parentWidget(), accessible_name=label)
    button.setToolTip(label)
    button.clicked.connect(callback)
    layout.addWidget(button)
    return button


def _label(layout, text, *, title=False, flexible=False):
    label = QLabel(text, layout.parentWidget())
    label.setTextFormat(Qt.PlainText)
    set_font(label, "title.sm" if title else "sm", "semibold" if title else "regular")
    if not title:
        set_property(label, "role", "secondary")
    if flexible:
        label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    layout.addWidget(label, int(flexible))
    return label


class MediaWorkbench(QWidget):
    """用宿主帧时钟串起检视、剪辑、校对和输出，不访问文件或音频设备。"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("海岸短片 · 媒体组合工作台")
        self.setObjectName("media-workbench")
        self.setProperty("reusePreview", True)
        set_property(self, "role", "canvas")
        self.project = _Project()
        self._frame, self._node, self._picture_key = None, (None, None), None
        self._syncing, self._serial, self._epoch = False, 0, 0
        self._alarm = QTimer(self, interval=16)
        self._alarm.setTimerType(Qt.PreciseTimer)
        self._alarm.timeout.connect(self.tick)
        self._jobs = QTimer(self, interval=360)
        self._jobs.timeout.connect(self.advance_jobs)
        self._anchor = QTimer(self, singleShot=True)
        self._anchor.timeout.connect(self.reanchor)
        self._pending_anchor = None
        layout = QVBoxLayout(self)
        gap = T("layout.inline.gap")
        layout.setContentsMargins(gap, gap, gap, gap)
        layout.setSpacing(gap)
        self.header(layout)
        splitter = self.splitter = QSplitter(Qt.Vertical, self)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(gap)
        layout.addWidget(splitter, 1)
        self.picture_area(splitter)
        self.edit_area(splitter)
        self.caption_area(layout)
        self.output_area(layout)
        self.mode.currentChanged.connect(self.open_mode)
        self._connect()
        self.refresh(reset=True)
        self.place_on_screen(self.screen())

    def place_on_screen(self, screen):
        """在打开手册的屏幕上确定初始布局。小屏优先留出主故事线。"""
        if screen is None:
            return
        self.setScreen(screen)
        area = screen.availableGeometry()
        gap = T("layout.inline.gap")
        self.resize(min(1480, area.width()-gap*4), min(1340, area.height()-gap*8))
        self.move(area.x()+max(0, (area.width()-self.width())//2),
                  area.y()+max(0, (area.height()-self.height())//2))
        top = max(382, min(556, int(self.height()*.44)))
        self.splitter.setSizes([top, max(252, self.height()-top-gap*10)])

    def header(self, layout):
        header, row = _box(self, card=True, row=True)
        layout.addWidget(header)
        self._title = _label(row, "海岸短片", title=True)
        self._resolution = _label(row, "3840 × 2160   /   60p    ·    预览代理 960 × 540")
        row.addStretch()
        self.mode = SegmentedControl(["剪辑", "字幕校对", "输出设置"], parent=header)
        self.mode.setAccessibleName("工作区")
        row.addWidget(self.mode)
        row.addStretch()
        self.undo = _button(row, "撤销", self.undo_edit)
        self.redo = _button(row, "重做", self.redo_edit)
        self.reset = _button(row, "恢复示例", self.reset_project)

    def picture_area(self, splitter):
        top, body = _box(splitter, row=True)
        splitter.addWidget(top)
        shelf, col = _box(top, card=True)
        body.addWidget(shelf, 20)
        head = _row(col)
        _label(head, "项目素材", title=True)
        head.addStretch()
        self._asset_count = _label(head, "")
        self.bin = MediaBin(shelf, compact=True)
        col.addWidget(self.bin, 1)
        self._tip = _label(col, "单击定位镜头，拖到轨道插入")
        row = _row(col)
        self.captions_visible = CheckBox("显示字幕", parent=shelf)
        self.captions_visible.setChecked(True)
        row.addWidget(self.captions_visible)
        row.addStretch()
        self.to_captions = _button(row, "校对", self.review)
        middle, col = _box(top, card=True)
        body.addWidget(middle, 59)
        row = _row(col)
        self.video_title = _label(row, "综合视频检视器", title=True)
        self.subject = _label(row, "", flexible=True)
        self.tools = ComboBox(["取点", "蒙版", "钢笔", "矩形", "椭圆", "平移", "裁切变换", "A/B 划像"], parent=middle)
        self.tools.setAccessibleName("画面工具")
        self.tools.setCurrentIndex(1)
        row.addWidget(self.tools)
        self.apply_path = _button(row, "提交路径", self.save_path, True)
        self.apply_path.hide()
        self.safe = CheckBox("安全框", parent=middle)
        row.addWidget(self.safe)
        self.fit = _button(row, "适应画面", self.fit_view)
        self.video = VideoViewer(middle, controls=False)
        self.video.setMinimumHeight(T("layout.control.h.md")*5)
        self.video.add_frame_layer(self.overlay, bounds=self.overlay_area, cache_key=self.overlay_key)
        col.addWidget(self.video, 1)
        self.transport = MediaTransport(middle, inline=True)
        self.transport.set_capabilities(["play", "pause", "step", "seek"])
        col.addWidget(self.transport)
        side, col = _box(top, card=True)
        body.addWidget(side, 23)
        self.side = SegmentedControl(["画面分析", "片段属性"], parent=side)
        self.side.setAccessibleName("检查器")
        col.addWidget(self.side)
        self.analysis, items = _box(side)
        col.addWidget(self.analysis, 1)
        self.detail = _label(items, "")
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.nodes, row = _box(self.analysis, row=True)
        items.addWidget(self.nodes)
        self.prev_node = _step_button(row, "‹", "上一点", self.previous_node)
        self.next_node = _step_button(row, "›", "下一点", self.following_node)
        self.add_node = _step_button(row, "+", "插入点", self.insert_node)
        self.scopes = VideoScopes(self.analysis, compact=True)
        self.scopes.set_mode("luma")
        items.addWidget(self.scopes, 1)
        self.inspector = ClipInspector(side)
        col.addWidget(self.inspector, 1)
        self.inspector.hide()
        self._fields = ()

    def edit_area(self, splitter):
        panel, column = _box(splitter, card=True)
        splitter.addWidget(panel)
        row = _row(column)
        self.timeline_title = _label(row, "时间轴", title=True)
        self.track_count = _label(row, "")
        row.addStretch()
        self.timeline = MediaTimeline(panel, overview=False, controls=False)
        self.magnet = SegmentedControl(["磁性时间线", "自由轨道"], parent=panel)
        self.magnet.setAccessibleName("主故事线策略")
        row.addWidget(self.magnet)
        self.follow, self.snap, self.links = [CheckBox(title, parent=panel) for title in ("关联跟随", "吸附", "连接线")]
        for widget in (self.follow, self.snap, self.links):
            widget.setChecked(True)
            row.addWidget(widget)
        self.pack = _button(row, "收拢空隙", self.pack_story)
        self.track = _button(row, "添加图层", self.new_track)
        self.audible = _button(row, "分离原声", self.audio)
        self.earlier = _step_button(row, "←", "向前一位", self.previous)
        self.later = _step_button(row, "→", "向后一位", self.following)
        self.cut = _button(row, "切分", self.split, True)
        column.addWidget(self.timeline, 1)
        row = _row(column)
        self.notice = _label(row, "拖动片段换序，双击蒙版轮廓插入节点。", flexible=True)
        self.status = _label(row, "")
        self.clear_loop = _button(row, "清除循环", self.stop_loop)
        self.locate = _button(row, "定位播放头", self.locate_head)

    def caption_area(self, layout):
        self.review_panel, col = _box(self, card=True)
        layout.addWidget(self.review_panel, 1)
        self.captions = CaptionEditor(self.review_panel)
        self.captions.set_review_mode(True)
        col.addWidget(self.captions, 1)
        self.caption_clock = MediaTransport(self.review_panel, inline=True)
        self.caption_clock.set_capabilities(["play", "pause", "step", "seek"])
        col.addWidget(self.caption_clock)
        self.review_panel.hide()

    def output_area(self, layout):
        self.delivery, col = _box(self, card=True)
        layout.addWidget(self.delivery, 1)
        self.export_tip = _label(col, "示例队列只演示任务状态，不生成文件。")
        self.export = v = ExportPanel(self.delivery)
        col.addWidget(v, 1)
        self.delivery.hide()
        video = ExportVideo("H.264", (3840, 2160), 60, "Rec.709", 60_000_000)
        audio = ExportAudio("AAC", 48000, 320_000, "主输出", "混合", (1, 2), "双声道")
        hd = replace(video, size=(1920, 1080), bitrate=12_000_000)
        master = ExportPreset("4k", "海岸 4K", 1, "MP4", video, audio)
        v.set_project(self.project.state.output())
        v.set_capabilities((ExportCapability("MP4", (video, hd), (audio,), ("burn", "embed"), "模拟"),))
        v.set_presets((master, replace(master, id="hd", title="海岸 HD", video=hd)))
        v.set_destination("影片 / 演示", "海岸短片.mp4")

    def _connect(self):
        b, t, v = self.bin, self.timeline, self.video
        b.thumbnail_requested.connect(self.thumb)
        b.selection_changed.connect(self.choose)
        b.asset_activated.connect(self.activate)
        self.tools.currentIndexChanged.connect(self.use_tool)
        self.splitter.splitterMoved.connect(self.height_changed)
        self.side.currentChanged.connect(self.switch_inspector)
        self.captions_visible.toggled.connect(v.refresh_frame_layers)
        self.safe.toggled.connect(v.refresh_frame_layers)
        v.pointer_clicked.connect(self.probe)
        v.mask_selection_changed.connect(self.selected_node)
        v.mask_edit_requested.connect(self.change_mask)
        v.mask_previewed.connect(self.mask_preview)
        v.transform_requested.connect(self.transform)
        v.sample_requested.connect(self.compare)
        v.reference_requested.connect(self.reference)
        self.scopes.analysis_requested.connect(self.analyze)
        # 只跟随检视器已画出的帧。合并同一轮的重绘，避免绘制回调内修改其他面板布局。
        self._scope_timer = QTimer(self, singleShot=True)
        self._scope_timer.timeout.connect(self._sync_scope)
        self.video.frame_drawn.connect(self._frame_drawn)
        self.inspector.parameter_requested.connect(self.parameter)
        for bar in (self.transport, self.caption_clock):
            bar.command_requested.connect(self.command)
        t.edit_previewed.connect(self.preview_edit)
        t.edit_cancelled.connect(self.cancel_preview)
        t.edit_requested.connect(self.edit)
        t.edit_rejected.connect(self.rejected)
        t.selection_changed.connect(self.select)
        t.seek_requested.connect(self.seek)
        t.loop_requested.connect(self.loop)
        t.jump_requested.connect(self.jump)
        t.thumbnail_requested.connect(self.timeline_thumbnail)
        t.insert_requested.connect(self.insert)
        t.set_drop_filter(self.project.can_insert)
        self.magnet.currentChanged.connect(self.magnetic)
        self.follow.toggled.connect(t.set_follow_connections)
        self.follow.toggled.connect(self.follow_changed)
        self.snap.toggled.connect(t.set_snap_policy)
        self.links.toggled.connect(t.set_connections_visible)
        self.captions.cue_edit_requested.connect(self.change_cue)
        self.captions.seek_requested.connect(self.seek_cue)
        self.captions.anchor_requested.connect(self.ask_anchor)
        self.export.preview_requested.connect(self.output_picture)
        self.export.browse_requested.connect(self.destination)
        self.export.timeline_requested.connect(self.return_to_edit)
        self.export.preflight_requested.connect(self.preflight)
        self.export.export_requested.connect(self.enqueue)
        self.export.cancel_requested.connect(self.cancel_job)
        self.export.retry_requested.connect(self.retry)

    def refresh(self, origin=None, operation_id=None, *, reset=False):
        self.pause()
        self._syncing = True
        state = self.project.state
        seq = state.sequence
        if reset:
            self._epoch += 1
        t = self.timeline
        try:
            if reset:
                self.bin.set_assets(self.project.assets, revision=seq.revision)
                self._asset_count.setText(f"{len(self.project.assets)} 项素材")
                t.set_sources(self.project.assets, waves=self.project.waves)
                t.set_magnetic_enabled(True)
                self.magnet.set_current(0, animate=False, emit=False)
                t.set_follow_connections(True)
                t.set_connections_visible(True)
                t.set_snap_policy(True)
                for switch in (self.follow, self.links, self.snap, self.captions_visible):
                    switch.setChecked(True)
                t.set_conflict_policy(anchor="nearest")
                self.fit_view()
                self.tools.setCurrentIndex(1)
                self.video.set_tool("mask")
                self.video.set_mask_options(visible=True)
                self.side.set_current(0)
                self._node = None, None
            t.set_sequence(seq, operation_id=operation_id if origin == "timeline" else None, reset=reset)
            if reset:
                t.set_loop(None)
                t.set_audio_expanded("v", True)
            t.select_clip(state.selection)
            if state.selection:
                t.reveal_clip(state.selection)
            self.captions.set_cues(state.captions(), frame_rate=seq.frame_rate, revision=seq.revision,
                                   operation_id=operation_id if origin == "captions" else None,
                                   sequence=seq, reset=reset)
            if reset:
                self.captions.set_speech([.45+.37*sin(i*.056)*cos(i*.6) for i in range(960)], 0, 960)
            if state.active and state.active.track_id == "cc":
                self.captions.select_cue(state.selection)
            self.sync_clocks()
            self.track_count.setText(f"{len(seq.tracks)} 轨")
            self.selection_info(operation_id if origin == "inspector" else None)
            self.undo.setEnabled(bool(self.project.past))
            self.redo.setEnabled(bool(self.project.future))
            self.show_frame(origin, operation_id, force=True)
            self.output_project()
        finally:
            self._syncing = False

    def output_project(self):
        state = self.project.state
        self.export.set_project(state.output(self.timeline.loop_span()))
        self.export_tip.setText(f"海岸短片    ·    工程修订 {state.sequence.revision}    ·    模拟队列，不生成文件")

    def selection_info(self, operation_id=None):
        state = self.project.state
        c = state.active
        stream = c.audio[0] if c and c.audio else None
        fields = [ClipParameter("title", "片段名称", kind="text")]
        values = {"title": c.title if c else ""}
        if c and c.track_id == "v":
            fields.append(ClipParameter("rotation", "旋转", -180, 180, 1, "°", 0))
            values["rotation"] = state.shots.get(c.id, _Shot()).transform.rotation_deg
        if stream:
            fields.extend([ClipParameter("gain_db", "原声增益", -60, 18, .5, "dB", 0),
                           ClipParameter("muted", "原声静音", default=False, kind="bool")])
            values.update(gain_db=stream.gain_db, muted=stream.muted)
        if self._fields != fields:
            self.inspector.set_schema(fields)
            self._fields = fields
        if operation_id is None:
            self.inspector.set_selection([c.id] if c else [])
        self.inspector.set_values({c.id: values} if c else {}, revision=state.sequence.revision,
                                  operation_id=operation_id, locked=[c.id] if c and c.locked else [])
        if c and self.project.asset_for(c.source_id):
            self.bin.set_selection((c.source_id,))
        self.audible.setText("收回原声" if stream and stream.detached else "分离原声")
        self.audible.setEnabled(bool(stream))
        self.earlier.setEnabled(c is not None)
        self.later.setEnabled(c is not None)
        links = sum(item.owner == state.selection for item in state.sequence.clips) if c else 0
        short = c.title[:24] if c else "未选中片段"
        self.status.setText(f"{short}   ·   {links} 项连接   ·   修订 {state.sequence.revision}")
        self.status.setToolTip(c.title if c else "")
        self.cut.setEnabled(bool(c and c.start < state.frame < c.end))

    def show_frame(self, origin=None, operation_id=None, *, force=False):
        state = self.project.state
        frame, seq = state.frame, state.sequence
        self.timeline.set_position(frame)
        for bar in (self.transport, self.caption_clock):
            bar.set_position(frame, playing=self._alarm.isActive())
        self.captions.set_playhead(frame)
        item = state.active
        self.cut.setEnabled(bool(item and item.start < frame < item.end))
        clip = state.picture(frame)
        if not clip:
            self._frame = self._picture_key = None
            self.subject.setText("主轨空隙")
            self.video.clear()
            self.scopes.set_target(None)
            self.captions.set_picture(None)
            self.detail.setText("主轨空隙")
            self.nodes.hide()
            return
        self.subject.setText(clip.title)
        self.subject.setToolTip(clip.title)
        image = _coast((960, 540), int(clip.source_at(frame)), clip.source_id)
        self._frame = sample = MediaFrame(image, clip.source_id, frame, Fraction(frame, 60), self._epoch,
                                          source_size=(3840, 2160), clip_id=clip.id)
        self.video.set_frame(sample)
        if force or self._picture_key != clip.id:
            current = state.shots.get(clip.id, _Shot())
            self.video.set_masks(current.masks, revision=seq.revision,
                                 operation_id=operation_id if origin == "mask" else None)
            self.video.set_transform(current.transform, revision=seq.revision,
                                     operation_id=operation_id if origin == "transform" else None)
            self._picture_key = clip.id
            self.describe_picture()
        if self.mode.current() == 1 or force:
            self.captions.set_picture(image)
        if self.tools.currentIndex() == 7 and not self._alarm.isActive():
            self.use_tool(7)

    def _frame_drawn(self, frame):
        if not self._scope_timer.isActive():
            self._scope_timer.start(0)

    def _sync_scope(self):
        frame = self.video.displayed_frame
        if frame and self._frame and frame.identity == self._frame.identity:
            self.scopes.set_target(AnalysisKey.for_frame(self._frame, SignalRange(8, 0, 255, 128, "BT.709", "sRGB", 255)))

    def analyze(self, key):
        if not self._frame or key.identity != self._frame.identity:
            return
        img = self._frame.image
        rgb = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4)[..., :3]
        rgb = rgb[::4, ::4]
        y = rgb[..., 0]*.2126+rgb[..., 1]*.7152+rgb[..., 2]*.0722
        cb = 128+(rgb[..., 2]-y)/(2*(1-.0722))
        cr = 128+(rgb[..., 0]-y)/(2*(1-.2126))
        codes = [np.clip(np.rint(x), 0, 255).astype(np.uint8) for x in (y, cb, cr)]
        self.scopes.set_planes(key, codes[0], cb=codes[1], cr=codes[2], rgb=rgb)

    def caption(self, mapping):
        if not self.captions_visible.isChecked():
            return ""
        seq, frame = self.project.state.sequence, mapping.frame.frame_id
        return "\n".join(c.title for c in seq.ordered["cc"] if c.contains(frame))

    def overlay_key(self, mapping):
        return self.safe.isChecked(), self.caption(mapping)

    def caption_box(self, mapping):
        rect = mapping.bounds.intersected(QRectF(self.video.viewport().rect()))
        caption = self.caption(mapping)
        if not caption or rect.isEmpty():
            return QRectF()
        inset = T("layout.inline.gap")
        metrics = self.video.viewport().fontMetrics()
        height = metrics.height()*(1+caption.count("\n"))+inset
        width = min(rect.width(), max(metrics.horizontalAdvance(line) for line in caption.split("\n"))+inset*4)
        return QRectF(rect.center().x()-width/2, rect.bottom()-height-inset*2, width, height).intersected(rect)

    def overlay_area(self, mapping):
        if self.safe.isChecked():
            return mapping.bounds.intersected(QRectF(self.video.viewport().rect()))
        return self.caption_box(mapping)

    def overlay(self, p, mapping):
        rect = mapping.bounds.intersected(QRectF(self.video.viewport().rect()))
        light = QColor(LIGHT["color.bg.base"])
        if self.safe.isChecked():
            p.setPen(QPen(light, 1, Qt.DashLine))
            for f in (.05, .1):
                dx, dy = rect.width()*f, rect.height()*f
                p.drawRect(rect.adjusted(dx, dy, -dx, -dy))
        area = self.caption_box(mapping)
        if area.isEmpty():
            return
        caption = self.caption(mapping)
        fill = QColor(LIGHT["color.text.primary"])
        fill.setAlpha(200)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(area, T("radius.md"), T("radius.md"))
        p.setPen(light)
        p.drawText(area, Qt.AlignCenter, caption)

    def keep_path(self):
        if self.video.mask_draft() is None:
            return False
        self.notice.setText("请先提交或取消路径，未完成的路径可以继续编辑。")
        return True

    def use_tool(self, index):
        self.pause()
        tools = ("pick", "mask", "pen", "rectangle", "ellipse", "pan", "crop", "compare")
        v = self.video
        if self.keep_path():
            with QSignalBlocker(self.tools):
                self.tools.setCurrentIndex(tools.index(v.tool))
            return
        tool = tools[index]
        self.apply_path.setVisible(index in (2, 3, 4, 6))
        self.apply_path.setText("应用裁切" if index == 6 else "提交路径")
        self.fit.setText("取消变换" if index == 6 else "取消路径" if index in (2, 3, 4) else "适应画面")
        v.set_mask_options(visible=index in (1, 2, 3, 4))
        if tool == "compare" and self._frame:
            sample = self._frame
            gray = sample.image.convertToFormat(QImage.Format_Grayscale8)
            self.mono = ComparisonFrame(replace(sample, image=gray), "黑白参考", "srgb", "sRGB")
            self.color = ComparisonFrame(sample, "彩色原片", "srgb", "sRGB")
            v.set_pair(self.mono, self.color)
            v.set_split(.48)
        else:
            v.set_tool("pick" if tool == "compare" else tool)
        self.describe_picture()

    def describe_picture(self):
        path = self.video.masks()
        enabled = self._frame and self.video.tool == "mask" and path
        self.nodes.setVisible(bool(enabled))
        if enabled:
            mask = next((m for m in path if m.id == self._node[0]), path[0])
            index = next((i for i, n in enumerate(mask.nodes) if n.id == self._node[1]), min(6, len(mask.nodes)-1))
            self.video.select_node(mask.id, mask.nodes[index].id)
        elif self.video.tool == "mask":
            self.detail.setText("本镜头没有路径\n切换到钢笔可新建蒙版")
        else:
            self.detail.setText("源坐标     —\n归一坐标  —")

    def compare(self, side, hits):
        self.detail.setText("\n".join(f"{hit.side}    {hit.pixel}" for hit in hits))

    def reference(self, request, current, old):
        self.video.set_pair(self.mono, current, request_id=request)

    def probe(self, hit):
        self.coordinates("原片取点", hit.source)

    def coordinates(self, label, xy):
        x, y = xy
        self.detail.setText(f"{label}    ·    {x:.1f},  {y:.1f}\n归一坐标    {x/3840:.4f},  {y/2160:.4f}")

    def selected_node(self, mask_id, node_id):
        self._node = mask_id, node_id
        self.describe_node()

    def describe_node(self, draft=None):
        path = draft or next((m for m in self.video.masks() if m.id == self._node[0]), None)
        if path:
            i = next((i for i, n in enumerate(path.nodes) if n.id == self._node[1]), 0)
            self.coordinates(f"节点 {i+1:02} / {len(path.nodes)}", path.nodes[i].point)
            return path, i
        return None, 0

    def mask_preview(self, edit):
        self.describe_node(edit.after)

    def step_node(self, delta):
        path, index = self.describe_node()
        if path:
            self.video.select_node(path.id, path.nodes[(index+delta) % len(path.nodes)].id)

    def previous_node(self):
        self.step_node(-1)

    def following_node(self):
        self.step_node(1)

    def insert_node(self):
        path, index = self.describe_node()
        if path:
            updated = path.insert(index, .5)
            if self.video.request_mask(updated) and updated in self.video.masks():
                self.video.select_node(updated.id, updated.nodes[index+1].id)

    def save_path(self):
        if self.video.tool == "crop":
            if self.video.apply_transform():
                self.tools.setCurrentIndex(0)
            return
        if not self.video.commit_mask():
            self.notice.setText("先绘制一条闭合路径。")
        else:
            self.tools.setCurrentIndex(1)

    def fit_view(self):
        if self.video.tool in ("pen", "rectangle", "ellipse"):
            self.video.cancel_edit()
            self.notice.setText("已取消新路径，原有蒙版保持不变。")
            if not self._syncing:
                return
        if self.video.tool == "crop":
            self.video.cancel_edit()
        self.video.set_view(fit="contain", pan=(0, 0), zoom=1)

    def switch_inspector(self, index):
        panels = self.analysis, self.inspector
        panels[1-index].hide()
        panels[index].show()
        if not index and self._frame:
            self.show_frame(force=True)

    def open_mode(self, index):
        if self.keep_path():
            self.mode.set_current(0, animate=False, emit=False)
            return
        self.pause()
        panels = self.splitter, self.review_panel, self.delivery
        for i, panel in enumerate(panels):
            if i != index:
                panel.hide()
        panels[index].show()
        if index == 1:
            self.captions.set_playhead(self.project.state.frame)
            self.captions.set_picture(self._frame.image if self._frame else None)
            current = self.captions.active_cues()
            if current:
                self.captions.select_cue(current[0].id)
        if index == 2:
            self.output_project()

    def review(self):
        self.mode.set_current(1)

    def return_to_edit(self):
        self.mode.set_current(0)

    def thumb(self, request):
        self.bin.put_thumbnail(request, _coast(request.size, request.frame, request.source_id))

    def timeline_thumbnail(self, request):
        self.timeline.put_thumbnail(request, _coast(request.size, request.frame, request.source_id))

    def choose(self, ids, primary):
        if primary and not self._syncing:
            self.activate(primary)

    def activate(self, key):
        if self.keep_path():
            if self._frame:
                self.bin.set_selection((self._frame.source_id,))
            return
        self.pause()
        clip = self.project.locate(key)
        if clip:
            self.timeline.select_clip(clip.id)
            self.show_frame()
            self.locate_head()

    def locate_head(self):
        state = self.project.state
        clip = state.picture(state.frame)
        if clip:
            self.timeline.reveal_clip(clip.id, horizontal=False)
        self.timeline.locate_head()

    def select(self, key):
        if self._syncing:
            return
        self.project.select(key)
        self.selection_info()
        if key and self.project.state.active.track_id == "cc":
            self.captions.select_cue(key)

    def command(self, cmd):
        bar = self.sender()
        if cmd.kind in ("play", "step", "seek") and self.keep_path():
            bar.acknowledge(cmd, error=self.notice.text())
            return
        state = self.project.state
        frame = state.frame
        span = self.timeline.loop_span()
        if cmd.kind == "play":
            if span and not span[0] <= frame < span[1]:
                frame = span[0]
            elif not span and frame >= state.sequence.visible_end-1:
                frame = 0
        elif cmd.kind == "step":
            frame += cmd.value
            if span and span[0] <= state.frame < span[1]:
                frame = span[0]+(frame-span[0]) % (span[1]-span[0])
        elif cmd.kind == "seek":
            frame = cmd.value
        frame = min(max(frame, 0), state.sequence.visible_end-1)
        play = cmd.kind == "play"
        if not bar.acknowledge(cmd, frame=frame, playing=play):
            return
        if play:
            if self.tools.currentIndex() != 0:
                self.tools.setCurrentIndex(0)
            self._zero = perf_counter()
            self._start = frame
            self._alarm.start()
        else:
            self.pause()
        self.project.seek(frame)
        self.show_frame()

    def pause(self):
        if self._alarm.isActive():
            self._alarm.stop()
            for bar in (self.transport, self.caption_clock):
                bar.set_position(self.project.state.frame, playing=False)

    def tick(self):
        seq = self.project.state.sequence
        f = self._start+int((perf_counter()-self._zero)*seq.frame_rate)
        span = self.timeline.loop_span()
        if span and f >= span[1]:
            f = span[0]+(f-span[0]) % (span[1]-span[0])
        elif f >= seq.visible_end:
            f = seq.visible_end-1
            self.pause()
        if self.project.state.frame != f:
            self.project.seek(f)
            self.show_frame()

    def seek(self, cmd):
        if self.keep_path():
            self.timeline.reject(cmd, self.notice.text())
            return
        if self.timeline.set_position(cmd.value, request=cmd):
            self.pause()
            self.project.seek(cmd.value)
            self.show_frame()

    def sync_clocks(self):
        state = self.project.state
        seq = state.sequence
        span = self.timeline.loop_span()
        for bar in (self.transport, self.caption_clock):
            bar.set_state(length=seq.visible_end, frame_rate=seq.frame_rate, position=state.frame,
                          loop_span=span, mode="section" if span else "once", playing=self._alarm.isActive())
        self.clear_loop.setVisible(bool(span))
        if span:
            self.clear_loop.setText(f"清除循环  {span[0]}–{span[1]-1}")

    def stop_loop(self):
        self.timeline.request_loop(None)

    def loop(self, cmd):
        if self.timeline.set_loop(cmd.value, request=cmd):
            if self._alarm.isActive():
                # 更改循环后从当前显示帧继续计时，不能以旧循环开始时累积的秒数重新定位。
                self._start = self.project.state.frame
                self._zero = perf_counter()
            self.sync_clocks()
            self.output_project()

    def jump(self, key, frame, revision):
        if revision == self.project.state.sequence.revision:
            self.timeline.request_seek(frame)
            self.timeline.locate_head()

    def seek_cue(self, key, frame, source):
        if key in self.project.state.sequence.clip_map:
            self.timeline.select_clip(key)
        self.timeline.request_seek(frame)
        self.timeline.locate_head()

    def magnetic(self, index):
        self.timeline.set_magnetic_enabled(index == 0)

    def previous(self):
        self.timeline.request_edit("nudge", self.project.state.selection, delta=-1)

    def following(self):
        self.timeline.request_edit("nudge", self.project.state.selection, delta=1)

    def audio(self):
        current = self.project.state.active
        if current and current.audio:
            stream = current.audio[0]
            action = AudioChange("collect" if stream.detached else "detach", stream.id, track_id="sync")
            self.timeline.request_edit("audio", current.id, value=action)

    def pack_story(self):
        self.timeline.request_edit("pack", "v")

    def new_track(self):
        n = len(self.project.state.sequence.tracks)+1
        title = f"图层 {n}"
        track = MediaTrack(f"video{n}", title)
        self.timeline.request_edit("track", track.id, value=track)

    def split(self):
        state = self.project.state
        self.timeline.request_edit("split", state.selection, frame=state.frame)

    def insert(self, command):
        if self.project.can_insert(command):
            item = self.project.insertion(command, self.timeline.edit_policy().magnetic)
            self.timeline.request_edit("insert", value=item)

    def follow_changed(self, enabled):
        if not self._syncing:
            self.notice.setText("开启跟随，已断开的连接需手动恢复。" if enabled
                                else "移动主片段时，关联项将留在原位并断开连接。")

    def edit_summary(self, edit, preview):
        fixed = edit.context["fixed"]
        reassigned = edit.context["reattached"]
        if fixed:
            status = "将留在原位并断开连接" if preview else "已留在原位并断开连接"
            return f"{len(fixed)} 项{status}。"
        if reassigned:
            status = "将更改锚点" if preview else "已更改锚点"
            return f"{len(reassigned)} 项{status}。"
        return f"将调整 {len(edit.targets)} 项，松开后应用。" if preview else "已应用修改，可撤销。"

    def preview_edit(self, edit):
        self.notice.setText(self.edit_summary(edit, True))

    def cancel_preview(self, edit):
        self.notice.setText("预览已取消，项目保持不变。")

    def edit(self, edit):
        self.accept("timeline", edit)

    def parameter(self, edit):
        self.accept("inspector", edit)

    def change_mask(self, edit):
        self.accept("mask", edit)

    def transform(self, edit):
        self.accept("transform", edit)

    def change_cue(self, edit):
        self.accept("captions", edit)

    def ask_anchor(self, edit):
        self._pending_anchor = edit
        self._anchor.start(0)

    def reanchor(self):
        edit = self._pending_anchor
        self._pending_anchor = None
        if edit and self.project.state.sequence.revision == edit.base_revision:
            anchors = {}
            for cue in edit.after:
                if cue.id in edit.targets:
                    clip = self.project.state.picture(cue.start)
                    anchors[cue.id] = (clip.id, cue.start) if clip else (None, None)
            self.captions.reanchor(edit.operation_id, anchors)

    def accept(self, origin, edit):
        control = {"timeline": self.timeline, "mask": self.video, "transform": self.video,
                   "captions": self.captions, "inspector": self.inspector}[origin]
        if origin != "mask" and self.keep_path():
            control.reject_edit(edit.operation_id, self.notice.text())
            return
        try:
            self.project.accept(origin, edit)
        except EditConflict:
            control.reject_edit(edit.operation_id, "工程或帧已变化，请重新选择。")
            self.notice.setText("原选择已失效，本次更改未应用。")
            return
        self.refresh(origin, edit.operation_id)
        self.notice.setText(self.edit_summary(edit, False) if origin == "timeline" else "已应用修改，可撤销。")

    def rejected(self, edit, reason):
        self.notice.setText(str(reason))

    def undo_edit(self):
        if self.keep_path():
            return
        if self.project.restore():
            self.refresh()
            self.notice.setText("已撤销上一次修改。")

    def redo_edit(self):
        if self.keep_path():
            return
        if self.project.restore(redo=True):
            self.refresh()
            self.notice.setText("已恢复修改。")

    def reset_project(self):
        if self.keep_path():
            return
        self.pause()
        self._anchor.stop()
        self._pending_anchor = None
        self.project.reset()
        self.refresh(reset=True)
        self.notice.setText("已恢复海岸短片。输出队列保留原先的工程修订。")

    def output_picture(self, req):
        state = self.project.state
        clip = state.picture(req.frame)
        w = max(16, min(req.size[0], int(req.size[1]*16/9)))
        size = (w, max(9, int(w*9/16)))
        if clip:
            image = _coast(size, int(clip.source_at(req.frame)), clip.source_id)
        else:
            image = QImage(*size, QImage.Format_RGBA8888)
            image.fill(QColor(T("color.bg.subtle")))
        self.export.set_preview(req, image)

    def destination(self, folder):
        self.export.set_destination("影片 / 备选", self.export.export_spec().filename)

    def preflight(self, request):
        self.export.set_preflight(request, writable=True, exists=False, available=True, services=True)

    def enqueue(self, request):
        self._serial += 1
        self.export.set_jobs((ExportJob(self._serial, 1, request.spec, "queued", "模拟排队", 0,
                                        operation_id=request.operation_id),))
        self._jobs.start()

    def retry(self, job_id, request):
        self.enqueue(request)

    def cancel_job(self, key, version):
        task = self.export.jobs()[key]
        self.export.set_jobs((replace(task, version=version+1, state="cancelled", phase="模拟取消"),))

    def advance_jobs(self):
        job = next((task for task in self.export.jobs().values() if not task.terminal), None)
        if job is None:
            self._jobs.stop()
            return
        progress = min(1., job.progress+.06)
        update = replace(job, version=job.version+1, progress=progress, state="running", phase="模拟编码")
        if progress == 1:
            update = replace(update, state="completed", phase="模拟结束，未写入文件")
        self.export.set_jobs((update,))

    def hideEvent(self, event):
        self.pause()
        self._jobs.stop()
        super().hideEvent(event)

    def height_changed(self, *_):
        key = self.project.state.selection
        if key:
            self.timeline.reveal_clip(key, horizontal=False)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resolution.setVisible(self.width() >= 1090)
        self._tip.setVisible(self.height() >= 854)
        self.track_count.setVisible(self.width() >= 1160)
        self.timeline_title.setVisible(self.width() >= 1080)
        self.video_title.setVisible(self.width() >= 1180)
        self._title.setVisible(self.width() >= 940)
        self.height_changed()

    def showEvent(self, event):
        super().showEvent(event)
        self.height_changed()
        if any(not task.terminal for task in self.export.jobs().values()):
            self._jobs.start()

    def changeEvent(self, event):
        super().changeEvent(event)
        if self.isMinimized() and hasattr(self, "_alarm"):
            self.pause()
