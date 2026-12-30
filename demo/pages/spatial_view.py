# -*- coding: utf-8 -*-
"""空间视图工作台。数据源、异步加载与演示操作全部属于本页。"""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from math import cos, sin, pi
from time import monotonic, monotonic_ns
from xml.etree.ElementTree import ParseError

from PySide6.QtCore import QSignalBlocker, QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from InstructionX_UIKit.components import Button, ComboBox, ReplayTimeline, SegmentedControl, Slider, SpatialView, Switch
from InstructionX_UIKit.spatial import (
    FrameMeta, GaussianBlock, GaussianPolicy, PagingPolicy, Pose, RuntimePolicy, SpatialFrame, SpatialScene, upright,
)
from .spatial_replay import StationReplay
from .spatial_controls import AdaptiveControls, Bar, ObjectInspector, zoom_button
from . import spatial_gallery, spatial_pages, spatial_robot
from InstructionX_UIKit.theme import T, set_property

from ..manual.primitives import label
from . import spatial_data as data
from .common import Card, flow_row, make_page

_IO = ThreadPoolExecutor(max_workers=2, thread_name_prefix="spatial-asset")


def _row(*items, gap="layout.inline.gap"):
    row = QHBoxLayout()
    row.setSpacing(T(gap))
    row.setContentsMargins(0, 0, 0, 0)
    for item in items:
        if item is None:
            row.addStretch(1)
        else:
            row.addWidget(item)
    return row


def _button(parent, text, callback, variant="default"):
    btn = Button(text, variant=variant, parent=parent)
    btn.clicked.connect(callback)
    return btn


def _choices(parent, name, values, change, current=0):
    group = SegmentedControl(values, current=current, parent=parent, size="sm")
    group.setAccessibleName(name)
    group.currentChanged.connect(change)
    return group


