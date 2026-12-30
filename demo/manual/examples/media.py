# -*- coding: utf-8 -*-
"""可复制的媒体控件示例，素材和时钟均属于示例宿主。"""


def video_viewer():
    """向检视器提交带时间戳的视频帧，读取原始素材坐标。

    点击画面查看像素、UV、帧号和时间。滚轮围绕指针缩放，中键拖动平移。再次点击当前适配模式可复位，view_revision 可核对取点版本。选择蒙版节点可拖动路径、在属性栏输入坐标和切线，也可打开裁切变换调整构图。

    演示由宿主绘制逐帧编号的测试源。播放时若按下与释放之间换帧，请暂停后重新取点。"""
    from fractions import Fraction
    from math import cos, sin, tau
    from dataclasses import replace
    from PySide6.QtCore import QSignalBlocker, QTimer, QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPolygonF
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit import LIGHT, T, set_font
    from InstructionX_UIKit.components import Button, ComboBox, VideoViewer
    from InstructionX_UIKit.media import MediaFrame, MediaTime, MediaMask, MediaTransform, ComparisonFrame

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
            for button in (self.play, self.step, reset):
                actions.addWidget(button)
            actions.addStretch()
            layout.addLayout(actions)
            layout.addWidget(self.readout)
            tools = QHBoxLayout()
            tools.setSpacing(T("layout.inline.gap"))
            self.tools = ComboBox(["指针取样", "蒙版节点", "钢笔", "矩形", "椭圆", "平移", "裁切变换", "双帧对比"], parent=self)
            self.tools.setAccessibleName("画面工具")
            self.cancel = Button("取消", parent=self)
            self.undo = Button("撤销", parent=self)
            self.history, self.revision = [], 0
            self.mask_bar = QWidget(self)
            self.mask_bar.setLayout(tools)
            tools.setContentsMargins(0, 0, 0, 0)
            for widget in (self.tools, self.cancel, self.undo):
                tools.addWidget(widget)
            tools.addStretch()
            layout.addWidget(self.mask_bar)
            self.tools.currentIndexChanged.connect(self.select_tool)
            self.cancel.clicked.connect(self.viewer.cancel_edit)
            self.undo.clicked.connect(self.undo_mask)
            self.transform_history = []
            self.viewer.transform_requested.connect(self.apply_transform)
            self.viewer.backend_changed.connect(self.backend_changed)
            self.viewer.reference_requested.connect(self.release_reference)
            self.viewer.sample_requested.connect(self.sample_pair)
            self.viewer.mask_edit_requested.connect(self.apply_mask)
            self.viewer.mask_stack_requested.connect(self.apply_mask)
            self.tracking = Button("模拟跟踪结果", parent=self)
            self.tracking.clicked.connect(self.offer)
            self.tracking.hide()
            tools.insertWidget(1, self.tracking)
            self.viewer.mask_previewed.connect(self.preview_mask)
            self.undo.setEnabled(False)
            self.cancel.hide()
            self.background = self.landscape()
            self.colors = [QColor(LIGHT["color."+key]) for key in ("bg.base", "text.primary", "warning")]
            self.viewer.add_frame_layer(self.number_layer, bounds=self.badge)
            self.playing = False
            self.present()

        def select_tool(self, index):
            tools = ("pick", "mask", "pen", "rectangle", "ellipse", "pan", "crop", "compare")
            tool = tools[index]
            if self.keep_path():
                with QSignalBlocker(self.tools):
                    self.tools.setCurrentIndex(tools.index(self.viewer.tool))
                return
            if self.playing:
                self.toggle()
            editing = tool not in ("pick", "pan")
            self.tracking.setVisible(tool in ("pen", "mask", "rectangle", "ellipse"))
            current = self.viewer.displayed_frame
            self.play.setEnabled(not editing and current is not None and current.source_id == "mountains")
            self.step.setEnabled(self.play.isEnabled())
            if tool == "compare" and current:
                if current.source_id == "mountains":
                    current = replace(current, image=self.background)
                gray = current.image.convertToFormat(QImage.Format_Grayscale8)
                self.original = ComparisonFrame(replace(current, image=gray), "黑白参考", "srgb", "sRGB")
                self.color = ComparisonFrame(current, "原片", "srgb", "sRGB")
                self.viewer.set_pair(self.original, self.color)
                self.viewer.set_split(.44)
                self.viewer.set_title("画面对比")
                self.cancel.hide()
                self.undo.setEnabled(False)
                self.readout.setText("拖动分隔线，双击回中。切换并排、差值或点击画面检查两侧像素。")
                return
            self.viewer.set_tool("pick" if tool == "compare" else tool)
            if tool == "crop":
                self.viewer.set_title("素材变换")
                self.viewer.set_mask_options(visible=False)
                self.cancel.show()
                self.undo.setEnabled(bool(self.transform_history))
                self.readout.setText("拖动角点、锚点和旋转柄，点击应用后切回指针取样查看裁切结果。")
                if not self.transform_history and current and current.source_id == "mountains":
                    self.viewer.preview_transform(MediaTransform((500, 196, 3072, 1728)))
                return
            self.undo.setEnabled(bool(self.history))
            self.viewer.set_mask_options(visible=editing)
            self.viewer.set_controls(True, inspector=True)
            self.cancel.hide()
            self.viewer.set_title("蒙版编辑" if editing else "实时预览")
            if tool == "mask" and not self.viewer.masks() and self.viewer.displayed_frame:
                w, h = self.viewer.displayed_frame.source_size
                nodes = [(w*(0.53+0.23*cos(i*tau/19)), h*(0.50+0.35*sin(i*tau/19))) for i in range(19)]
                path = MediaMask(nodes, feather_px=12, expand_px=2, label="远山轮廓")
                self.viewer.set_masks([path], revision=self.revision)
                self.viewer.select_node(path.id, path.nodes[6].id)
            self.readout.setText("拖动调整轮廓，双击曲线插点。也可在节点页输入坐标和切线，再提交整条路径。"
                                 if editing else "点击画面读取原始坐标。")

        def keep_path(self):
            if self.viewer.mask_draft() is None:
                return False
            self.readout.setText("请先在属性栏提交或取消当前路径，也可以继续编辑。")
            return True

        def preview_mask(self, edit):
            self.readout.setText(f"当前路径有 {len(edit.after.nodes)} 个节点，尚未提交。")

        def offer(self):
            token = self.viewer.begin_mask_tracking()
            if not token:
                self.readout.setText("先确认一条路径，再模拟收到跟踪结果。")
                return
            def shift(m):
                w, h = self.viewer.displayed_frame.source_size
                return replace(m, nodes=tuple(replace(n, point=(n.point[0]*.95+w*.04, n.point[1]*.95+h*.02))
                                              for n in m.nodes))
            paths = tuple(shift(m) if not m.locked else m for m in token.before)
            if self.viewer.offer_mask_result(token, paths):
                self.readout.setText("已模拟跟踪结果，可保留手工修改，或选择载入结果。")

        def apply_mask(self, edit):
            if self.revision != edit.base_revision:
                self.viewer.reject_edit(edit.operation_id, "版本已更新")
                return
            before = self.viewer.masks()
            self.history = (self.history+[before])[-64:]
            if edit.kind == "masks":
                paths = edit.after
            else:
                paths = [edit.after if p.id == edit.after.id else p for p in before]
                if edit.before is None:
                    paths.append(edit.after)
            self.revision += 1
            self.viewer.set_masks(paths, revision=self.revision, operation_id=edit.operation_id)
            self.undo.setEnabled(True)
            self.readout.setText(f"已提交第 {self.revision} 次编辑，共 {len(paths)} 条路径。")

        def release_reference(self, request, current, old):
            self.viewer.set_pair(self.original, current, request_id=request)

        def sample_pair(self, side, hits):
            self.readout.setText("    ".join(f"{hit.side}  原片像素 {hit.pixel}" for hit in hits))

        def backend_changed(self, backend):
            self.readout.setText("已恢复 GPU 画面。" if backend == "rhi" else "当前使用软件绘制，可点击重试 GPU。")

        def apply_transform(self, edit):
            if self.viewer.set_transform(edit.after, revision=edit.base_revision+1,
                                         operation_id=edit.operation_id):
                self.transform_history.append(edit.before)
                del self.transform_history[:-32]
                self.undo.setEnabled(True)
                self.readout.setText("构图已应用，可切换到指针取样或蒙版节点。")

        def undo_mask(self):
            if self.keep_path():
                return
            if self.viewer.tool == "crop":
                if self.transform_history:
                    self.viewer.set_transform(self.transform_history.pop(), reset=True)
                    self.undo.setEnabled(bool(self.transform_history))
                return
            if self.history:
                self.revision += 1
                paths = self.history.pop()
                self.viewer.set_masks(paths, revision=self.revision)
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

        def badge(self, mapping):
            if mapping.frame.source_id != "mountains" or self.viewer.tool == "crop":
                return QRectF()
            area = mapping.bounds.intersected(QRectF(self.viewer.viewport().rect()))
            if area.width() < 258 or area.height() < 52:
                return QRectF()
            return QRectF(area.x()+12, area.y()+12, 232, 30)

        def number_layer(self, p, mapping):
            r = self.badge(mapping)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(self.colors[0])
            p.drawRoundedRect(r, T("radius.sm"), T("radius.sm"))
            p.setPen(self.colors[1])
            p.drawText(r, Qt.AlignCenter, f"1280 × 720  /  代理帧  {mapping.frame.frame_id:05d}")

        def present(self):
            image = self.background.copy()
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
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
            if self.keep_path():
                return
            if self.playing:
                self.toggle()
            self.tools.setCurrentIndex(0)
            self.history.clear()
            self.revision = 0
            self.transform_history.clear()
            self.viewer.clear()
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

        def inspect(self, hit):
            self.readout.setText(f"源像素 {hit.pixel}    UV ({hit.uv[0]:.4f}, {hit.uv[1]:.4f})    "
                                 f"帧 {hit.frame_id}    PTS {float(hit.pts):.3f} s    视图 {hit.view_revision}")

    return Preview()

