# -*- coding: utf-8 -*-
"""可复制的媒体控件示例，素材和时钟均属于示例宿主。"""


def video_viewer():
    """向检视器提交带时间戳的视频帧，读取原始素材坐标。

    点击画面查看像素、UV、帧号和时间。滚轮围绕指针缩放，中键拖动平移。选择蒙版节点可拖动路径，支持打开本地图片取样。

    演示由宿主绘制逐帧编号的测试源。播放时若按下与释放之间换帧，请暂停后重新取点。"""
    from fractions import Fraction
    from math import cos, sin, tau
    from dataclasses import replace
    from PySide6.QtCore import QTimer, QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPolygonF
    from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit import LIGHT, T, set_font
    from InstructionX_UIKit.components import Button, ComboBox, VideoViewer, DoubleSpinBox, CheckBox
    from InstructionX_UIKit.media import MediaFrame, MediaTime, MediaMask

    class Preview(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(1000, 620)
            self.number = 756
            self.epoch = 0
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.setInterval(17)
            self.timer.timeout.connect(self.next_frame)
            self.viewer = VideoViewer(self)
            self.viewer.setMinimumHeight(T("layout.control.h.md") * 17)
            self.viewer.pointer_clicked.connect(self.inspect)
            self.viewer.activity_changed.connect(self.activity)
            self.viewer.set_source_label("远山 · 编号测试源")
            self.play = Button("播放", variant="primary", parent=self)
            self.play.clicked.connect(self.toggle)
            self.step = Button("下一帧", parent=self)
            self.step.clicked.connect(self.next_frame)
            load = Button("打开图片", parent=self)
            load.clicked.connect(self.open_image)
            reset = Button("复位", parent=self)
            reset.clicked.connect(self.reset)
            self.readout = QLabel("暂停画面后点击任意位置，可读取原片坐标。", self)
            self.readout.setWordWrap(True)
            self.readout.setTextFormat(Qt.PlainText)
            set_font(self.readout, "sm")
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(T("layout.inline.gap"))
            layout.addWidget(self.viewer, 1)
            actions = QHBoxLayout()
            actions.setSpacing(T("layout.inline.gap"))
            for button in (self.play, self.step, load, reset):
                actions.addWidget(button)
            actions.addStretch()
            layout.addLayout(actions)
            layout.addWidget(self.readout)
            tools = QHBoxLayout()
            tools.setSpacing(T("layout.inline.gap"))
            self.tools = ComboBox(["指针取样", "蒙版节点", "钢笔", "矩形", "椭圆", "平移"], parent=self)
            self.tools.setAccessibleName("画面工具")
            self.commit = Button("提交路径", variant="primary", parent=self)
            self.cancel = Button("取消", parent=self)
            self.undo = Button("撤销", parent=self)
            self.feather = DoubleSpinBox(0, 120, 12, 2, 0, " px", parent=self)
            self.feather.setAccessibleName("羽化半径")
            self.invert = CheckBox("反相", parent=self)
            self.combine = ComboBox(["相加", "相减", "相交"], parent=self)
            self.combine.setAccessibleName("蒙版合成")
            self.history, self.revision = [], 0
            self.mask_bar = QWidget(self)
            self.mask_bar.setLayout(tools)
            self.mask_options = QWidget(self)
            props = QHBoxLayout(self.mask_options)
            props.setContentsMargins(0, 0, 0, 0)
            props.setSpacing(T("layout.inline.gap"))
            tools.setContentsMargins(0, 0, 0, 0)
            for widget in (self.tools, self.commit, self.cancel, self.undo):
                tools.addWidget(widget)
            tools.addStretch()
            for widget in (QLabel("羽化", self.mask_options), self.feather, self.invert, self.combine):
                props.addWidget(widget)
            props.addStretch()
            layout.addWidget(self.mask_bar)
            layout.addWidget(self.mask_options)
            self.mask_options.hide()
            self.tools.currentIndexChanged.connect(self.select_tool)
            self.commit.clicked.connect(self.submit_mask)
            self.cancel.clicked.connect(self.viewer.cancel_edit)
            self.undo.clicked.connect(self.undo_mask)
            self.feather.editingFinished.connect(self.update_mask)
            self.invert.clicked.connect(self.update_mask)
            self.combine.activated.connect(self.update_mask)
            self.viewer.mask_edit_requested.connect(self.apply_mask)
            self.viewer.mask_selection_changed.connect(self.selected_mask)
            self.viewer.mask_previewed.connect(self.preview_mask)
            self.active_id = None
            self.undo.setEnabled(False)
            self.commit.hide()
            self.cancel.hide()
            self.background = self.landscape()
            self.colors = [QColor(LIGHT["color."+key]) for key in ("bg.base", "text.primary", "warning")]
            self.playing = False
            self.present()

        def select_tool(self, index):
            tool = ("pick", "mask", "pen", "rectangle", "ellipse", "pan")[index]
            if self.playing:
                self.toggle()
            editing = tool not in ("pick", "pan")
            current = self.viewer.displayed_frame
            self.play.setEnabled(not editing and current is not None and current.source_id == "mountains")
            self.step.setEnabled(self.play.isEnabled())
            self.viewer.set_tool(tool)
            self.viewer.set_mask_options(visible=editing)
            self.viewer.set_controls(True, inspector=not editing)
            self.mask_options.setVisible(editing)
            self.commit.setVisible(editing)
            self.cancel.setVisible(editing)
            self.viewer.set_title("蒙版编辑" if editing else "实时预览")
            if tool == "mask" and not self.viewer.masks() and self.viewer.displayed_frame:
                w, h = self.viewer.displayed_frame.source_size
                nodes = [(w*(0.53+0.23*cos(i*tau/19)), h*(0.50+0.35*sin(i*tau/19))) for i in range(19)]
                path = MediaMask(nodes, feather_px=12, label="示例路径")
                self.viewer.set_masks([path], revision=self.revision)
                self.selected_mask(path.id, None)
            self.readout.setText("拖动节点调整轮廓，双击曲线插入节点。新建闭合路径后点击提交。"
                                 if editing else "点击画面读取原始坐标。")

        def preview_mask(self, edit):
            self.readout.setText(f"当前路径有 {len(edit.after.nodes)} 个节点，尚未提交。")

        def selected_mask(self, mask_id, node_id):
            self.active_id = mask_id
            path = next((p for p in self.viewer.masks() if p.id == mask_id), None)
            if path:
                self.feather.setValue(path.feather_px)
                self.invert.setChecked(path.inverted)
                self.combine.setCurrentIndex(("add", "subtract", "intersect").index(path.combine))

        def update_mask(self):
            path = next((p for p in self.viewer.masks() if p.id == self.active_id), None)
            if path and not self.viewer.mask_draft():
                self.viewer.request_mask(replace(path, feather_px=self.feather.value(),
                    inverted=self.invert.isChecked(), combine=("add", "subtract", "intersect")[self.combine.currentIndex()]))

        def submit_mask(self):
            if not self.viewer.commit_mask():
                self.readout.setText("选择钢笔绘制闭合路径，或用矩形、椭圆工具拖出新轮廓。")

        def apply_mask(self, edit):
            if self.revision != edit.base_revision:
                self.viewer.reject_edit(edit.operation_id, "版本已更新")
                return
            before = self.viewer.masks()
            self.history = (self.history+[before])[-64:]
            paths = [edit.after if p.id == edit.after.id else p for p in before]
            if edit.before is None:
                paths.append(edit.after)
            self.revision += 1
            self.viewer.set_masks(paths, revision=self.revision, operation_id=edit.operation_id)
            self.selected_mask(edit.after.id, None)
            self.undo.setEnabled(True)
            self.readout.setText(f"已提交第 {self.revision} 次编辑，共 {len(paths)} 条路径。")

        def undo_mask(self):
            if self.history:
                self.revision += 1
                paths = self.history.pop()
                self.viewer.set_masks(paths, revision=self.revision)
                self.selected_mask(paths[-1].id if paths else None, None)
                self.undo.setEnabled(bool(self.history))
                self.readout.setText("已恢复上一次提交前的路径。")

        def landscape(self):
            # 从主题色生成一张固定的测试底片，切换界面主题时不重着色。
            image = QImage(1280, 720, QImage.Format_RGBA8888)
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
            sky = QLinearGradient(0, 0, 0, 720)
            blue = QColor(LIGHT["color.primary"])
            gold = QColor(LIGHT["color.warning"])
            ink = QColor(LIGHT["color.text.primary"])
            sky.setColorAt(0, blue.darker(156))
            sky.setColorAt(0.40, gold.lighter(170))
            sky.setColorAt(0.62, gold)
            sky.setColorAt(1, blue)
            p.fillRect(image.rect(), sky)
            p.setPen(Qt.NoPen)
            for i in range(7, 0, -1):
                light = gold.lighter(190)
                light.setAlpha(250 if i == 1 else 17)
                p.setBrush(light)
                p.drawEllipse(QPointF(904, 267), 42+i*16, 42+i*16)
            for i in range(7):
                steps = [QPointF(0, 720)]
                for x in range(0, 1281, 2):
                    y = (286+54*i + 62*sin(x/163+1.7*i) + 29*cos(x/87+0.67*i)
                         + 16*sin(x/37+i) + 6*cos(x/13+i*6) + 2*sin(x/4))
                    steps.append(QPointF(x, y))
                steps.append(QPointF(1280, 720))
                color = blue.darker(118+i*18)
                color.setAlpha(66+i*28)
                p.setBrush(color)
                p.drawPolygon(QPolygonF(steps))
            p.setBrush(ink)
            p.drawRect(0, 0, 112, 12)
            p.drawRect(1268, 636, 12, 84)
            p.end()
            return image

        def present(self):
            image = self.background.copy()
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(self.colors[0])
            label = f"1280 × 720  /  代理帧  {self.number:05d}"
            font = p.font()
            font.setPixelSize(T("font.title.lg"))
            p.setFont(font)
            p.drawRoundedRect(26, 30, p.fontMetrics().horizontalAdvance(label) + 44, 48, 8, 8)
            p.setPen(self.colors[1])
            p.drawText(48, 61, label)
            p.setPen(Qt.NoPen)
            p.setBrush(self.colors[2])
            p.drawEllipse(QPointF(60+(self.number*3)%1160, 488+50*sin(self.number/32)), 15, 15)
            p.end()
            frame = MediaFrame(image, "mountains", self.number, MediaTime.from_frames(self.number, 60),
                               epoch=self.epoch, source_size=(3840, 2160), duration=Fraction(1, 60))
            self.viewer.set_frame(frame)

        def next_frame(self):
            self.number = (self.number+1) % 1920
            self.present()

        def toggle(self):
            self.playing = not self.playing
            self.play.setText("暂停" if self.playing else "播放")
            self.activity(self.viewer.isVisible())

        def activity(self, active):
            if active and self.playing:
                self.timer.start()
            else:
                self.timer.stop()

        def reset(self):
            if self.playing:
                self.toggle()
            self.tools.setCurrentIndex(0)
            self.history.clear()
            self.revision = 0
            self.viewer.set_masks((), reset=True)
            self.undo.setEnabled(False)
            self.viewer.set_view(fit="contain", zoom=1, pan=(0, 0))
            self.viewer.set_source_label("远山 · 编号测试源")
            self.number = 756
            self.epoch += 1
            self.play.setEnabled(True)
            self.step.setEnabled(True)
            self.readout.setText("点击画面取点。")
            self.present()

        def open_image(self):
            from pathlib import Path
            name, _ = QFileDialog.getOpenFileName(self, "选择图片", "", "图片 (*.png *.jpg *.jpeg *.bmp *.webp)")
            if not name:
                return
            image = QImage(name)
            if image.isNull():
                self.readout.setText("无法读取所选图片，原有画面已保留。")
                return
            self.reset()
            self.viewer.set_source_label(Path(name).name)
            self.viewer.set_frame(image, source_id="image", epoch=self.epoch)
            self.play.setEnabled(False)
            self.step.setEnabled(False)

        def inspect(self, hit):
            self.readout.setText(f"源像素 {hit.pixel}    UV ({hit.uv[0]:.4f}, {hit.uv[1]:.4f})    "
                                 f"帧 {hit.frame_id}    PTS {float(hit.pts):.3f} s    视图 {hit.view_revision}")

    return Preview()

def clip_inspector():
    """按属性定义编辑选中片段，可以同时对多个实例做相对调整。

    选中两个镜头，将缩放增量设为 5。观察 80% 和 110% 分别变成 85% 和 115%，再试一次撤销。

    选区、画面、动画时间和历史归宿主管理。向检查器回填数据时不会再次请求修改。"""
    from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QHBoxLayout
    from InstructionX_UIKit import T
    from InstructionX_UIKit.components import Button, ClipInspector, SegmentedControl, VideoViewer
    from InstructionX_UIKit.media import ClipParameter
    from PySide6.QtGui import QImage, QColor, QPainter
    from PySide6.QtCore import Qt, QRectF

    class Example(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(940, 468)
            self.revision, self.keys, self.history = 0, {}, []
            self.data = {"A": {"scale": 80, "x": 96, "y": -54, "rotation": 0},
                         "B": {"scale": 110, "x": 0, "y": 0, "rotation": 0}}
            self.inspector = ClipInspector(self)
            self.inspector.set_schema([
                ClipParameter("scale", "缩放", 1, 240, 1, "%", 100, True),
                ClipParameter("x", "水平偏移", -1920, 1920, 1, " px", 0, True),
                ClipParameter("y", "垂直偏移", -1080, 1080, 1, " px", 0, True),
                ClipParameter("rotation", "旋转", -360, 360, 1, "°", 0, True),
            ])
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(T("layout.inline.gap"))
            bar = QHBoxLayout()
            self.selected = SegmentedControl(["镜头 A", "镜头 B", "两个镜头"], current=2, parent=self)
            self.selected.currentChanged.connect(self.select)
            self.back = Button("撤销", parent=self)
            self.back.clicked.connect(self.undo)
            bar.addWidget(self.selected)
            bar.addStretch()
            bar.addWidget(self.back)
            layout.addLayout(bar)
            body = QHBoxLayout()
            body.setSpacing(T("layout.gutter"))
            self.video = VideoViewer(controls=False, parent=self)
            self.video.setMinimumHeight(T("layout.control.h.md")*8)
            self.video.set_frame(self.picture(), source_size=(3840, 2160))
            body.addWidget(self.video, 3)
            body.addWidget(self.inspector, 2)
            self.body = body
            layout.addLayout(body, 1)
            self.note = QLabel(self)
            self.note.setWordWrap(True)
            layout.addWidget(self.note)
            self.inspector.parameter_previewed.connect(self.preview)
            self.inspector.cancelled.connect(self.refresh)
            self.inspector.parameter_requested.connect(self.apply)
            self.inspector.key_requested.connect(self.apply)
            self.select()

        def picture(self):
            image = QImage(960, 540, QImage.Format_RGBA8888)
            image.fill(QColor(T("color.primary")))
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(T("color.primary.subtle")))
            painter.drawEllipse(QRectF(284, 82, 392, 392))
            painter.setBrush(QColor(T("color.warning")))
            painter.drawEllipse(QRectF(380, 178, 200, 200))
            painter.end()
            return image

        def resizeEvent(self, event):
            from PySide6.QtWidgets import QBoxLayout
            self.body.setDirection(QBoxLayout.TopToBottom if self.width() < 660 else QBoxLayout.LeftToRight)
            super().resizeEvent(event)

        def select(self):
            self.ids = (("A",), ("B",), ("A", "B"))[self.selected.current()]
            self.inspector.set_selection(self.ids)
            self.refresh()

        def preview(self, edit):
            row = self.data[self.ids[0]].copy()
            if edit.kind == "parameter":
                row[edit.context["path"]] = edit.after[0]
            self.show_transform(row)

        def show_transform(self, row):
            from PySide6.QtGui import QTransform
            transform = QTransform()
            transform.translate(1920+row["x"], 1080+row["y"])
            transform.rotate(row["rotation"])
            transform.scale(row["scale"]/100, row["scale"]/100)
            transform.translate(-1920, -1080)
            self.video.set_view(transform=(transform.m11(), transform.m12(), transform.m21(),
                                           transform.m22(), transform.dx(), transform.dy()))

        def apply(self, edit):
            from copy import deepcopy
            if edit.base_revision != self.revision:
                self.inspector.reject_edit(edit.operation_id, "请重新选择镜头")
                return
            self.history = (self.history+[deepcopy((self.data, self.keys))])[-64:]
            path = edit.context["path"]
            for name, value in zip(edit.targets, edit.after):
                if edit.kind == "parameter":
                    self.data[name][path] = value
                elif edit.context["action"] == "remove":
                    self.keys.pop((name, path), None)
                else:
                    self.keys[name, path] = (edit.context["time"], value)
            self.revision += 1
            self.refresh()

        def undo(self):
            if self.history:
                self.data, self.keys = self.history.pop()
                self.revision += 1
                self.refresh()

        def refresh(self, *_):
            self.inspector.set_values(self.data, revision=self.revision)
            self.inspector.set_key_context(time=240, keys={key: value for (clip, key), value in self.keys.items()
                                                           if clip == self.ids[0]})
            self.show_transform(self.data[self.ids[0]])
            self.back.setEnabled(bool(self.history))
            self.note.setText(f"缩放    A  {self.data['A']['scale']:g}%    B  {self.data['B']['scale']:g}%"
                              f"        局部帧 240    已写入 {len(self.keys)} 个关键帧")

    return Example()


def media_transport():
    """用宿主的模拟时钟控制逐帧播放、定位和区间循环。

    选择区间后播放，观察 12 至 20 秒的循环。拖动滑杆预览位置，松开后由宿主确认。切换播放速度可观察读数变化。

    示例没有解码器和声音输出，关闭了音量和全屏。项目时钟、播放行为和快捷键均由使用者提供。"""
    from time import perf_counter
    from fractions import Fraction
    from PySide6.QtCore import Qt, QTimer
    from InstructionX_UIKit.components import MediaTransport

    class ClockDemo(MediaTransport):
        def __init__(self):
            super().__init__()
            self.resize(824, 312)
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.setInterval(16)
            self.timer.timeout.connect(self.tick)
            self.speed = Fraction(1)
            self.set_capabilities(("play", "pause", "stop", "seek", "step", "mode", "speed"))
            self.set_state(length=1920, frame_rate=60, position=756, mode="repeat",
                           loop_span=(720, 1200), name="序列 01  /  模拟时钟")
            self.command_requested.connect(self.confirm)
            self.activity_changed.connect(self.subscribe)
            self.reset_clock()

        def reset_clock(self):
            self.anchor = self.position()
            self.started = perf_counter()

        def subscribe(self, active):
            if active and self.is_playing():
                self.tick()
                if self.is_playing():
                    self.timer.start()
            else:
                self.timer.stop()

        def tick(self):
            delta = int((perf_counter()-self.started)*60*self.speed)
            frame = self.anchor + delta
            if self.mode() == "section":
                a, b = self.loop_span()
                frame = a + (frame-a) % (b-a)
            elif self.mode() == "repeat":
                frame %= 1920
            elif frame >= 1920:
                self.timer.stop()
                self.set_position(1919, playing=False, status="ended")
                return
            self.set_position(frame)

        def confirm(self, cmd):
            frame, playing = self.position(), self.is_playing()
            if cmd.kind == "speed":
                self.speed = cmd.value
            elif cmd.kind == "play":
                playing = True
                if self.mode() == "section" and not 720 <= frame < 1200:
                    frame = 720
                elif frame == 1919:
                    frame = 0
            elif cmd.kind in ("pause", "stop"):
                playing = False
                if cmd.kind == "stop":
                    frame = 0
            elif cmd.kind in ("seek", "step"):
                frame = cmd.value if cmd.kind == "seek" else frame+cmd.value
                playing = False
            self.acknowledge(cmd, frame=frame, playing=playing)
            self.reset_clock()
            self.subscribe(self.isVisible())

    return ClockDemo()


def media_timeline():
    """用时间轴控制全局视野、播放头和独立循环范围。

    拖动上方窗口平移或拉伸，滚轮围绕指针缩放。拖动入出点之间的带状区域设置循环，拖动刻度定位。可在输入框填写帧号并按回车确认。

    这段模拟序列由示例宿主提供幅度概览和时钟回执。项目从第 0 帧开始，循环右端不参与播放。"""
    from math import sin
    from InstructionX_UIKit.components import MediaTimeline

    timeline = MediaTimeline()
    timeline.resize(864, 380)
    timeline.set_timebase(60, sample_rate=48000)
    timeline.set_bounds(0, 32)
    timeline.set_window(8, 24)
    timeline.set_position(960)
    timeline.set_loop((720, 1200))
    timeline.set_overview(abs(sin(i*.48)*.52+sin(i*.14)*.34) for i in range(420))
    timeline.seek_requested.connect(lambda cmd: timeline.set_position(cmd.value, request=cmd))
    timeline.loop_requested.connect(lambda cmd: timeline.set_loop(cmd.value, request=cmd))
    return timeline