class SpatialWorkbench(AdaptiveControls, Card):
    """读取本地公开数据。页面离开后取消后台工作并停止绘图。"""

    def __init__(self, parent=None, *, root=None):
        super().__init__(parent=parent)
        self.root = data.DATA if root is None else root
        self.sequence = None
        self.paths = self.artworks = ()
        self.gallery = None
        self._turning = False
        self._turn = QTimer(self)
        self._turn.setInterval(24)
        self._turn.timeout.connect(self._spin)
        self._job = None
        self._stop = None
        self._poll = QTimer(self)
        self._poll.setInterval(40)
        self._poll.timeout.connect(self._collect)
        self._serial = 0
        self.robot = None
        self._robot_sequence = self._robot_seconds = 0
        self._robot_playing = False
        self._robot_speed = 1.
        self._robot_timer = QTimer(self)
        self._robot_timer.setInterval(33)
        self._robot_timer.timeout.connect(self._robot_tick)
        self._ack_timer = QTimer(self)
        self._ack_timer.setSingleShot(True)
        self._ack_timer.timeout.connect(self._observed_robot)
        self._proposed = None
        self._panel_choice = self._previous_mode = None
        self._observing = QTimer(self)
        self._observing.setSingleShot(True)
        self._observing.setInterval(200)
        self._observing.timeout.connect(self._update_metrics)
        self.view = SpatialView(self)
        self.view.installEventFilter(self)
        self.replay = StationReplay(self.view, _IO)
        self.pages = spatial_pages.PageReader(self.view, _IO)
        self.pages.changed.connect(self._page_stats)
        self._progress = deque(maxlen=1)
        for layer in ("ground", "axes", "scale", "legend"):
            self.view.set_layer_visible(layer, True)
        self.view.setMinimumHeight(T("layout.control.h.md") * 14)
        self.assets = ComboBox(["激光地图", "数字孪生", "高斯外观"], parent=self)
        self.assets.setAccessibleName("场景类型")
        self.assets.currentIndexChanged.connect(self._asset_mode)
        self.angles = _choices(self, "观察视角", ["自由视角", "俯视", "跟随"], self._angle)
        self.tools = _choices(self, "操作工具", ["选择", "测距", "地面"], self._tool)
        self.panel_btn = _button(self, "检查器", self._toggle_panel)
        self.reload = _button(self, "重新读取", self._reload)
        self.download = _button(self, "下载数据", self._download, "link")
        self.fit = _button(self, "全图", self._fit_scene)
        self.restore = _button(self, "复位", self._reset)
        self.closer = zoom_button(self, "+", "放大", self._zoom)
        self.farther = zoom_button(self, "−", "缩小", self._zoom)
        self.track_toggle = _button(self, "时间轴", self._toggle_tracks)
        self.toolbar = flow_row(self.assets, self.angles, self.tools, self.farther, self.closer,
                                self.restore, self.fit, self.panel_btn, self.track_toggle)
        self.layout().addWidget(self.toolbar)
        self.body = body = QHBoxLayout()
        body.setSpacing(T("layout.gutter"))
        body.addWidget(self.view, 1)
        self.panel = QWidget(self)
        self.panel.setMaximumWidth(T("layout.sidebar.w"))
        set_property(self.panel, "role", "plain")
        body.addWidget(self.panel)
        self.layout().addLayout(body)
        self._make_panel()
        self._make_timeline()
        self.status = label(self, "", "sm", role="secondary", wrap=True)
        self.status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.footer = Bar(self, (self.status, self.download, self.reload), ((0, 0, 2), (1, 0, 1), (1, 1, 1)),
                          stretch=0)
        self.layout().addWidget(self.footer)
        self._adapt(0)
        # 固定紧凑排版的最小宽度，避免单行布局上一次的宽度阻断跨断点缩小。
        self.setMinimumWidth(max(T("layout.sidebar.w"), self.minimumSizeHint().width()))
        QWidget.setTabOrder(self.panel_btn, self.view)
        QWidget.setTabOrder(self.view, self.tabs)
        self.view.camera_changed.connect(self._angle_changed)
        self.view.tool_changed.connect(self._tool_changed)
        self.view.selection_changed.connect(self._selection)
        self.view.measurement_finished.connect(self._measure)
        self.view.pose_requested.connect(self._simulate_target)
        self.view.intent_changed.connect(self._intent_status)
        self.view.backend_changed.connect(self._backend)
        self.view.frame_submitted.connect(self._observe_frame)
        self.tabs.currentChanged.connect(self._update_metrics)
        self._reload()

    def _make_timeline(self):
        self.timeline = Slider(minimum=0, maximum=32000, parent=self)
        self.timeline.setAccessibleName("回放时间，毫秒")
        self.timeline.set_tip_enabled(False)
        self.timeline.sliderPressed.connect(self._begin_seek)
        self.timeline.sliderReleased.connect(self._end_seek)
        self.timeline.valueChanged.connect(self._scrub)
        self.play = _button(self, "播放", self._play, "primary")
        self.prev = _button(self, "上一站", self._prev)
        self.next = _button(self, "下一站", self._next)
        self.speed = ComboBox(["0.5×", "1×", "2×", "4×"], parent=self, size="sm")
        self.speed.setAccessibleName("播放速度")
        self.speed.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(self._speed)
        self.clock = label(self, "00:00.0", "sm", "medium")
        self.clock.setMinimumWidth(T("layout.control.h.md")*2)
        self.station = label(self, "", "sm", role="secondary")
        self.station.setMinimumWidth(T("layout.control.h.md")*3)
        self.station.setAlignment(Qt.AlignCenter)
        self.playrow = Bar(self, (self.prev, self.play, self.next, self.clock, self.timeline, self.station, self.speed),
                           ((1, 0, 1), (1, 1, 1), (1, 2, 1), (0, 0, 1), (0, 1, 2), (0, 3, 1), (1, 3, 1)), stretch=4)
        self.layout().addWidget(self.playrow)
        self.robot_play = _button(self, "暂停关节", self._robot_toggle)
        self.variant = _choices(self, "模型", ["Burger", "Waffle Pi"], self._load, 1)
        self.target = _button(self, "仿真目标", self._edit_target)
        self.confirm = _button(self, "确认", self._submit_target, "primary")
        self.discard = _button(self, "取消", self._discard_target)
        self.confirm.setFocusPolicy(Qt.NoFocus)
        self.discard.setFocusPolicy(Qt.NoFocus)
        self.outcome = _choices(self, "模拟宿主回复", ["接受", "拒绝", "超时"], self._simulation_policy)
        self.robotrow = Bar(self, (self.variant, self.robot_play, self.outcome,
                                   self.target, self.confirm, self.discard),
                            ((0, 0, 2), (0, 2, 1), (1, 0, 3), (2, 0, 1), (2, 1, 1), (2, 2, 1)))
        self.layout().addWidget(self.robotrow)
        self._make_gallery()
        self._make_tracks()
        self.replay.changed.connect(self._update_player)
        self._was_loaded = None
        self.replay.warning.connect(self._load_error)
        self._update_player()

    def _make_tracks(self):
        self.tracks = ReplayTimeline(self)
        self.tracks.set_texts(title="同步回放")
        self.tracks.setMinimumSize(268, 208)
        self.tracks.playback_requested.connect(self._tracks_action)
        self.view.playback_requested.connect(self._robot_action)
        self.layout().addWidget(self.tracks)
        self._last_tracks = None
        self._reset_tracks()

    def _reset_tracks(self):
        self.tracks.hide()
        self.tracks.reset_stream()
        self._last_tracks = None
        self.track_toggle.setEnabled(False)
        self.track_toggle.setText("时间轴")
        self.track_toggle.setAccessibleDescription("已收起")

    def _toggle_tracks(self):
        expand = self.tracks.isHidden()
        self.tracks.setVisible(expand)
        self.track_toggle.setText("收起时间轴" if expand else "时间轴")
        self.track_toggle.setAccessibleDescription("已展开" if expand else "已收起")
        self._sync_tracks(force=True)

    def _sync_tracks(self, *, force=False):
        if self.tracks.isHidden() or not self.isVisible():
            return
        if self.robot is not None:
            seconds, rate, paused = self._robot_seconds, self._robot_speed, not self._robot_playing
            items = ("机体姿态", "轮组关节")
            marks, gaps = (), ()
        elif self.sequence is not None and self.replay.sequence is not None:
            r = self.replay
            seconds, rate, paused = r.seconds, r.speed, not r.playing
            items = ("测站", "插值位姿")
            marks = tuple(map(float, r._marks))
            gaps = ([dict(track="插值位姿", start=r._freeze, end=seconds)]
                    if r._freeze is not None and seconds > r._freeze else [])
        else:
            return
        state = round(seconds*30), rate, paused
        if not force and state == self._last_tracks:
            return
        self._last_tracks = state
        self.tracks.set_data(dict(duration=self.replay.duration, cursor=seconds, rate=rate,
                                  paused=paused, tracks=items, markers=marks, gaps=gaps))

    def _tracks_action(self, action, value):
        if self.robot is not None:
            self._robot_action(action, value)
            return
        if self.replay.sequence is None:
            return
        if action == "seek":
            self.replay.seek(value)
        elif action == "rate":
            self.speed.setCurrentIndex((.5, 1., 2., 4.).index(value))
        elif action in ("play", "pause"):
            if self.replay.playing != (action == "play"):
                self._play()
        else:
            self.replay.action(action)
        self._sync_tracks(force=True)

    def _robot_action(self, action, value=None):
        if self.robot is None:
            return
        if action in ("toggle", "play", "pause"):
            if action == "toggle" or self._robot_playing != (action == "play"):
                self._robot_toggle()
        elif action == "rate":
            self._robot_speed = value
        elif action in ("next", "previous", "seek"):
            if action != "seek":
                if self._robot_playing:
                    self._robot_toggle()
                # 本地关节动画为连续仿真，这里按 30 Hz 采样步进。
                value = (round(self._robot_seconds*30)+(1 if action == "next" else -1))/30
            self._seek_robot(value)
        self._sync_tracks(force=True)

    def _seek_robot(self, value):
        self._discard_target()
        self._robot_seconds = min(self.replay.duration, max(0., value))
        self._robot_origin = None
        self._robot_wall = monotonic()
        self._robot_epoch += 1
        selected = self.view.selection
        scene = replace(self.view.scene, epoch=self._robot_epoch)
        self.view.activate_session(scene.meta.source, scene.meta.session, epoch=scene.epoch)
        self.view.set_scene(scene)
        self._robot_pose()
        if selected and selected.snap in ("object", "triangle"):
            self.view.select_object(selected.object_id)

    def _make_gallery(self):
        self.gallery_mode = _choices(self, "藏品浏览", ["单件", "展墙"], self._load)
        self.art = ComboBox(parent=self, placeholder="选择文件")
        self.art.setAccessibleName("本地高斯模型")
        self.art.currentIndexChanged.connect(self._pick_art)
        self.art.activated.connect(self._refocus_art)
        self.turn = _button(self, "自动旋转", self._toggle_spin)
        self.alpha = Slider(minimum=1, maximum=100, parent=self)
        self.alpha.setAccessibleName("高斯不透明度，百分比")
        self.alpha.setValue(100)
        self.alpha.valueChanged.connect(self._opacity)
        self.artrow = Bar(self, (self.gallery_mode, self.art, self.turn, label(self, "不透明度", "sm"),
                                 self.alpha), ((0, 0, 1), (0, 1, 2), (1, 0, 1), (1, 1, 1), (1, 2, 1)), stretch=4)
        self.layout().addWidget(self.artrow)

    def _fit_scene(self):
        if isinstance(self.gallery, spatial_gallery.Gallery):
            self.view.set_camera(self.gallery.overview(self.view.camera))
        else:
            self.view.fit_scene()

    def _opacity(self, value):
        self.view.set_gaussian_policy(replace(self.view.gaussian_policy, opacity=value/100.))

    def _refocus_art(self, index):
        """总览或平移后再次激活同一项，也要把镜头移回该件。"""
        if isinstance(self.gallery, spatial_gallery.Gallery):
            self._pick_art(index)

    def _pick_art(self, index):
        if not 0 <= index < len(self.artworks):
            return
        if isinstance(self.gallery, spatial_gallery.Gallery):
            block = self.gallery.index.by_id[self.artworks[index].stem]
            self.view.set_camera(replace(self.view.camera, basis=upright(pi, 0), pin=None, camera=0,
                                         zoom=1., span=(2.2, 2.2), target=block.origin))
        else:
            self._load()

    def _toggle_spin(self):
        self._turning = not self._turning
        self._spin_time = monotonic()
        self.turn.setText("暂停旋转" if self._turning else "自动旋转")
        if self._turning:
            self._turn.start()
        else:
            self._turn.stop()

    def _spin(self):
        if not self._turning or self.gallery is None:
            return
        now = monotonic()
        elapsed = min(.1, now-self._spin_time)
        self._spin_time = now
        self._spinning = True
        try:
            self.view.set_camera(self.view.camera.orbit(45*elapsed, 0.))
        finally:
            self._spinning = False

    def _load_gallery(self):
        self.gallery_mode.set_item_enabled(1, len(self.artworks)>1)
        if len(self.artworks)<2:
            self.gallery_mode.set_current(0, emit=False, animate=False)
        for control in (self.turn, self.alpha):
            control.setEnabled(False)
        if not self.artworks:
            self.view.set_texts({"empty": "下载 PLY 后可旋转查看三维外观"})
            self.status.setText("将下载的 PLY 文件放入 data/spatial/，然后重新读取。")
            return
        self.view.set_texts({"empty": "正在准备三维高斯…"})
        self.status.setText("本地读取中")
        if self.gallery_mode.current():
            self._stop = Event()
            stop = self._stop
            self._cancel_connection = self.destroyed.connect(lambda *_: stop.set())
            aspect = self.view.width()/max(1, self.view.height())
            self._job = _IO.submit(spatial_gallery.gallery, self.artworks, cancelled=stop.is_set, aspect=aspect)
        else:
            self._job = _IO.submit(spatial_gallery.load, self.artworks[self.art.currentIndex()])
        if self.isVisible():
            self._poll.start()

    def _show_gallery(self, asset):
        self.gallery = asset
        meta = FrameMeta(source="appearance", session=str(self._serial))
        self.view.set_texts({})
        self.view.set_runtime_policy(RuntimePolicy(mode="simulation"))
        self.view.activate_session(meta.source, meta.session)
        collection = isinstance(asset, spatial_gallery.Gallery)
        self.fit.setText("查看全部" if collection else "全图")
        limit = max(12 << 20, min(asset.index.count*3, 40 << 20)) if collection else 4 << 20
        self.view.set_gaussian_policy(GaussianPolicy(opacity=self.alpha.value()/100., record_limit=limit))
        self.view.set_scene(SpatialScene(meta, revision=1, gaussians=() if collection else (asset,)))
        self._reset()
        if collection:
            self.pages.sequence = asset
            budget = min(768 << 20, max(128 << 20, (16 << 20)+asset.index.count*56))
            policy = PagingPolicy(max_pending=12, resident_bytes=budget,
                                  upload_bytes=16 << 20, upload_ns=7_000_000)
            self.view.set_scene_index(asset.index, policy=policy)
        self.turn.setEnabled(not collection)
        self.alpha.setEnabled(True)
        self.status.setText("展墙 · 点击“查看全部”总览，选择藏品定位，右键平移，滚轮缩放" if collection
                            else "外观重建 · 拖动旋转或启动自动旋转，滚轮缩放。模型无可靠物理尺度。")
        self.objects.populate()
        self._backend()

    def _speed(self, index):
        self.replay.speed = (.5, 1., 2., 4.)[index]
        self._sync_tracks(force=True)

    def _begin_seek(self):
        self._resume_play = self.replay.playing
        if self.replay.playing:
            self.replay.action("toggle")

    def _end_seek(self):
        if getattr(self, "_resume_play", False) and not self.replay.playing:
            self.replay.action("toggle")

    def _scrub(self, value):
        self.replay.seek(value/1000)

    def _load_error(self, text):
        self.status.setText(f"无法读取该站扫描 · {text}")

    def _play(self):
        self.replay.action("toggle")

    def _prev(self):
        self.replay.action("previous")

    def _next(self):
        self.replay.action("next")

    def _update_player(self):
        loaded = self.replay.sequence is not None
        if loaded != self._was_loaded:
            for control in (self.play, self.prev, self.next, self.speed, self.timeline, self.faults):
                control.setEnabled(loaded)
            self._was_loaded = loaded
        text = "暂停" if self.replay.playing else "播放"
        if self.play.text() != text:
            self.play.setText(text)
        with QSignalBlocker(self.timeline):
            self.timeline.setValue(round(self.replay.seconds*1000))
        self.clock.setText(f"00:{self.replay.seconds:04.1f}")
        self.station.setText(f"{self.replay.station+1} / {len(self.sequence.scans)} 站" if loaded else "")
        self._update_states()
        self._sync_tracks()

    def _update_states(self):
        states = self.view.source_states()
        for key, item in (("pose", self.pose_state), ("scan", self.scan_state)):
            value = states.get(key)
            age = value.age_ns if value else None
            item.setText(f"{round(max(0, age)/1e6)} ms" if age is not None else "—")
        expired = any(not s.current and s.sample_ns is not None for s in states.values())
        self.freshness.setText("样本过期 · 仅供查看" if expired else
                               "站间插值 · 模拟时钟" if states else "等待本地数据")

    def _live_panel(self):
        page = QWidget(self.panel)
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(T("layout.card.gap"))
        self.fault_group = QWidget(page)
        live = QVBoxLayout(self.fault_group)
        live.setContentsMargins(0, 0, 0, 0)
        live.setSpacing(T("layout.card.gap"))
        live.addWidget(label(page, "时效模拟", "md", "semibold"))
        self.faults = _choices(page, "时效模拟", ["正常", "积压", "断流"], self.replay.set_fault)
        live.addWidget(self.faults)
        self.pose_state = label(page, "—", "sm", "medium")
        self.scan_state = label(page, "—", "sm", "medium")
        self.freshness = label(page, "等待本地数据", "sm", role="secondary")
        live.addLayout(_row(label(page, "位姿  ·  100 Hz", "sm"), None, self.pose_state))
        live.addLayout(_row(label(page, "扫描  ·  10 Hz", "sm"), None, self.scan_state))
        live.addWidget(self.freshness)
        box.addWidget(self.fault_group)
        self.device_title = label(page, "渲染设备", "md", "semibold")
        self.device = label(page, "", "sm", role="secondary", wrap=True)
        self.metrics = label(page, "", "sm", wrap=True)
        box.addWidget(self.device_title)
        box.addWidget(self.device)
        box.addWidget(self.metrics)
        box.addSpacing(T("layout.inline.gap"))
        box.addWidget(label(page, "显存估算", "md", "semibold"))
        self.format = _choices(page, "属性格式", ["点云", "紧凑 GS", "SH3"], self._estimate, 2)
        box.addWidget(self.format)
        self.sizes = _choices(page, "源总量，百万", ["10", "30", "50"], self._estimate, 1)
        self.active = _choices(page, "参与量，百万", ["0.5", "1", "2"], self._estimate, 1)
        self.coverage = _choices(page, "平均覆盖区块数", ["1", "4", "12"], self._estimate, 1)
        for title, control in (("源 / 百万", self.sizes), ("可见 / 百万", self.active),
                               ("区块 / 元素", self.coverage)):
            box.addLayout(_row(label(page, title, "sm", role="secondary"), None, control))
        self.capacity = label(page, "", "sm", role="primary", wrap=True)
        box.addWidget(self.capacity)
        box.addWidget(label(page, "估算仅供对照，不改变当前负载。", "xs", role="secondary", wrap=True))
        self._estimate()
        box.addStretch(1)
        return page

    def _estimate(self, *_):
        kind = self.format.current()
        per = (16, 64, 236)[kind]
        n = (10, 30, 50)[self.sizes.current()]
        active = (.5, 1, 2)[self.active.current()]
        sort = active*(1, 4, 12)[self.coverage.current()]*32 if kind else 0
        self.coverage.setEnabled(bool(kind))
        self.capacity.setText(f"全量属性    {n*per:,.0f} MB\n可见属性    {active*per:,.0f} MB\n"
                              f"排序双缓冲    {sort:,.0f} MB\n可见属性 + 排序    {active*per+sort:,.0f} MB")

    def _layers(self, parent):
        box = QGridLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(T("layout.inline.gap"))
        self.layers = {}
        self.layer_rows = {}
        self.layer_grid = box
        for key, text in (("cloud", "点云地图"), ("pose", "位置"), ("actual", "已过路径"),
                          ("planned", "后续路径"), ("scan", "单站扫描"), ("ground", "地面网格"),
                          ("robot", "实体网格"), ("sensors", "传感范围"), ("labels", "对象标注"),
                          ("scale", "标尺"), ("axes", "方向方片"), ("gaussian", "高斯外观")):
            row = QWidget(parent)
            switch = Switch(parent=row, checked=key != "scan", size="sm")
            switch.setAccessibleName(text)
            switch.setProperty("spatialLayer", key)
            switch.toggled.connect(self._layer)
            self.view.set_layer_visible(key, switch.isChecked())
            self.layers[key] = switch
            line = _row(label(row, text, "sm"), None, switch)
            line.setContentsMargins(0, 0, 0, 0)
            row.setLayout(line)
            self.layer_rows[key] = row
        return box

    def _context(self, index):
        keys = (("cloud", "pose", "actual", "planned", "scan", "ground", "axes", "scale"),
                ("robot", "sensors", "labels", "ground", "axes", "scale"), ("gaussian", "axes"))[index]
        for key, row in self.layer_rows.items():
            self.layer_grid.removeWidget(row)
            row.setVisible(key in keys)
            self.view.set_layer_visible(key, key in keys and self.layers[key].isChecked())
        for i, key in enumerate(keys):
            self.layer_grid.addWidget(self.layer_rows[key], i//2, i%2)
        self.layer_title.setText(("点云图层", "数字孪生", "外观图层")[index])
        self.inspect_title.setText("浏览藏品" if index == 2 else "选区与测量")
        self._inspect_hint = ("点选地图查看原始索引和坐标", "点击部件或选择对象树中的条目",
                              "选择文件定位藏品，按 R 复位。外观没有可靠物理尺度。")[index]
        self.inspect.setText(self._inspect_hint)
        mapping = index == 0
        for control in (self.dataset, self.resolution, self.color, self.diameter,
                        self.diameter_text, self.point_title, self.fault_group):
            control.setVisible(mapping)
        for control in (self.device_title, self.device, self.metrics):
            control.setVisible(not mapping)
        self.tools.setVisible(index != 2)
        self.fit.setEnabled(index != 2 or bool(self.artworks))
        self.view.set_layer_visible("legend", mapping)
        self.clip.set_current(0, emit=False)
        self.view.set_depth_range(None)
        if self._previous_mode != index:
            self.tabs.set_current(2 if index == 1 else 1, animate=False)
            self._previous_mode = index
        self._update_metrics()

    def _depth(self, index):
        if not index:
            self.view.set_depth_range(None)
        else:
            span = max(self.view.camera.span)
            self.view.set_depth_range((0., span*4) if index == 1 else (-span*4, 0.))

    def _update_metrics(self, *_):
        if self.assets.currentIndex() == 0:
            return
        d = self.view.diagnostics()
        caps = d.get("capabilities", {})
        api = caps.get("api", self.view.backend)
        adapter = caps.get("adapter", d.get("failure") or "等待首帧")
        self.device.setText(f"{adapter}  ·  {api}")
        if self.gallery is not None:
            info = d["gaussians"]
            self.metrics.setText(f"源总量 N   {info['N']:,}     驻留 R   {info['R']:,}\n"
                                 f"参与 V   {info.get('V', 0):,}     分区记录 K   {info.get('K', 0):,}\n"
                                 f"最长列表   {info.get('longest', 0):,}   ·   "
                                 f"缓冲 {info.get('device_bytes', 0)/(1 << 20):.1f} MiB")
        elif self.robot is not None:
            self.metrics.setText(f"部件   {d['parts']}    实例   {d.get('mesh_instances', 0)}\n"
                                 f"三角形   {d.get('mesh_triangles', 0):,}    缺失   {len(d['missing_meshes'])}")
        else:
            self.metrics.clear()

    def _observe_frame(self, *_):
        if self.tabs.current() == 0 and self.panel.isVisible() and self.assets.currentIndex() != 0:
            if not self._observing.isActive():
                self._observing.start()

    def _layer(self, visible):
        key = self.sender().property("spatialLayer")
        self.view.set_layer_visible(key, visible)
        self.pages.observe()
        if key == "scan":
            self.replay.set_scan(visible)

    def _make_panel(self):
        panel = QVBoxLayout(self.panel)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(T("layout.card.gap"))
        stack = QStackedWidget(self.panel)
        self.tabs = _choices(self.panel, "检查器分组", ["实时与容量", "图层", "对象"], stack.setCurrentIndex, 1)
        panel.addWidget(self.tabs)
        panel.addWidget(stack)
        stack.addWidget(self._live_panel())
        page = QWidget(stack)
        stack.addWidget(page)
        self.objects = ObjectInspector(self)
        stack.addWidget(self.objects)
        stack.setCurrentIndex(1)
        panel = QVBoxLayout(page)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(T("layout.card.gap"))
        self.inspect = label(self.panel, "点选地图查看原始索引和坐标", "sm", role="secondary", wrap=True)
        self.stats = label(self.panel, "", "sm", role="secondary", wrap=True)
        self.dataset = ComboBox(parent=self.panel, placeholder="选择本地数据集")
        self.dataset.setAccessibleName("本地数据集")
        self.dataset.currentIndexChanged.connect(self._load)
        self.resolution = _choices(self.panel, "地图细节", ["融合图", "逐站全量", "分块"], self._load)
        self.color = _choices(self.panel, "点云着色", ["高度", "强度", "单色"], self._color)
        self.diameter = Slider(minimum=1, maximum=8, parent=self.panel)
        self.diameter.setAccessibleName("点直径，物理像素")
        self.diameter.setValue(2)
        self.diameter.valueChanged.connect(self._diameter)
        self.diameter_text = label(self.panel, "2 px", "sm", role="secondary")
        self.sensitivity = _choices(self.panel, "旋转灵敏度", ["慢", "标准", "快"], self._navigation, 1)
        self.reverse = Switch(parent=self.panel, size="sm")
        self.reverse.setAccessibleName("反转滚轮")
        self.reverse.toggled.connect(self._navigation)
        panel.addWidget(label(self.panel, "场景数据", "md", "semibold"))
        panel.addWidget(self.dataset)
        panel.addWidget(self.resolution)
        panel.addWidget(self.stats)
        panel.addSpacing(T("layout.card.gap"))
        self.layer_title = label(self.panel, "点云图层", "md", "semibold")
        panel.addWidget(self.layer_title)
        panel.addLayout(self._layers(page))
        panel.addWidget(self.color)
        self.point_title = label(self.panel, "点径", "sm")
        panel.addLayout(_row(self.point_title, self.diameter, self.diameter_text))
        self.clip = _choices(page, "以视图中心为界裁剪", ["全部深度", "近半部", "远半部"], self._depth)
        panel.addWidget(self.clip)
        panel.addWidget(label(self.panel, "Blender 转台", "md", "semibold"))
        panel.addWidget(self.sensitivity)
        panel.addLayout(_row(label(self.panel, "反转滚轮", "sm"), None, self.reverse))
        panel.addStretch(1)
        self.inspect_title = label(self.panel, "选区与测量", "md", "semibold")
        panel.addWidget(self.inspect_title)
        panel.addWidget(self.inspect)

    def _asset_mode(self, mode):
        self._load()

    def _robot_tick(self):
        if self.robot is None or not self._robot_playing:
            return
        now = monotonic()
        self._robot_seconds += (now-self._robot_wall)*self._robot_speed
        self._robot_wall = now
        if self._robot_seconds > self.replay.duration:
            self._seek_robot(self._robot_seconds % self.replay.duration)
        else:
            self._robot_pose()

    def _robot_pose(self):
        if self.robot is None:
            return
        angle = self._robot_seconds*.37
        pose = self._robot_origin or Pose(rotation=(0., 0., sin(angle*.5), cos(angle*.5)))
        self._robot_sequence += 1
        frame = SpatialFrame(FrameMeta(source="model", session=str(self._serial), sequence=self._robot_sequence),
                             round(self._robot_seconds*1.e9), 1, epoch=self._robot_epoch, pose=pose,
                             joint_values=self.robot.joints(self._robot_seconds), track=False)
        self.view.set_frame(frame)
        self._update_states()
        self._sync_tracks()

    def _edit_target(self):
        if self.robot is None:
            return
        if self._robot_playing:
            self._robot_toggle()
        self.view.setFocus(Qt.OtherFocusReason)
        self.view.set_config(read_only=False)
        root = next(e.entity_id for e in self.robot.entities if e.tracked)
        if self.view.authorize_intents("demo", root, valid_until_ns=monotonic_ns()+60_000_000_000,
                                       timeout_ns=2_000_000_000,
                                       footprint=((-.2, -.16), (.12, -.16), (.12, .16), (-.2, .16))):
            self.view.set_tool("target", plane_z=0.)
            self.status.setText("本地仿真 · 点击地面放置目标，再点击指定朝向。回车确认，Esc 撤销。")

    def _simulation_policy(self, *_):
        self._discard_target()

    def _discard_target(self):
        self.view.set_config(read_only=True)

    def _submit_target(self):
        self.view.submit_intent()

    def _intent_status(self, state):
        self.confirm.setEnabled(state.phase == "editing")
        self.discard.setEnabled(state.phase in ("editing", "ready"))
        if state.phase in ("ready", "editing", "pending", "accepted"):
            return
        self._ack_timer.stop()
        self._proposed = None
        if self.robot is not None:
            self.status.setText({"rejected": "仿真宿主已拒绝，保留原位置",
                                 "applied": "已由新的仿真观测确认，继续播放可恢复旋转",
                                 "timeout": "仿真宿主未及时回复，已结束等待"}.get(state.phase, "已停止目标编辑"))

    def _simulate_target(self, request):
        if self.robot is None or request.mode != "simulation" or request.context != "demo":
            return
        if self.outcome.current() == 1:
            self.view.resolve_request(request, "rejected", reason="仿真示例")
        elif self.outcome.current() == 0 and self.view.resolve_request(request, "accepted"):
            self._proposed = request
            self._ack_timer.start(450)

    def _observed_robot(self):
        request, self._proposed = self._proposed, None
        if request is None or self.robot is None or self.view.pending_intent != request:
            return
        self._robot_sequence += 1
        self._robot_seconds = min(self.replay.duration, self._robot_seconds+.001)
        frame = SpatialFrame(FrameMeta(source="model", session=str(self._serial), sequence=self._robot_sequence),
                             max(request.sample_ns+1, round(self._robot_seconds*1.e9)), 1,
                             epoch=self._robot_epoch, pose=request.target,
                             joint_values=self.robot.joints(self._robot_seconds), track=False,
                             observed_request=request.request_id, observed_object=request.object_id)
        if self.view.resolve_request(request, "applied", snapshot=frame):
            self._robot_origin = frame.pose
            self.view.set_tool("select")

    def _show_robot(self, robot):
        self.robot = robot
        self._robot_origin = None
        self.target.setEnabled(True)
        self.outcome.setEnabled(True)
        self._robot_seconds = 0.
        self._robot_sequence = self._robot_epoch = 0
        self._robot_speed = 1.
        self.track_toggle.setEnabled(True)
        self._robot_wall = monotonic()
        self.view.set_runtime_policy(RuntimePolicy(mode="simulation"))
        meta = FrameMeta(source="model", session=str(self._serial))
        self.view.activate_session(meta.source, meta.session)
        self.view.set_scene(SpatialScene(meta, revision=1, meshes=robot.meshes, entities=robot.entities))
        self._robot_pose()
        self.objects.populate()
        self.view.set_texts({})
        self.view.set_config(ground_z=0., height_range=())
        self._reset()
        self._robot_playing = True
        self.robot_play.setText("暂停关节")
        self._robot_timer.start()
        self.stats.setText(f"{len(robot.entities)} 个部件 · {sum(len(m.faces) for m in robot.meshes):,} 个三角形")
        self.status.setText("仿真 · 转动轮组和传感器范围均由 Demo 演示。可点击网格表面测量。")

    def _robot_toggle(self):
        self._discard_target()
        self._robot_origin = None
        self._robot_playing = not self._robot_playing
        self._robot_wall = monotonic()
        self.robot_play.setText("暂停关节" if self._robot_playing else "播放关节")
        if self._robot_playing:
            self._robot_timer.start()
        else:
            self._robot_timer.stop()
        self._sync_tracks(force=True)

    def _download(self):
        if self.assets.currentIndex() == 2:
            QDesktopServices.openUrl(QUrl(spatial_gallery.COLLECTION if self.artworks else spatial_gallery.DOWNLOAD))
            return
        if self.assets.currentIndex() == 1:
            QDesktopServices.openUrl(QUrl(spatial_robot.DOWNLOAD))
            return
        QDesktopServices.openUrl(QUrl(data.DOWNLOAD if self.paths else data.DIRECT))

    def _stop_job(self):
        self._poll.stop()
        if self._stop is not None:
            self.destroyed.disconnect(self._cancel_connection)
            self._stop.set()
        if self._job is not None:
            self._job.cancel()
        self._job = self._stop = None

    def _reload(self):
        self._stop_job()
        self.paths = data.sources(self.root)
        self.artworks = spatial_gallery.sources(self.root)
        with QSignalBlocker(self.art):
            self.art.clear()
            self.art.addItems([p.name for p in self.artworks])
        with QSignalBlocker(self.dataset):
            self.dataset.clear()
            self.dataset.addItems([p.stem.split("_", 1)[0].replace("stairs", "室内楼梯") for p in self.paths])
        self._load()

    def _load(self, *_):
        self._stop_job()
        self._resume_load = False
        self.pages.clear()
        self._reset_tracks()
        self.gallery = None
        if self._turning:
            self._toggle_spin()
        self._progress = deque(maxlen=1)
        self._discard_target()
        self._ack_timer.stop()
        self._proposed = None
        self.objects.clear()
        self.replay.clear()
        self.faults.set_current(0, animate=False, emit=False)
        self.sequence = None
        self.view.reset_stream()
        self.stats.clear()
        self.fit.setText("全图")
        self._serial += 1
        self.robot = None
        self._robot_playing = False
        self._robot_timer.stop()
        robot = self.assets.currentIndex() == 1
        gallery = self.assets.currentIndex() == 2
        mapping = not (robot or gallery)
        self.playrow.setVisible(mapping)
        self.track_toggle.setVisible(not gallery)
        self.robotrow.setVisible(robot)
        self.artrow.setVisible(gallery)
        self.angles.set_item_enabled(2, not gallery)
        self.tools.setEnabled(not gallery)
        if gallery:
            self.view.set_tool("select")
        self._context(self.assets.currentIndex())
        self.target.setEnabled(False)
        if gallery:
            self._load_gallery()
            return
        if robot:
            path = self.root / spatial_robot.FILE
            for control in (self.robot_play, self.target, self.confirm, self.discard, self.outcome):
                control.setEnabled(False)
            if not path.is_file():
                self.status.setText(f"将 {path.name} 放入 data/spatial/，然后重新读取。")
                self.view.set_texts({"empty": "下载模型后即可查看关节与传感器"})
                return
            self.view.set_texts({"empty": "正在读取网格与关节…"})
            self.status.setText("本地读取中")
            self._job = _IO.submit(spatial_robot.load, path, ("burger", "waffle_pi")[self.variant.current()])
            if self.isVisible():
                self._poll.start()
            return
        if not self.paths:
            self.status.setText("将下载的 ZIP 放入 data/spatial/，然后重新读取。")
            self.view.set_texts({"empty": "下载公开地图后即可本地浏览"})
            return
        self.view.set_texts({"empty": "正在读取本地地图…"})
        self.status.setText("正在后台读取扫描数据")
        self._stop = Event()
        stop = self._stop
        self._cancel_connection = self.destroyed.connect(lambda *_: stop.set())
        path = self.paths[self.dataset.currentIndex()]
        if self.resolution.current() == 2:
            progress = self._progress
            self._job = _IO.submit(spatial_pages.build, path, cancelled=stop.is_set,
                                   progress=lambda n, total: progress.append((n, total)))
        else:
            self._job = _IO.submit(data.read_sequence, path, full=bool(self.resolution.current()),
                                   cancelled=stop.is_set)
        if self.isVisible():
            self._poll.start()

    def _collect(self):
        if self._progress:
            n, total = self._progress.pop()
            self.status.setText(f"首次建立本地分块索引 · 测站 {n} / {total}")
        if self._job is None or not self._job.done():
            return
        self._poll.stop()
        job, self._job = self._job, None
        try:
            sequence = job.result()
        except (ValueError, OSError, KeyError, EOFError, RuntimeError, ParseError, data.BadZipFile) as exc:
            self.view.set_texts({"empty": "本地数据不可用"})
            self.status.setText(f"读取失败 · {exc}")
            return
        if isinstance(sequence, (spatial_gallery.Gallery, GaussianBlock)):
            self._show_gallery(sequence)
            return
        if isinstance(sequence, spatial_robot.Robot):
            self.robot_play.setEnabled(True)
            self._show_robot(sequence)
            return
        self.sequence = sequence
        self.track_toggle.setEnabled(True)
        if isinstance(sequence, spatial_pages.PagedSequence):
            self.pages.sequence = sequence
        self.replay.load(self.paths[self.dataset.currentIndex()], sequence, self._serial)
        self.view.set_texts({})
        self.view.set_config(height_range=(sequence.bounds[0][2], sequence.bounds[1][2]+1.e-6))
        intensity = sequence.intensity if self.pages.sequence else any(b.intensity is not None for b in sequence.clouds)
        self.color.set_item_enabled(1, intensity)
        if self.color.current() == 1 and not intensity:
            self.color.set_current(0)
        self._reset()
        self.objects.populate()
        self._backend()

    def _page_stats(self):
        if self.pages.sequence is not None:
            self._backend()

    def _backend(self, *_):
        if self.gallery is not None:
            d = self.view.diagnostics()
            info, pages = d["gaussians"], d["pages"]
            api = d.get("capabilities", {}).get("api", self.view.backend)
            n = len(self.artworks)
            if pages:
                warn = "  ·  加载失败" if pages["failures"] else "  ·  容量不足" if pages["exhausted"] else ""
                self.stats.setText(f"已显示 {len(pages['display'])} / {n} 件{warn}\n"
                                   f"驻留 {info['R']:,} 个高斯  ·  {api}")
            else:
                self.stats.setText(f"{info['N']:,} 个高斯  ·  {api}\n本地藏品 {n} 件")
        elif self.sequence is not None:
            info = self.view.diagnostics()
            api = info.get("capabilities", {}).get("api", self.view.backend)
            if (pages := info["pages"]):
                self.stats.setText(f"{pages['total']:,} 点 · {api}\n驻留 {pages['resident']:,} · 当前 {pages['visible']:,}")
            else:
                self.stats.setText(f"{self.sequence.count:,} 点  ·  {len(self.sequence.scans)} 个测站  ·  {api}")
            self.status.setText("模拟回放 · 站间插值    中键旋转    Shift + 中键平移    滚轮定点缩放")

    def _angle(self, mode):
        if self.gallery is not None and mode == 0:
            group = isinstance(self.gallery, spatial_gallery.Gallery)
            span = 3.8 if group else 1.24
            self.view.set_camera(replace(self.view.camera, basis=upright(pi, 0.) if group else upright(2.7, .2),
                                         target=self.gallery.first if group else (0., 0., 0.), pin=None,
                                         camera=0, zoom=1., span=(span, span)))
            return
        if mode == 2 and self.robot is not None:
            center = self.view.pose.translation
            self.view.set_camera(replace(self.view.camera, camera=2, target=(0., 0., .12),
                                         follow_offset=(0., 0., .12), zoom=1., pin=None).follow(center))
            return
        self.view.set_camera(("orbit", "top", "follow")[mode])
        if self.sequence and mode != 2:
            self.view.set_camera(self.view.camera.fitted(*self.sequence.bounds))

    def _angle_changed(self, camera):
        if self._turning and not getattr(self, "_spinning", False):
            self._toggle_spin()
        self.angles.set_current(camera.camera, emit=False)

    def _reset(self):
        self._angle(0)

    def _tool(self, index):
        self.view.set_tool(("select", "measure", "ground")[index])
        self.view.setFocus()

    def _tool_changed(self, key):
        if key != "target":
            self.tools.set_current(("select", "measure", "ground").index(key), emit=False)

    def _color(self, index):
        self.view.set_config(color_mode=("height", "intensity", "mono")[index])

    def _diameter(self, size):
        self.diameter_text.setText(f"{size} px")
        self.view.set_config(point_size=size)

    def _navigation(self, *_):
        self.view.set_navigation(sensitivity=self.sensitivity.current(), reverse_wheel=self.reverse.isChecked())

    def _selection(self, item):
        self.objects.show_hit(item)
        if item is None:
            self.inspect.setText(self._inspect_hint)
        else:
            coords = "  ·  ".join(f"{n:.2f}" for n in item.point)
            name = item.object_id if item.source_id is None else f"{item.object_id}  /  {item.source_id}"
            self.inspect.setText(f"{name}\n{coords} m")

    def _measure(self, result):
        self.inspect.setText(f"空间 {result.distance:.2f} m   平面 {result.horizontal:.2f} m\n高差 {result.delta_z:+.2f} m")

    def showEvent(self, event):
        super().showEvent(event)
        self.replay.activate(True)
        if self._turning:
            self._spin_time = monotonic()
            self._turn.start()
        if self.pages.sequence is not None:
            # 隐藏时已停表。恢复后即使所有页都在缓存中，也要同步一次可见数量。
            self.pages.timer.start()
        if self._robot_playing and self.robot:
            self._robot_wall = monotonic()
            self._robot_timer.start()
        if self._job is not None:
            self._poll.start()
        elif getattr(self, "_resume_load", False):
            self._resume_load = False
            self._load()

    def hideEvent(self, event):
        self._robot_timer.stop()
        self.replay.activate(False)
        self._observing.stop()
        self._turn.stop()
        self.pages.timer.stop()
        if self._job is not None:
            self._stop_job()
            self._resume_load = True
        self._poll.stop()
        super().hideEvent(event)


def create_page():
    return make_page("SpatialView 空间视图（EXP）",
                     "用实测激光扫描浏览三维环境。中键单击锁定旋转中心，按 C 解除，按 R 复位。",
                     [SpatialWorkbench()])