def clip_inspector():
    """按属性定义编辑选中片段。视频、检查器和关键帧编辑器读取同一组局部参数。

    选中两个镜头，将缩放增量设为 5。观察 80% 和 110% 分别变成 85% 和 115%。尝试写入关键帧，再拖动曲线上的点或切换片段起点。

    选区、源画面、局部时间和历史归宿主管理。属性拖动只预览，松手提交后才写入历史。曲线按片段局部帧取样，移动整段时不改局部时刻。
    """
    from dataclasses import replace
    from PySide6.QtCore import Qt, QSignalBlocker
    from PySide6.QtGui import QColor, QImage, QPainter, QTransform
    from PySide6.QtWidgets import QBoxLayout, QWidget, QLabel, QVBoxLayout, QHBoxLayout, QSizePolicy
    from InstructionX_UIKit import T, LIGHT, set_font
    from InstructionX_UIKit.components import Button, ClipInspector, KeyframeEditor, SegmentedControl, Slider, VideoViewer
    from InstructionX_UIKit.media import ClipParameter, KeyCurve, Keyframe, MediaFrame

    class Example(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(970, 526)
            self.revision, self.history, self.origin = 0, [], 240
            self.fields = (
                ClipParameter("scale", "缩放", 1, 240, 1, "%", 100, True, group="画面"),
                ClipParameter("x", "水平偏移", -1920, 1920, 1, " px", 0, True, group="画面"),
                ClipParameter("y", "垂直偏移", -1080, 1080, 1, " px", 0, True, group="画面"),
                ClipParameter("rotation", "旋转", -360, 360, 1, "°", 0, True, group="画面"),
                ClipParameter("opacity", "不透明度", 0, 100, 1, "%", 100, True, group="混合"),
            )
            self.curves = {}
            for name, scale in (("A", 80), ("B", 110)):
                for field in self.fields:
                    points = (Keyframe("fade", 45, 65), Keyframe("full", 165, 100)) if field.path == "opacity" else ()
                    base = scale if field.path == "scale" else (96 if name == "A" and field.path == "x" else field.default)
                    self.curves[name, field.path] = KeyCurve(name, field, points, base, "clip", self.origin)
            self.inspector = ClipInspector(self)
            self.inspector.set_schema(self.fields)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(T("layout.inline.gap"))
            toolbar = QWidget(self)
            toolbar.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            bar = self.bar = QHBoxLayout(toolbar)
            bar.setContentsMargins(0, 0, 0, 0)
            bar.setSpacing(T("layout.inline.gap"))
            self.selected = SegmentedControl(["镜头 A", "镜头 B", "两个镜头"], current=2, parent=self)
            self.selected.setAccessibleName("选中镜头")
            self.selected.currentChanged.connect(self.select)
            self.back = Button("撤销", parent=self)
            self.back.clicked.connect(self.undo)
            self.move = Button("移至项目帧 420", parent=self)
            self.move.clicked.connect(self.relocate)
            self.toggle = Button("显示曲线", parent=self)
            self.toggle.setCheckable(True)
            self.toggle.toggled.connect(self.expand)
            bar.addWidget(self.selected)
            actions = QHBoxLayout()
            actions.setSpacing(T("layout.inline.gap"))
            actions.addStretch(1)
            for b in (self.move, self.toggle, self.back):
                actions.addWidget(b)
            bar.addLayout(actions, 1)
            layout.addWidget(toolbar)
            body = self.body = QHBoxLayout()
            body.setSpacing(T("layout.gutter"))
            self.video = VideoViewer(controls=False, parent=self)
            self.video.setMinimumHeight(T("layout.control.h.md")*8)
            self.stills = {key: _media_still((960, 540), 240, i) for i, key in enumerate(("A", "B"))}
            self._cache = None
            body.addWidget(self.video, 3)
            body.addWidget(self.inspector, 2)
            layout.addLayout(body, 1)
            self.playhead = Slider(minimum=0, maximum=359, value=240, parent=self)
            self.playhead.setAccessibleName("片段局部帧")
            self.playhead.valueChanged.connect(self.scrub)
            layout.addWidget(self.playhead)
            self.note = QLabel(self)
            self.note.setTextFormat(Qt.PlainText)
            self.note.setWordWrap(True)
            set_font(self.note, "sm")
            layout.addWidget(self.note)
            self.keys = KeyframeEditor(self)
            self.keys.hide()
            layout.addWidget(self.keys)
            self.inspector.parameter_previewed.connect(self.preview)
            self.inspector.cancelled.connect(self.restore_picture)
            self.inspector.edit_rejected.connect(self.restore_picture)
            self.inspector.parameter_requested.connect(self.apply)
            self.inspector.key_requested.connect(self.apply)
            self.inspector.parameter_selected.connect(self.pick_path)
            self.keys.curve_changed.connect(self.pick_curve)
            self.keys.active_key_changed.connect(self.pick_key)
            self.keys.keys_requested.connect(self.apply_curve)
            self.keys.keys_previewed.connect(self.preview_curve)
            self.keys.cancelled.connect(self.restore_picture)
            self.keys.edit_rejected.connect(self.restore_picture)
            self.select()

        def resizeEvent(self, event):
            direction = QBoxLayout.TopToBottom if self.width() < 660 else QBoxLayout.LeftToRight
            self.bar.setDirection(direction)
            self.body.setDirection(direction)
            super().resizeEvent(event)

        def expand(self, on):
            self.keys.setVisible(on)
            self.toggle.setText("收起曲线" if on else "显示曲线")

        def select(self):
            self.ids = (("A",), ("B",), ("A", "B"))[self.selected.current()]
            self.inspector.set_selection(self.ids)
            self.refresh()

        def pick_curve(self, name, path):
            self.inspector.select_parameter(path)
            self.mark_keys()

        def pick_path(self, path):
            self.keys.select_curve(self.ids[0], path)
            self.mark_keys()

        def pick_key(self, ids, path, name):
            if not ids:
                return
            curve = self.curves[name, path]
            k = next(k for k in curve.keys if k.id == ids[-1])
            with QSignalBlocker(self.playhead):
                self.playhead.setValue(k.frame)
            self.scrub(keep_selection=True)

        def mark_keys(self):
            c = self.keys.curve()
            if c:
                self.keys.select_keys(tuple(k.id for k in c.keys if k.frame == self.playhead.value()))

        def values(self, name, local, draft=None):
            row = {f.path: self.curves[name, f.path].sample(local) for f in self.fields}
            if draft:
                row[draft.parameter.path] = draft.sample(local)
            return row

        def preview(self, edit):
            row = self.values(self.ids[0], self.playhead.value())
            row[edit.context["path"]] = edit.after[0]
            self.show_transform(row)

        def preview_curve(self, edit):
            self.show_transform(self.values(self.ids[0], self.playhead.value(), edit.after))

        def restore_picture(self, *_):
            self.show_transform(self.values(self.ids[0], self.playhead.value()))

        def show_transform(self, row):
            local, name = self.playhead.value(), self.ids[0]
            cache = name, local, self.origin, row["opacity"], self.revision
            if self._cache != cache:
                self._cache = cache
                image = QImage(960, 540, QImage.Format_RGBA8888)
                image.fill(QColor(LIGHT["color.text.primary"]))
                with QPainter(image) as p:
                    p.setOpacity(row["opacity"]/100)
                    p.drawImage(0, 0, self.stills[name])
                self.video.set_frame(MediaFrame(image, name, local+self.origin, (local+self.origin)/60,
                                                source_size=(3840, 2160), clip_id=name))
            transform = QTransform()
            transform.translate(1920+row["x"], 1080+row["y"])
            transform.rotate(row["rotation"])
            transform.scale(row["scale"]/100, row["scale"]/100)
            transform.translate(-1920, -1080)
            self.video.set_view(transform=(transform.m11(), transform.m12(), transform.m21(),
                                           transform.m22(), transform.dx(), transform.dy()))

        def remember(self):
            self.history.append((self.curves, self.origin, self.playhead.value()))
            del self.history[:-64]
            self.revision += 1

        def apply(self, edit):
            if edit.base_revision != self.revision:
                self.inspector.reject_edit(edit.operation_id, "请重新选择镜头")
                return
            changed = dict(self.curves)
            path, frame = edit.context["path"], self.playhead.value()
            for name, value in zip(edit.targets, edit.after):
                curve = self.curves[name, path]
                key = next((k for k in curve.keys if k.frame == frame), None)
                if edit.kind == "key" and edit.context["action"] == "remove":
                    if key:
                        changed[name, path] = curve.remove((key.id,))
                elif key:
                    changed[name, path] = curve.update(key.id, value=value)
                elif edit.kind == "key" or curve.keys:
                    changed[name, path] = curve.insert(frame, value=value)[0]
                else:
                    changed[name, path] = replace(curve, base=value)
            if self.curves == changed:
                self.inspector.reject_edit(edit.operation_id, "该时刻的数值没有变化")
                return
            self.remember()
            self.curves = changed
            self.inspector.select_parameter(path)
            self.refresh(panel=edit.operation_id)
            if edit.kind == "key":
                self.toggle.setChecked(True)
                self.keys.fit_values()

        def apply_curve(self, edit):
            candidate = edit.after
            if edit.base_revision != self.revision or any(not 0 <= k.frame < 360 for k in candidate.keys):
                self.keys.reject_edit(edit.operation_id, "关键帧须在片段内")
                return
            if self.curves[edit.targets] == candidate:
                return
            ids = set(edit.context["keys"])
            if edit.kind == "insert":
                ids = {k.id for k in candidate.keys}-{k.id for k in edit.before.keys}
            point = next((k for k in candidate.keys if k.id in ids), None)
            self.remember()
            self.curves = {**self.curves, edit.targets: candidate}
            if point:
                with QSignalBlocker(self.playhead):
                    self.playhead.setValue(point.frame)
            self.refresh(curve=edit.operation_id)
            if ids:
                self.keys.select_keys(tuple(k.id for k in candidate.keys if k.id in ids))

        def relocate(self):
            self.remember()
            self.origin = 420 if self.origin == 240 else 240
            self.curves = {k: replace(c, origin=self.origin) for k, c in self.curves.items()}
            self.refresh()

        def undo(self):
            if self.history:
                self.curves, self.origin, local = self.history.pop()
                with QSignalBlocker(self.playhead):
                    self.playhead.setValue(local)
                self.revision += 1
                self.refresh()

        def refresh(self, *, panel=None, curve=None):
            curves = [self.curves[self.ids[0], field.path] for field in self.fields]
            self.keys.set_curves(curves, revision=self.revision, operation_id=curve)
            self.keys.set_window(self.origin, self.origin+360)
            self.keys.select_curve(self.ids[0], self.inspector.parameter())
            self.scrub(panel=panel)
            self.back.setEnabled(bool(self.history))
            self.move.setText("移至项目帧 420" if self.origin == 240 else "移至项目帧 240")

        def scrub(self, *_, panel=None, keep_selection=False):
            local = self.playhead.value()
            values = {name: self.values(name, local) for name in ("A", "B")}
            here = {path: k.id for (name, path), c in self.curves.items() if name == self.ids[0]
                    for k in c.keys if k.frame == local}
            self.inspector.set_values(values, revision=self.revision, operation_id=panel)
            self.inspector.set_key_context(time=local, domain="clip", keys=here)
            self.keys.set_position(self.origin+local)
            if not keep_selection:
                self.mark_keys()
            self.show_transform(values[self.ids[0]])
            self.note.setText(f"缩放    A  {values['A']['scale']:g}%    B  {values['B']['scale']:g}%"
                              f"        项目帧 {self.origin+local}    ·    局部帧 {local}    ·    当前画面 {self.ids[0]}")

    return Example()


def media_transport():
    """用宿主的模拟时钟控制逐帧播放、定位和区间循环。

    选择区间后播放，观察 12 至 20 秒的循环。拖动滑杆预览位置，松开后由宿主确认。调用 cancel_scrub() 可撤销拖动，切换页面也会取消预览。切换播放速度可观察读数变化。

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
            self.set_state(length=1920, frame_rate=60, position=756, playback_id="program",
                           offset=0, drop_frame=False, mode="repeat",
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


def _coastal_project():
    """按需在示例宿主生成独立的海岸短片和立体声峰值。"""
    import numpy as np
    from InstructionX_UIKit.media import MediaTrack, MediaClip, MediaMarker, MediaSequence, MediaAsset, SourceAudio, PeakBlock

    tracks = tuple(MediaTrack(k, name, dynamic=k != "v", story=k == "v", kind=kind)
                   for k, name, kind in (("cc", "字幕", "caption"), ("title", "标题", "title"),
                      ("b", "补充镜头", "video"), ("v", "主故事线", "video"),
                      ("voice", "对白", "audio"), ("fx", "音效", "audio"),
                      ("amb", "环境声", "audio"), ("mix", "固定配乐", "audio"),
                      ("sync", "分离原声", "audio")))
    clips = [MediaClip(key, "v", a, n, name, key, src, length,
                       audio=(SourceAudio("S"+key, "main", ("L", "R"), 48000, 0, n,
                                          source_sample=src*800, sample_count=length*800),))
             for key, a, n, name, src, length in (
                 ("C1", 0, 240, "01  远景", 72, 480), ("C2", 240, 360, "02  近岸", 120, 660),
                 ("C3", 600, 180, "03  逆光", 90, 450), ("C4", 780, 180, "04  灯塔", 90, 420))]
    parts = (
        ("cc", 45, 154, "天还没亮。", 1), ("cc", 300, 242, "风从海面吹来。", 2),
        ("cc", 616, 128, "沿着崖边走。", 3), ("cc", 804, 126, "灯塔亮了。", 4),
        ("title", 12, 160, "向海而行", 1), ("title", 264, 210, "海岸线", 2),
        ("title", 796, 144, "尾声", 4), ("b", 45, 149, "礁石", 1),
        ("b", 338, 158, "远处的灯塔", 2), ("b", 421, 141, "肩后特写", 2),
        ("b", 844, 105, "天际线", 4), ("voice", 30, 151, "旁白", 1),
        ("voice", 274, 246, "对白", 2), ("voice", 620, 134, "旁白", 3),
        ("fx", 377, 119, "脚步", 2), ("fx", 639, 105, "衣料", 3),
        ("fx", 828, 111, "钟声", 4), ("amb", 2, 215, "远浪", 1),
        ("amb", 242, 335, "崖顶海风", 2), ("amb", 610, 145, "风声", 3),
        ("amb", 788, 155, "海鸟", 4))
    for i, (role, start, n, title, parent) in enumerate(parts):
        source = "C"+str(parent) if role == "b" else "sound"
        clips.append(MediaClip(str(i), role, start, n, title, source_id=source, owner="C"+str(parent), pin=start+10))
    clips.append(MediaClip("music", "mix", 0, 960, "固定配乐", source_id="sound"))
    marks = (MediaMarker("begin", 120, "开场"), MediaMarker("wind", 300, "海风进入", "C2"),
             MediaMarker("review", 735, "审片"))
    assets = [MediaAsset(c.id, c.title, int(c.source_length), 60, groups=("L", "R")) for c in clips[:4]]
    x = np.arange(540000)
    signal = np.sin(x*.117)*(.25+.36*np.sin(x/1807)**2+.28*np.cos(x/5108)**2)
    left, right = PeakBlock(0, signal), PeakBlock(0, signal[::-1])
    waves = {"sound": PeakBlock(0, signal[::20])}
    for c in clips[:4]:
        waves[c.id, "main", "L"] = left
        waves[c.id, "main", "R"] = right
    return MediaSequence(60, tracks, clips, marks), assets, waves


def media_timeline():
    """用可交互的多轨序列演示独立的磁性主线、连接跟随和边缘吸附。

    默认选择逆光镜头前的主片段。先在第 420 帧切分，再向后移动所选右段，观察字幕、标记和补充镜头的归属。拖动片段、边缘或连接点也可编辑。撤销和重做由示例窗口处理。

    轨道和时钟由示例宿主提供。上方三个策略开关相互独立，连接线只影响显示。点击轨头左边缘可折叠该轨，滚动轨道可浏览下方内容。"""
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
    from InstructionX_UIKit import T
    from InstructionX_UIKit.components import MediaTimeline, Button

    class Editor(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(1080, 816)
            self.past, self.future = [], []
            self.timeline = v = MediaTimeline(self, overview=False)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(T("layout.inline.gap"))
            row = QHBoxLayout()
            row.setSpacing(T("layout.inline.gap"))
            layout.addLayout(row)
            for title, callback in (("切分", self.split), ("向后一位", self.later),
                                    ("撤销", self.undo), ("重做", self.redo), ("还原示例", self.reset)):
                button = Button(title, parent=self)
                button.clicked.connect(callback)
                row.addWidget(button)
            row.addStretch(1)
            layout.addWidget(v, 1)
            v.set_magnetic_enabled(True)
            v.set_follow_connections(True)
            v.set_snap_policy(True)
            v.set_conflict_policy(anchor="nearest")
            v.edit_requested.connect(self.commit)
            v.seek_requested.connect(self.seek)
            v.loop_requested.connect(self.loop)
            v.jump_requested.connect(self.jump)
            v.thumbnail_requested.connect(self.picture)
            self.reset()

        def picture(self, req):
            self.timeline.put_thumbnail(req, _media_still(req.size, req.frame, int(req.source_id[1:])))

        def reset(self):
            self.past.clear()
            self.future.clear()
            sequence, assets, waves = _coastal_project()
            self.timeline.set_sources(assets, waves=waves)
            self.timeline.set_sequence(sequence, reset=True)
            self.timeline.set_position(420)
            self.timeline.select_clip("C2")

        def seek(self, cmd):
            self.timeline.set_position(cmd.value, request=cmd)

        def loop(self, cmd):
            self.timeline.set_loop(cmd.value, request=cmd)

        def jump(self, key, frame, revision):
            if revision == self.timeline.sequence().revision:
                self.timeline.set_position(frame)
                self.timeline.locate_head()

        def split(self):
            self.timeline.request_edit("split", self.timeline.selected_clip(), frame=self.timeline.position())

        def later(self):
            self.timeline.request_edit("nudge", self.timeline.selected_clip(), delta=1)

        def commit(self, edit):
            if self.timeline.set_sequence(edit.after, operation_id=edit.operation_id):
                self.past.append((edit.before, self.timeline.selected_clip()))
                self.past = self.past[-64:]
                self.future.clear()
                if edit.context["selected"] in edit.after.clip_map:
                    self.timeline.select_clip(edit.context["selected"])

        def restore(self, source, target):
            if source:
                state, selection = source.pop()
                current = self.timeline.sequence()
                target.append((current, self.timeline.selected_clip()))
                self.timeline.set_sequence(state.restored(current.revision+1))
                self.timeline.select_clip(selection)

        def undo(self):
            self.restore(self.past, self.future)

        def redo(self):
            self.restore(self.future, self.past)

    return Editor()


def audio_waveform():
    """以单声道采样编号管理立体声波形的入出点。

    拖动选区或边界时指示线预览当前样本，松手后恢复原位置。单击波形可定位，滚轮以指针位置缩放。宿主可调用 cancel_scrub() 撤销拖动。

    示例用确定性数学信号模拟 48 kHz 波形，采样不送往音频设备。控件也支持按可见范围向宿主请求分块峰谷。"""
    import numpy as np
    from InstructionX_UIKit.components import AudioWaveform
    from InstructionX_UIKit.media import PeakBlock

    class Scope(AudioWaveform):
        def __init__(self):
            super().__init__()
            self.resize(844, 396)
            count = 48000*16
            self.set_source("sim", sample_rate=48000, channels=("L", "R"), length=count)
            x = np.arange(count)/48000
            for i, key in enumerate(("L", "R")):
                env = .18+.38*np.sin(x*1.39+i)**2+.18*np.sin(x*19+i)**2
                data = env*np.sin(2*np.pi*(346+70*i)*x)*np.sin(x*43.2+i)
                self.put_peaks(key, PeakBlock(0, data))
            self.set_selection((240000, 480000))
            self.seek(384000)
            self.set_snap_radius(6)
            self.range_requested.connect(self.accept_range)
            self.seek_requested.connect(self.seek)
            self.scrubbed.connect(self.preview_sample)
            self.scrub_finished.connect(self.restore_position)

        def seek(self, sample):
            self.confirmed = sample
            self.set_position(sample)

        def preview_sample(self, sample, seconds, revision):
            self.set_position(sample)

        def restore_position(self):
            self.set_position(self.confirmed)

        def accept_range(self, req):
            self.set_selection((req.start, req.end))

    return Scope()


def _fit_coast(painter, size):
    """等比铺满缩略图，底景和前景共用同一取景框。"""
    w, h = size
    scale = max(w/320, h/180)
    # 横向卡片为上方光源保留 10 个设计单位的安全区。
    painter.translate((w-320*scale)/2, max(-10*scale, (h-180*scale)/2))
    painter.scale(scale, scale)


def _media_still(size, frame, seed=0):
    """为复制示例生成随帧变化的海岸插画，无外部文件依赖。"""
    from math import cos, sin
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPolygonF
    from InstructionX_UIKit import LIGHT

    w, h = size
    image = QImage(w, h, QImage.Format_RGBA8888)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    _fit_coast(p, size)
    sky = QLinearGradient(0, 0, 0, 180)
    blue = QColor(LIGHT["color.primary"])
    gold = QColor(LIGHT["color.warning"])
    sky.setColorAt(0, blue.darker(140))
    sky.setColorAt(.48, gold.lighter(160))
    sky.setColorAt(.50, gold.lighter(122))
    sky.setColorAt(.66, blue)
    sky.setColorAt(1., blue.darker(202))
    p.fillRect(0, 0, 320, 180, sky)
    p.setBrush(gold.lighter(196))
    t = frame/160+seed*1.8
    px, py = 176+68*sin(t*.65), 48+20*cos(t*.8)
    p.drawEllipse(QPointF(px, py), 18, 18)
    for layer in range(6):
        hill = [QPointF(0, 180)]
        for x in range(0, 322, 2):
            s = x+layer*8*t
            y = 86+layer*16+sin(s/57+layer)*24+cos(s/17+layer)*10+sin(s/7)*3
            hill.append(QPointF(x, y))
        hill.append(QPointF(320, 180))
        c = blue.darker(128+layer*20)
        c.setAlpha(98+30*layer)
        p.setBrush(c)
        p.drawPolygon(QPolygonF(hill))
    p.end()
    return image


def filmstrip():
    """从一段模拟素材中选择源范围，获取精确到帧的排除端。

    在选框外拖动新建选区，拖动两端精修。滚轮缩放，移动指针进行掠览，点击确认定位。插入按钮把选段发送给示例宿主。

    开始时监看项目第 100 帧。掠览期间临时显示素材帧，移开或调用 cancel_scrub() 后恢复项目画面。示例按请求尺寸提供缩略图和显示帧。"""
    import numpy as np
    from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout
    from InstructionX_UIKit import T
    from InstructionX_UIKit.components import Filmstrip, VideoViewer
    from InstructionX_UIKit.media import MediaAsset, MediaFrame, PeakBlock

    class FilmDemo(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(886, 640)
            column = QVBoxLayout(self)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(T("layout.inline.gap"))
            self.viewer = VideoViewer(self, controls=False)
            self.viewer.setMinimumHeight(200)
            self.strip = Filmstrip(self)
            self.label = QLabel(self)
            column.addWidget(self.viewer, 1)
            column.addWidget(self.label)
            column.addWidget(self.strip)
            self.strip.thumbnail_requested.connect(self.provide)
            self.strip.range_requested.connect(self.select_range)
            self.strip.insert_requested.connect(self.insert)
            self.strip.seek_requested.connect(self.seek)
            self.strip.scrubbed.connect(self.skim)
            x = np.arange(48000)/800
            preview = PeakBlock(0, np.cos(x*55)*(.2+.56*np.sin(x*3.25)**2))
            self.strip.set_source(MediaAsset("coast", "海岸 / 模拟片段", 960, 60,
                                  groups=("原声",)), waveform=preview)
            self.strip.set_selection((180, 720))
            self.seek(100)

        def provide(self, request):
            self.strip.put_thumbnail(request, _media_still(request.size, request.frame))

        def select_range(self, request):
            self.strip.set_selection((request.start, request.end))

        def seek(self, frame):
            self.position = frame
            self.program = MediaFrame(_media_still((960, 540), frame), "project", frame, frame/60)
            self.skim(None)

        def skim(self, frame):
            if frame is None:
                self.viewer.set_frame(self.program)
                self.label.setText(f"项目第 {self.position} 帧")
            else:
                image = _media_still((960, 540), frame)
                self.viewer.set_frame(MediaFrame(image, "coast", frame, frame/60))
                self.label.setText(f"掠览素材第 {frame} 帧  ·  项目停留在第 {self.position} 帧")

        def insert(self, request):
            self.label.setText(f"宿主收到插入请求，共 {request.end-request.start} 帧")

    return FilmDemo()


def media_bin():
    """管理分箱、代理与项目中复用的源范围。

    点击导入可在当前分箱生成一个演示镜头，也可将 MOV 或 MP4 文件拖到目标分箱，每项生成一段插画。选中镜头后设置首帧和最后可见帧，再点插入。点离线角标重连插画，保留素材标识和选段。

    示例只检查拖入项的扩展名，不打开文件。接入应用自行处理扫描、解码、原声组映射与插入。"""
    from dataclasses import replace
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit import T
    from InstructionX_UIKit.components import MediaBin
    from InstructionX_UIKit.media import MediaAsset

    class Library(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(980, 486)
            self.assets = [MediaAsset(str(i), text, length, 60, folder="镜头",
                                      dimensions=(3840, 2160), groups=("L", "R"),
                                      proxy="HD" if i == 0 else "", proxy_mapped=i == 0,
                                      online=i not in (0, 3))
                           for i, (text, length) in enumerate((("远景_01.mov", 480), ("崖顶_02.mov", 720),
                                                            ("逆光_03.mov", 180), ("灯塔_04.mov", 180)))]
            self.assets.extend([MediaAsset("sea", "海浪.wav", 960, 60, folder="录音", kind="audio",
                                           groups=("L", "R")), MediaAsset("cc", "向海而行.srt", 960,
                                           60, folder="字幕", kind="caption")])
            self.next_id = 4
            self.revision = 0
            from InstructionX_UIKit import ThemeManager
            self.panel = MediaBin(self)
            ThemeManager.instance().theme_changed.connect(self.theme_changed)
            self.panel.set_import_filter(lambda path: str(path).lower().endswith((".mov", ".mp4")))
            self.panel.thumbnail_requested.connect(self.preview)
            self.panel.browse_requested.connect(self.browse)
            self.panel.import_requested.connect(self.receive)
            self.panel.remove_requested.connect(self.remove)
            self.panel.relink_requested.connect(self.relink)
            self.panel.insert_requested.connect(self.insert)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(T("layout.inline.gap"))
            layout.addWidget(self.panel, 1)
            self.info = QLabel("导入和拖入均生成插画镜头，不读取本地文件。", self)
            layout.addWidget(self.info)
            self.refresh()
            self.panel.set_selection(("1",))
            self.panel.set_asset_range("1", 120, 299)

        def refresh(self):
            self.revision += 1
            self.panel.set_assets(self.assets, revision=self.revision)

        def theme_changed(self):
            self.assets = [replace(a, color_version=a.color_version+1) if a.kind in ("audio", "caption")
                           else a for a in self.assets]
            self.refresh()

        def preview(self, request):
            key = request.source_id
            if key in ("cc", "sea"):
                from math import sin
                from PySide6.QtGui import QColor, QPainter
                w, h = request.size
                image = QImage(w, h, QImage.Format_RGBA8888)
                image.fill(QColor(T("color.success.subtle" if key == "sea" else "color.primary.subtle")))
                p = QPainter(image)
                p.setPen(QColor(T("color.success" if key == "sea" else "color.primary")))
                if key == "cc":
                    p.drawText(image.rect(), Qt.AlignCenter, "向海而行")
                else:
                    for x in range(0, w, 2):
                        d = int(h*(.1+.34*sin(x*1.21)**2)*(.6+.3*sin(x/13)))
                        p.drawLine(x, h//2-d, x, h//2+d)
                p.end()
            else:
                image = _media_still(request.size, request.frame, int(key)+.5*request.revision)
            self.panel.put_thumbnail(request, image)

        def browse(self, folder):
            self.panel.request_import((f"sample-{self.next_id}.mov",), folder)

        def receive(self, batch):
            for _ in batch.paths:
                index = self.next_id
                self.next_id += 1
                self.assets.append(MediaAsset(str(index), f"演示镜头_{index+1:02d}.mov", 360, 60,
                                              folder=batch.folder or "镜头", dimensions=(3840, 2160),
                                              groups=("L", "R")))
            self.refresh()
            self.panel.report_import(batch.batch_id, dict.fromkeys(batch.paths, ""))
            self.info.setText(f"已生成 {len(batch.paths)} 段插画镜头，未读取文件。")

        def remove(self, key, count):
            if count:
                self.info.setText(f"此素材已有 {count} 处引用，示例保留原引用。")
                return
            self.assets = [a for a in self.assets if a.id != key]
            self.refresh()

        def relink(self, key):
            old = next(a for a in self.assets if a.id == key)
            if old.kind != "video":
                self.info.setText("请选择演示镜头体验重连。")
                return
            source = replace(old, revision=old.revision+1, online=True, proxy="", proxy_mapped=False)
            if not self.panel.check_relink(key, source):
                self.assets[self.assets.index(old)] = source
                self.refresh()
                self.info.setText(f"{source.title} 已重连到第 {source.revision+1} 版插画，源范围不变。")

        def insert(self, span):
            self.info.setText(f"宿主收到源范围 [{span.start}, {span.end})，共 {span.end-span.start} 帧。")

    return Library()


def audio_level_meter():
    """用模拟的 7.1.4 总线查看多声道峰值和均方根。

    点击通道名选择一路，点击峰帽只复位该路。切换均方根模式检查峰帽是否保留。暂停和模拟断流会展示不同状态。

    示例在 GUI 线程产生汇总读数，不连接系统音频。实际应用应由宿主工作线程提交音频摘要。与视频共用时钟时可关闭自动刷新，在选帧时对输入口调用 seal，再由界面调用 refresh。"""
    from math import sin
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget, QLabel
    from InstructionX_UIKit import T
    from InstructionX_UIKit.components import AudioLevelMeter, Button
    from InstructionX_UIKit.media import Channel, ChannelLayout, MeterBlock

    class Monitor(QWidget):
        def __init__(self):
            super().__init__()
            self.resize(850, 434)
            self.index = 0
            self.stopped = self.gap = False
            self.meter = AudioLevelMeter(self)
            self.meter.peak_reset_requested.connect(self.reset)
            names = ("L", "R", "C", "LFE", "Ls", "Rs", "Lrs", "Rrs", "Ltf", "Rtf", "Ltr", "Rtr")
            self.meter.set_channels(ChannelLayout(1, tuple(Channel(i, n) for i, n in enumerate(names)),
                                                  "7.1.4 模拟总线", 48000))
            col = QVBoxLayout(self)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(T("layout.inline.gap"))
            col.addWidget(self.meter, 1)
            row = QHBoxLayout()
            row.setSpacing(T("layout.inline.gap"))
            self.pause, self.drop = Button("暂停", parent=self), Button("模拟断流", parent=self)
            self.pause.clicked.connect(self.freeze)
            self.drop.clicked.connect(self.interrupt)
            self.note = QLabel(self)
            self.meter.channel_clicked.connect(self.choose)
            row.addWidget(self.pause)
            row.addWidget(self.drop)
            row.addWidget(self.note, 1)
            col.addLayout(row)
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.setInterval(20)
            self.timer.timeout.connect(self.tick)
            self.tick()

        def tick(self):
            if self.stopped or self.gap:
                return
            n = self.index
            self.index += 1
            levels = [-10+6*sin(.07*n), -12+7*sin(.1*n), -8+6*sin(.04*n), -30+10*sin(.03*n)]
            levels.extend(-20+9*sin(.07*n+i*.7)+4*sin(i*.25*n) for i in range(8))
            if n % 420 == 0:
                levels[2] = 0
            peaks = tuple(10**(x/20) for x in levels)
            self.meter.push_levels(MeterBlock(1, n*960, 960, peaks,
                                   tuple(x*x*168 for x in peaks), tuple(x >= 1 for x in peaks)))

        def freeze(self):
            self.stopped = not self.stopped
            self.meter.set_paused(self.stopped)
            self.pause.setText("继续" if self.stopped else "暂停")

        def interrupt(self):
            self.gap = not self.gap
            self.drop.setText("恢复输入" if self.gap else "模拟断流")

        def reset(self, cmd):
            self.meter.reset_through(cmd)

        def choose(self, key, revision):
            self.note.setText(self.meter.details(key))

        def showEvent(self, event):
            super().showEvent(event)
            self.timer.start()

        def hideEvent(self, event):
            self.timer.stop()
            super().hideEvent(event)

    return Monitor()


def keyframe_editor():
    """在播放头处取样并编辑局部关键帧，手动控制插值和两侧切线。

    选中菱形后拖动圆形切线柄，双击曲线插入保持原形的新点。拖动空白处可框选多个关键点，也可在下方输入精确值。

    示例宿主为蒙版的不透明度提供百分比范围。所有改动通过同一版本的编辑请求回填，显示域与参数硬限制相互独立。"""
    from InstructionX_UIKit.components import KeyframeEditor
    from InstructionX_UIKit.media import Keyframe, KeyCurve, ClipParameter

    class Keys(KeyframeEditor):
        def __init__(self):
            super().__init__()
            self.resize(910, 436)
            field = ClipParameter("opacity", "不透明度", 0, 100, .1, "%", animatable=True)
            points = tuple(Keyframe(str(i), i*240, v, "bezier", (-110, 0), (110, 0), True)
                           for i, v in enumerate((10., 80., 60., 95., 20.)))
            self.keys_requested.connect(self.confirm)
            self.set_curves((KeyCurve("蒙版 01", field, points, time_domain="clip"),), revision=1)
            self.set_window(0, 960)
            self.set_domain(0, 100)
            self.set_position(480)
            self.select_keys(("2",))

        def confirm(self, edit):
            self.set_curves((edit.after,), revision=edit.base_revision+1, operation_id=edit.operation_id)

    return Keys()


def caption_editor():
    """把画面、语音波形和字幕校对放在一个编辑器里。

    选择字幕可定位画面。切换到列表，定位存在重叠的句子并对齐下一句。也可切换双语显示。

    排除结束帧。语音峰值由示例生成，实际字幕保存和项目修订由宿主处理。
    """
    from math import sin
    from InstructionX_UIKit.components import CaptionEditor
    from InstructionX_UIKit.media import CaptionCue, CaptionPolicy, CaptionSource

    class Example(CaptionEditor):
        def __init__(self):
            super().__init__()
            self.set_policy(CaptionPolicy(min_frames=30, max_lines=2, max_per_second=18))
            cues = []
            for i, (a, b, zh, en) in enumerate((
                (0, 240, "黎明以前，", "Before dawn,"),
                (240, 600, "风从海面吹来。", "wind rises off the sea."),
                (600, 792, "海风扬起了衣角。", "It lifts the hem of a coat."),
                (780, 870, "远处，", "In the distance,"),
                (870, 960, "灯塔亮了。", ""),
            ), 1):
                tag = str(i).zfill(2)
                cues.append(CaptionCue(tag, "简体中文", a, b, zh, pair=tag))
                if en:
                    cues.append(CaptionCue("E"+tag, "English", a, b, en, pair=tag))
            self.set_cues(cues, frame_rate=60, revision=1, reset=True)
            self.set_speech([abs(sin(i*.044)*sin(i*.66))*.85+.09 for i in range(960)], 0, 960,
                            edges=(228, 240, 600, 780, 870), tolerance=4)
            self.set_caption_sources([CaptionSource("voice", "对白", 1, 1)], kinds=("transcribe",))
            self.transcription_requested.connect(self._transcribe)
            self.select_cue("02")
            self._seek("02", 480, "initial")
            self.seek_requested.connect(self._seek)
            self.cue_edit_requested.connect(self._accept)

        def _transcribe(self, job):
            from dataclasses import replace

            # 仅示范候选回执，正式应用按音轨、语言和范围调用自己的服务。
            lines = {"02": "风从海上吹来。", "E02": "wind comes in from the sea."}
            proposed = [replace(c, text=lines[c.id]) for c in self.track().cues
                        if c.language == job.language and c.id in lines and job.start <= c.start < c.end <= job.end]
            self.set_candidates(job, proposed)

        def _seek(self, key, frame, source):
            self.set_playhead(frame)
            self.set_picture(_media_still((960, 540), frame))

        def _accept(self, edit):
            self.set_cues(edit.after, revision=edit.base_revision+1, operation_id=edit.operation_id)
            if edit.kind == "create":
                self.select_cue(edit.targets[0])

    return Example()


def _scope_planes(img):
    """按 RGB 码值所在的 BT.709 原色和示例的全量程约定生成三个统计面。"""
    import numpy as np
    from PySide6.QtGui import QImage

    rgba = img.convertToFormat(QImage.Format_RGBA8888)
    rgb = np.frombuffer(rgba.constBits(), np.uint8).reshape(rgba.height(), rgba.width(), 4)[..., :3]
    y = rgb[..., 0]*.2126+rgb[..., 1]*.7152+rgb[..., 2]*.0722
    cb = 128+(rgb[..., 2]-y)/(2*(1-.0722))
    cr = 128+(rgb[..., 0]-y)/(2*(1-.2126))
    codes = [np.clip(np.rint(x), 0, 255).astype(np.uint8) for x in (y, cb, cr)]
    return dict(luma=codes[0], cb=codes[1], cr=codes[2], rgb=rgb.copy())


def _scope_values(img, key):
    """工作线程也可以按相同约定在宿主计算完整统计。"""
    from InstructionX_UIKit.media import ScopeFrame
    return ScopeFrame.from_planes(key, **_scope_planes(img))


def video_scopes():
    """观察同一画面的亮度分布和 RGB 信号。横向对应源列，纵向对应电平，同一位置的样本越集中，迹线越亮。

    移动到原画查看对应的亮度与颜色，移动到波形反查原画列。对照插画、色条与灰阶，点击「上下翻转」比较波形。在波形设置中切换峰值轮廓、RGB 并排与叠加，调整迹线亮度。打开「单行分析」，拖动滑块或点击画面切换扫描行。

    示例采用 BT.709 亮度系数与全量程 8 位 RGB。上下翻转整幅画面后，每列含有的电平不变。框选时只统计框内像素。单行模式只取标记线经过的一行像素。
    """
    import numpy as np
    from PySide6.QtCore import QSignalBlocker, Qt
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
    from InstructionX_UIKit import T
    from InstructionX_UIKit.components import Button, ComboBox, Slider, SpinBox, VideoScopes, VideoViewer
    from InstructionX_UIKit.media import AnalysisKey, MediaFrame, SignalRange

    class Example(QWidget):
        def __init__(self):
            super().__init__()
            col = QVBoxLayout(self)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(T("layout.inline.gap"))
            self.viewer = VideoViewer(self, controls=False)
            self.viewer.setMinimumHeight(154)
            col.addWidget(self.viewer, 2)
            self.sources = ComboBox(["海岸插画", "八色色条", "十一阶灰阶"], parent=self)
            self.sources.setAccessibleName("分析素材")
            self.sources.currentIndexChanged.connect(self.choose)
            self.advance = Button("上下翻转", parent=self)
            self.advance.setCheckable(True)
            self.advance.clicked.connect(self.show_frame)
            controls = QHBoxLayout()
            controls.setSpacing(T("layout.inline.gap"))
            controls.addWidget(self.sources, 1)
            self.single = Button("单行分析", parent=self)
            self.single.setCheckable(True)
            self.single.clicked.connect(self.toggle_line)
            controls.addWidget(self.single)
            controls.addWidget(self.advance)
            col.addLayout(controls)
            self.line_bar = QWidget(self)
            line = QHBoxLayout(self.line_bar)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(T("layout.inline.gap"))
            self.row_slider = Slider(minimum=1, maximum=540, value=112, parent=self.line_bar)
            self.row_input = SpinBox(minimum=1, maximum=540, value=112, parent=self.line_bar)
            self.row_input.setSuffix(" 行")
            self.row_input.setKeyboardTracking(False)
            for widget in (self.row_slider, self.row_input):
                widget.setAccessibleName("扫描行号")
                widget.valueChanged.connect(self.set_line)
                line.addWidget(widget, int(widget is self.row_slider))
            col.addWidget(self.line_bar)
            self.line_bar.hide()
            self.scopes = VideoScopes(self)
            self.scopes.setMinimumHeight(318)
            self.scopes.set_trace_gain(.65)
            self.scopes.set_envelope(True)
            self.scopes.attach(self.viewer)
            self.planes = None
            self.viewer.pointer_moved.connect(self.sample)
            self.viewer.pointer_clicked.connect(self.choose_pixel)
            self.scopes.analysis_requested.connect(self.analyze)
            self.scopes.hold_changed.connect(self.freeze)
            self.scopes.region_requested.connect(self.sync_line)
            col.addWidget(self.scopes, 3)
            self.number, self.epoch = 755, 0
            self.choose(0)

        def pattern(self, index):
            if index == 0:
                return _media_still((960, 540), 756, 12)
            if index == 1:
                colors = np.array([[1, 1, 1], [1, 1, 0], [0, 1, 1], [0, 1, 0],
                                   [1, 0, 1], [1, 0, 0], [0, 0, 1], [0, 0, 0]], np.uint8)*255
            else:
                levels = np.rint(np.linspace(0, 255, 11)).astype(np.uint8)
                colors = np.repeat(levels[:, None], 3, axis=1)
            line = np.repeat(colors, 120 if index == 1 else 80, axis=0)
            raster = np.tile(line, (540, 1, 1))
            return QImage(raster.data, len(line), 540, raster.strides[0], QImage.Format_RGB888).copy()

        def choose(self, index):
            self.original = self.pattern(index)
            self.single.setChecked(False)
            self.line_bar.hide()
            for control in (self.row_slider, self.row_input):
                with QSignalBlocker(control):
                    control.setMaximum(self.original.height())
                    control.setValue(min(112, self.original.height()))
            self.epoch += 1
            self.advance.setChecked(False)
            self.viewer.set_view(fit="contain", zoom=1., pan=(0, 0))
            self.show_frame()

        def show_frame(self):
            self.number += 1
            self.planes = None
            self.image = self.original.flipped(Qt.Vertical) if self.advance.isChecked() else self.original
            frame = MediaFrame(self.image, "sample", self.number, self.number/60, epoch=self.epoch)
            self.viewer.set_frame(frame)
            previous = self.scopes.analysis_key()
            same = previous and previous.identity[:3] == frame.identity[:3]
            r = SignalRange(8, 0, 255, 128, "BT.709", "sRGB", 255)
            self.scopes.set_target(AnalysisKey.for_frame(
                frame, r, region=previous.region if same else None,
                region_version=previous.region_version if same else 0))

        def freeze(self, held):
            self.single.setEnabled(not held)
            self.line_bar.setEnabled(not held)

        def toggle_line(self, active):
            if active:
                self.set_line(self.row_input.value())
            else:
                self.scopes.set_region(None)
                self.sync_line(self.scopes.analysis_key())

        def choose_pixel(self, hit):
            if self.single.isChecked():
                self.set_line(hit.pixel[1]+1)
            self.sample(hit)

        def set_line(self, number):
            self.scopes.set_region((0, number-1, self.image.width(), 1))
            self.sync_line(self.scopes.analysis_key())

        def sync_line(self, key):
            x, y, w, h = key.region
            active = x == 0 and w == key.size[0] and h == 1
            self.single.setChecked(active)
            self.line_bar.setVisible(active)
            if active:
                for control in (self.row_slider, self.row_input):
                    with QSignalBlocker(control):
                        control.setValue(y+1)

        def analyze(self, key):
            self.sync_line(key)
            if self.planes is None:
                self.planes = _scope_planes(self.image)
            self.scopes.set_planes(key, columns=min(1920, self.image.width()), **self.planes)

        def sample(self, hit):
            key = self.scopes.analysis_key()
            frame = self.viewer.displayed_frame
            if (hit is None or self.planes is None or not key or not frame or key.identity != frame.identity
                    or (hit.source_id, hit.epoch, hit.clip_id, hit.frame_id, hit.pts) != key.identity):
                self.scopes.clear_sample()
                return
            x, y = hit.pixel
            planes = self.planes
            self.scopes.set_sample(key, (x, y), planes["luma"][y, x], rgb=planes["rgb"][y, x],
                                   chroma=(planes["cb"][y, x], planes["cr"][y, x]))

    return Example()


def color_inspector():
    """在检视器中预览曝光、三段色轮、亮度曲线与查找表。

    拖动色轮或亮度曲线，观察下方示波器。对比时左侧为原片，右侧为处理结果，示波器分析处理后的整幅画面。按住原片按钮可临时旁路。

    示例使用同原色的 sRGB 输入和显示转换。拖动中用代理画面预览统计，确认后再分析全幅。调色版本、校准状态和查找表由宿主提供。
    """
    from dataclasses import replace
    import numpy as np
    from queue import Empty, Queue
    from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal
    from InstructionX_UIKit.components import ColorInspector, VideoScopes
    from InstructionX_UIKit.media import (AnalysisKey, ColorContext, ColorWheel, GradeLayer, GradeStack,
                                         LutPreset, MediaFrame, SignalRange, TonePoint)

    class Mail(QObject):
        ready = Signal(object)

        def __init__(self, parent):
            super().__init__(parent)
            self.results = Queue(maxsize=1)
            self.timer = QTimer(self, interval=16)
            self.timer.timeout.connect(self.collect)

        def collect(self):
            try:
                result = self.results.get_nowait()
            except Empty:
                return
            self.timer.stop()
            self.ready.emit(result)

    class Analyze(QRunnable):
        def __init__(self, results, image, key, preview):
            super().__init__()
            self.results, self.image, self.key, self.preview = results, image, key, preview

        def run(self):
            result = None
            try:
                # 整幅图只应用一个处理阶段，不分析原片与处理结果的拼接缝。
                image = self.image.scaledToWidth(320) if self.key.draft_id else self.image
                corrected = replace(self.preview, split=0).raster(image)
                result = _scope_values(corrected, self.key)
            finally:
                # 工作线程只持有本次计算和有界结果队列，退出时无需访问界面对象。
                self.results.put_nowait(result)

    class Example(ColorInspector):
        def __init__(self):
            super().__init__()
            self.viewer().setMinimumHeight(186)
            self.scopes = VideoScopes(self, compact=True)
            self.scopes.set_mode("luma")
            self.layout().addWidget(self.scopes)
            self.mail = Mail(self)
            self.mail.ready.connect(self.done)
            self.busy = False
            self.pending = None
            self.scope_requested.connect(self.scopes.set_target)
            self.scopes.analysis_requested.connect(self.schedule)
            self.set_color_context(ColorContext("sRGB", "sRGB", "sRGB", "srgb", "srgb", "全量程", 1))
            self.set_grade(GradeStack((
                GradeLayer("base", "基础校正", exposure_ev=.35, contrast=1.08, saturation=1.08, mix=.62,
                           wheels=(ColorWheel(-.04, -.03, -.004), ColorWheel(-.08, -.03, .02),
                                   ColorWheel(.08, -.09, .08)),
                           points=(TonePoint("a", 0, 0), TonePoint("b", .23, .18), TonePoint("c", .5, .56),
                                   TonePoint("d", .75, .86), TonePoint("e", 1, 1))),
                GradeLayer("trim", "局部微调", mix=.5),
            ), 16))
            self.image = _media_still((1280, 720), 756)
            frame = MediaFrame(self.image, "coast", 756, 756/60)
            self.set_frame(frame)
            self.set_view_mode("compare")
            self.set_scope_target(AnalysisKey.for_frame(frame, SignalRange(8, 0, 255, 128, "BT.709", "sRGB")))
            self.set_lut_presets((LutPreset("warm", "暖调", "sRGB", "sRGB", 17),
                                  LutPreset("cool", "冷调", "sRGB", "sRGB", 17)))
            self.lut_requested.connect(self.load)
            self.grade_requested.connect(self.apply)

        def schedule(self, key):
            self.pending = key
            if self.busy or key != self.scope_target():
                return
            self.busy, self.pending = True, None
            job = Analyze(self.mail.results, self.image, key, self.grade_preview())
            QThreadPool.globalInstance().start(job)
            if self.isVisible():
                self.mail.timer.start()

        def done(self, result):
            self.busy = False
            if result is not None and self.scopes.set_scope_frame(result):
                self.set_scope_data(result)
            if self.pending and self.isVisible():
                self.schedule(self.pending)

        def hideEvent(self, event):
            self.mail.timer.stop()
            self.scopes.on_ui_deactivated()
            super().hideEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            self.scopes.on_ui_activated()
            if self.busy:
                self.mail.timer.start()
                self.mail.collect()
            elif self.pending:
                self.schedule(self.pending)

        def apply(self, edit):
            self.set_grade(replace(edit.after, version=edit.base_revision+1), operation_id=edit.operation_id)

        def load(self, request):
            axis = np.linspace(0., 1., request.preset.size)
            b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
            tint = (1.1, 1., .84) if request.preset.id == "warm" else (.84, 1., 1.1)
            self.set_lut(request, np.stack((r, g, b), -1)*tint)

    return Example()


def effect_browser():
    """从目录选择转场，试用和正式写入各自独立。

    悬停看短预览，或点试用并拖动进度。把 24 帧改成 40 帧，检查缩短建议，再选择是否应用。也可切换目标，试用单个片段或一次给两个片段添加效果。

    此处由示例绘制画面、保存效果栈并分配实例 ID。业务项目应按最新项目快照再次确认素材余量和插件能力。
    """
    from dataclasses import replace
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtGui import QPainter, QImage
    from InstructionX_UIKit.components import EffectBrowser
    from InstructionX_UIKit.media import (
        MediaSequence, MediaClip, MediaTrack, EffectTarget, EffectCapabilities, EffectPreset, EffectInstance,
    )

    class Example(EffectBrowser):
        def __init__(self):
            super().__init__()
            self.viewport().setMinimumHeight(288)
            self.seq = MediaSequence(60, (MediaTrack("V", story=True), MediaTrack("A", kind="audio")), (
                MediaClip("a", "V", 0, 240, source_length=252),
                MediaClip("b", "V", 240, 240, source_in=12, source_length=252),
                MediaClip("c", "A", 0, 480),
            ))
            self.current_cut = None
            self.timer = QTimer(self, interval=33)
            self.timer.timeout.connect(self.tick)
            self.active = None
            self.cover_requested.connect(self.cover)
            self.preview_requested.connect(self.start)
            self.preview_cancelled.connect(self.stop)
            self.preview_seek_requested.connect(self.seek)
            self.transition_requested.connect(self.commit)
            self.effect_requested.connect(self.commit)
            self.set_capabilities(EffectCapabilities(plugins=("demo",), quality="proxy"))
            self.set_kind("transition")
            self.set_timing(24)
            presets = []
            for kind, entries in (
                ("transition", (("mix", "叠化"), ("left", "向左擦除"), ("down", "向下擦除"),
                                ("push", "推移"), ("center", "从中心展开"), ("right", "向右擦除"))),
                ("video", (("mono", "黑白"), ("mirror", "镜像"), ("negative", "负片"))),
                ("audio", (("fade", "音量渐入"), ("out", "音量渐出"))),
            ):
                media = "audio" if kind == "audio" else "video"
                for i, (key, name) in enumerate(entries):
                    category = "混合" if key == "mix" else "运动" if kind == "transition" else "基础"
                    presets.append(EffectPreset(key, name, kind, category, plugin="demo", media=(media,),
                                                cover=str(i)))
            self.set_catalog(presets, favorites=("mix", "push"))
            choices = self.targets()
            self.set_target(self.seq, choices[0], choices=choices, frame=240)

        def targets(self):
            rev = self.seq.revision
            return (EffectTarget(("a", "b"), rev, cut=240, label="海岸 → 晚霞   ·   240", existing=self.current_cut),
                    EffectTarget(("a",), rev, label="海岸"), EffectTarget(("b",), rev, label="晚霞"),
                    EffectTarget(("a", "b"), rev, label="两个画面片段"), EffectTarget(("c",), rev, label="环境声"))

        def picture(self, key, size, u):
            w, h = size
            img = _media_still(size, round(90*u), 1)
            if key == "mono":
                return img.convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_RGBA8888)
            if key == "mirror":
                return img.flipped(Qt.Horizontal)
            if key == "negative":
                img.invertPixels()
                return img
            p = QPainter(img)
            if key in ("fade", "out"):
                from math import sin
                from InstructionX_UIKit import T
                from PySide6.QtGui import QColor
                p.fillRect(img.rect(), QColor(T("color.bg.subtle")))
                p.setPen(QColor(T("color.primary")))
                for x in range(0, w, 3):
                    envelope = x/w if key == "fade" else 1-x/w
                    a = round(h*.42*envelope*(.62+.38*sin(x*.25+u*6)))
                    p.drawLine(x, h//2-a, x, h//2+a)
                p.drawLine(round(w*u), 0, round(w*u), h)
            else:
                end = _media_still(size, round(90*u)+220, 6)
                end = end.flipped(Qt.Horizontal)
                d = round(w*u)
                if key == "mix":
                    p.setOpacity(u)
                elif key == "left":
                    p.setClipRect(w-d, 0, d, h)
                elif key == "down":
                    p.setClipRect(0, 0, w, round(h*u))
                elif key == "right":
                    p.setClipRect(0, 0, d, h)
                elif key == "center":
                    p.setClipRect((w-d)//2, 0, d, h)
                else:
                    p.translate(w-d, 0)
                p.drawImage(0, 0, end)
            p.end()
            return img

        def cover(self, req):
            self.put_cover(req, self.picture(req.source_id, req.size, .48))

        def start(self, req):
            self.active, self.u = req, 0.
            self.tick()
            self.timer.start()

        def seek(self, req, value):
            self.u = value
            self.tick()

        def stop(self, req):
            if req == self.active:
                self.timer.stop()
                self.active = None

        def tick(self):
            if self.active:
                frame = self.picture(self.active.plan.preset.id, (640, 360), self.u)
                self.set_preview(self.active, frame, self.u)
                self.u = (self.u+1/60) % 1

        def commit(self, event):
            plan = event.after
            plan.target.validate(self.seq, plan.preset)
            rev = self.seq.revision+1
            clips, ids = [], []
            for c in self.seq.clips:
                if c.id in event.targets and (not plan.span or not ids):
                    ids.append(f"FX-{rev}-{c.id}")
                    instance = EffectInstance(ids[-1], plan.preset.id, plan.preset.version, plan.parameters)
                    if plan.span:
                        self.current_cut = replace(instance, duration=plan.span[1]-plan.span[0], align=plan.align)
                    else:
                        i = plan.positions[event.targets.index(c.id)]
                        c = replace(c, effects=(*c.effects[:i], instance, *c.effects[i:]))
                clips.append(c)
            self.seq = replace(self.seq, revision=rev, clips=tuple(clips))
            choices = self.targets()
            t = next(t for t in choices if t.clips == event.targets and t.cut == plan.target.cut)
            self.confirm_effect(event.operation_id, self.seq, t, instance_ids=ids, choices=choices)

    return Example()


def spatial_audio_panner():
    """在模拟 7.1.4 布局中调整声对象，低频效果通道独立路由。

    拖动海风或右侧高度轴，切到正视确认纵深保持不变。在多选状态用下拉框添加对象，也可在透视中指定操作平面。

    位置落在第 180 帧。示例将结果写到本地轨迹供查看，真实的自动化、监听和扬声器路由交给宿主。
    """
    from dataclasses import replace
    from InstructionX_UIKit.components import SpatialAudioPanner
    from InstructionX_UIKit.media import ChannelLayout, Channel, SoundObject

    class Example(SpatialAudioPanner):
        def __init__(self):
            super().__init__()
            self.viewport().setMinimumHeight(304)
            speakers = (("L", -.65, .75, 0), ("C", 0, .94, 0), ("R", .65, .75, 0),
                        ("Ls", -1, -.14, 0), ("Rs", 1, -.14, 0),
                        ("Lrs", -.68, -.73, 0), ("Rrs", .68, -.73, 0),
                        ("Ltf", -.85, .44, 1), ("Rtf", .85, .44, 1),
                        ("Ltr", -.85, -.44, 1), ("Rtr", .85, -.44, 1))
            channels = [Channel(i, name, name, (x, y, z)) for i, (name, x, y, z) in enumerate(speakers)]
            self.set_layout(ChannelLayout(1, (*channels, Channel(11, "LFE", "LFE")), "7.1.4"))
            self.set_objects((SoundObject("01", (-.46, .29, .52), "浪花"),
                              SoundObject("02", (.28, -.42, .14), "人声"),
                              SoundObject("03", (.60, .44, .36), "海风", spread=.24, gain_db=-3,
                                          trajectory=((0, (-.42, .63, .14)), (120, (.14, .55, .21)),
                                                      (180, (.60, .44, .36))))), 1)
            self.select(("03",))
            self.set_automation(180, write=True, window=(0, 360))
            self.position_requested.connect(self.commit)

        def commit(self, event):
            objects = {o.id: o for o in self.objects()}
            for obj in event.after:
                keys = dict(obj.trajectory)
                if event.context["write"]:
                    keys[event.context["frame"]] = obj.xyz
                objects[obj.id] = replace(obj, version=obj.version+1, trajectory=tuple(sorted(keys.items())))
            self.set_objects(objects.values(), event.base_revision+1, operation_id=event.operation_id)

    return Example()


def spectrum_analyzer():
    """从模拟分析总线接收单边频谱，观察窄峰和随时间移动的频带。

    切到瀑布或叠加，移动探针查读历史，点击固定频率，横向拖动选择频带。冻结后等待数秒再恢复。

    示例直接合成分析值。接入工程时由音频工作线程加窗、执行 FFT 并提供参考量和样本位置。
    """
    import numpy as np
    from PySide6.QtCore import QTimer
    from InstructionX_UIKit.components import SpectrumAnalyzer
    from InstructionX_UIKit.media import SpectrumFormat

    class Example(SpectrumAnalyzer):
        def __init__(self):
            super().__init__(history_rows=192)
            self.viewport().setMinimumHeight(264)
            self.set_format(SpectrumFormat(1, 48000, 4096, "Hann", 1024, reference=1., corrected=True))
            self.set_axis(20, 20000)
            self.set_probe(1019.53125, pinned=False)
            self.rng = np.random.default_rng(12)
            self.f = np.log2(1+np.arange(2049)*48000/4096)
            self.serial = 0
            for _ in range(192):
                self.tick()
            self.timer = QTimer(self, interval=21)
            self.timer.timeout.connect(self.tick)

        def tick(self):
            t = self.serial*1024/48000
            f = self.f
            floor = -39-1.48*(f-8)**2+5*np.sin(f*4+t*2)
            wave = 18*np.exp(-((f-9.4-2*np.sin(2*t))/.58)**2)
            wave += 11*np.exp(-((f-7.6-.8*np.sin(3*t))/.34)**2)
            db = floor+wave+self.rng.normal(0, 5, len(f))
            db[87] = -24+6*np.sin(5*t)
            self.push_bins(10**(np.minimum(-1, db)/20), version=1, serial=self.serial, sample=self.serial*1024)
            self.serial += 1

        def on_ui_deactivated(self):
            self.timer.stop()
            super().on_ui_deactivated()

        def on_ui_activated(self):
            super().on_ui_activated()
            self.timer.start()

    return Example()


def loudness_history():
    """在模拟节目总线上查看独立的瞬时、短时、综合响度和真峰值。

    横向拖动请求复测，点击曲线固定对照值。切换目标查看偏差，重置时只更换当前测量会话。

    示例用合成读数模拟仪表服务。生产项目由宿主从源信号独立计算选区和整段统计。
    """
    from math import sin
    from PySide6.QtCore import QTimer
    from InstructionX_UIKit.components import LoudnessHistory
    from InstructionX_UIKit.media import LoudnessSession, LoudnessMetrics

    class Example(LoudnessHistory):
        def __init__(self):
            super().__init__()
            self.viewport().setMinimumHeight(204)
            self.set_targets((("项目 A  ·  −23 LUFS", -23), ("项目 B  ·  −16 LUFS", -16)))
            self.set_target(-23)
            self.begin(7)
            for _ in range(900):
                self.tick()
            self.timer = QTimer(self, interval=200)
            self.timer.timeout.connect(self.tick)
            self.interval_selected.connect(self.measure)
            self.reset_requested.connect(self.reset_bus)

        def begin(self, sid, token=None):
            self.n, self.sid = 0, sid
            self.set_session(LoudnessSession(sid, "节目总线", 0, "模拟", .4, 3), operation_id=token)

        def tick(self):
            self.n += 1
            t = self.n/5
            s = -21+3.2*sin(t*.16)+1.8*sin(t*.54)
            m = s+3.4*sin(t*1.32)+2.7*sin(t*2.46)
            self.append_metrics(LoudnessMetrics(self.sid, self.n, t,
                                m if t >= .4 else None, s if t >= 3 else None,
                                -21.6 if t >= 3 else None, 6.4 if t >= 3 else None, -1.7))

        def measure(self, req):
            selected = -21.6+1.4*sin(float(req.interval.start)/10)
            result = LoudnessMetrics(self.sid, self.n, req.interval.end, integrated=selected)
            self.set_interval_result(req, result)

        def reset_bus(self, req):
            self.begin(self.sid+1, req.operation_id)

        def on_ui_deactivated(self):
            self.timer.stop()
            super().on_ui_deactivated()

        def on_ui_activated(self):
            super().on_ui_activated()
            self.timer.start()

    return Example()


def channel_matrix():
    """将模拟的八路输入折到六路输出，检查两路 −3 dB 发送草稿和叠加提示。

    单击交叉点切换连接，双击输入增益。框选多个单元后统一设值。还原或应用路由，观察实际连接数。

    设备权限、允许的端口对、增益范围和最终确认来自示例宿主。同相上界只是对照值，不会自动改变增益。
    """
    from InstructionX_UIKit.components import ChannelMatrix
    from InstructionX_UIKit.media import Channel, GainRange, RoutePorts

    class Example(ChannelMatrix):
        def __init__(self):
            super().__init__()
            self.viewport().setMinimumHeight(202)
            roles = ("L", "R", "C", "LFE", "Ls", "Rs", "Lrs", "Rrs")
            inputs = tuple(Channel(i, name, name) for i, name in enumerate(roles))
            outputs = tuple(Channel(j+100, name, name) for j, name in enumerate(roles[:6]))
            allowed = {(a.id, b.id): "" for a in inputs for b in outputs}
            self.set_ports(RoutePorts(1, inputs, outputs, GainRange(-60, 12, .5), allowed))
            self.set_routes({(n, n+100): 0. for n in range(6)}, 1)
            self.edit_routes(((6, 104), (7, 105)), -3.)
            self.focus_cell(6, 104)
            self.routes_requested.connect(self.apply)

        def apply(self, event):
            routes = self.routes()
            for change in event.after:
                if change.after is None:
                    routes.pop(change.pair, None)
                else:
                    routes[change.pair] = change.after
            self.set_routes(routes, event.base_revision+1, operation_id=event.operation_id)

    return Example()


def export_panel():
    """模拟导出队列，预览首尾帧。此示例不编码、不写文件。

    切换整段与入出点，检查帧数和预估大小。切换封装查看兼容提示。加入队列后仍可修改草稿，点击取消、重试或查看任务详情。

    示例宿主仅演示任务协议。首次新任务模拟编码服务中断，重试时重新预检。真实项目需要自行接入目录核验、原片重连、编码和任务存储。
    """
    from dataclasses import replace
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
    from InstructionX_UIKit.components import ExportPanel, Button
    from InstructionX_UIKit.media import (ExportProject, ExportPreset, ExportSource, ExportCapability,
                                          ExportVideo, ExportAudio, ExportJob)

    class Example(QWidget):
        def __init__(self):
            super().__init__()
            root = QVBoxLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            self.info = QLabel("模拟任务队列  ·  不生成文件", self)
            root.addWidget(self.info)
            v = self.panel = ExportPanel(self)
            root.addWidget(v, 1)
            self.project = ExportProject("海岸", 12, 60, (0, 960), (ExportSource("云层", 1, (0, 960)),),
                                         marked=(120, 480), selection=(120, 300), languages=("中文", "English"))
            self.counter = 8
            video = ExportVideo("H.264", (3840, 2160), 60, "Rec.709", 60_000_000)
            audio = ExportAudio("AAC", 48000, 320_000, "主输出", "混合", (1, 2), "双声道")
            hd = replace(video, size=(1920, 1080), bitrate=12_000_000)
            alt = replace(video, codec="VP9", bitrate=35_000_000)
            opus = replace(audio, codec="Opus")
            v.set_project(self.project)
            v.set_capabilities((ExportCapability("MP4", (video, hd), (audio,), ("burn", "embed", "sidecar"), "模拟"),
                                ExportCapability("WebM", (alt,), (opus,), ("burn", "sidecar"), "模拟")),
                               allow_overwrite=True)
            preset = ExportPreset("4k", "海岸 4K", 1, "MP4", video, audio)
            v.set_presets((preset, replace(preset, id="hd", title="海岸 HD", video=hd),
                           replace(preset, id="web", title="海岸 WebM", video=alt, audio=opus, container="WebM")))
            v.set_destination("影片 / 交付", "海岸短片_4K.mp4")
            v.browse_requested.connect(self.browse)
            v.preview_requested.connect(self.preview)
            v.preflight_requested.connect(self.preflight)
            v.export_requested.connect(self.start)
            v.retry_requested.connect(self.retry)
            v.cancel_requested.connect(self.cancel)
            v.log_requested.connect(self.log)
            v.set_jobs((ExportJob(8, 3, v.export_spec(), "running", "模拟编码", .64, 18),))
            self.timer = QTimer(self, interval=500)
            self.timer.timeout.connect(self.tick)
            self.advance = Button("模拟修改项目", parent=self)
            self.advance.clicked.connect(self.edit)
            root.addWidget(self.advance)

        def edit(self):
            self.project = replace(self.project, revision=self.project.revision+1)
            self.panel.set_project(self.project)

        def browse(self, folder):
            self.panel.set_destination("影片 / 备选", self.panel.export_spec().filename)

        def preview(self, req):
            w = max(16, min(req.size[0], int(req.size[1]*16/9)))
            self.panel.set_preview(req, _media_still((w, max(9, int(w*9/16))), req.frame))

        def preflight(self, req):
            self.panel.set_preflight(req, writable=True, available=True, services=True,
                                     exists=req.spec.filename == "冲突.mp4")

        def start(self, req):
            self.counter += 1
            stage = "queued" if req.spec.policy == "queue" else "running"
            self.panel.set_jobs((ExportJob(self.counter, 1, req.spec, stage, "模拟队列", 0.,
                                           operation_id=req.operation_id),))

        def retry(self, job_id, req):
            self.start(req)

        def cancel(self, key, version):
            job = self.panel.jobs()[key]
            self.panel.set_jobs((replace(job, version=version+1, state="cancelled", phase="模拟取消"),))

        def log(self, job):
            self.info.setText(job.log)

        def tick(self):
            for job in self.panel.jobs().values():
                if job.terminal:
                    continue
                if job.state == "queued" and any(j.state == "running" for j in self.panel.jobs().values()):
                    continue
                p = min(1., job.progress+.01)
                j = replace(job, version=job.version+1, progress=p, state="running", phase="模拟编码",
                            remaining=(1-p)*50)
                if j.id == 9 and p >= .08:
                    j = replace(j, state="failed", reason="模拟服务中断", log="模拟任务 09  ·  服务已恢复，可重试")
                elif p == 1:
                    j = replace(j, state="completed", phase="模拟完成，未写入文件")
                self.panel.set_jobs((j,))

        def on_ui_activated(self):
            self.timer.start()
            self.panel.on_ui_activated()

        def on_ui_deactivated(self):
            self.timer.stop()
            self.panel.on_ui_deactivated()

        def showEvent(self, event):
            super().showEvent(event)
            self.on_ui_activated()

        def hideEvent(self, event):
            self.on_ui_deactivated()
            super().hideEvent(event)

    return Example()


def media_workbench():
    """把检视器、素材库、多轨时间线和播放控制放在同一个海岸短片工程里。

    拖动灯塔轮廓上的点，切分镜头后点击「向后一位」。查看原声和关联片段如何跟随，再到「字幕校对」修改文字，返回剪辑页面撤销。

    4K 工程使用 960 × 540 的预览代理。素材由窗口绘制，波形不播放声音，输出页仅模拟队列，不写入文件。复制完整代码即可独立运行。
    """
    from demo.media_workbench import MediaWorkbench

    window = MediaWorkbench()  # 示例窗口，复制完整代码时会一并附上窗口和工程模型。
    return window
