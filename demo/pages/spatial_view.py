# -*- coding: utf-8 -*-
"""空间视图工作台。数据源、异步加载与演示操作全部属于本页。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from PySide6.QtCore import QSignalBlocker, QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from InstructionX_UIKit.components import Button, ComboBox, SegmentedControl, Slider, SpatialView, Switch
from InstructionX_UIKit.spatial import FrameMeta, SpatialScene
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


class SpatialWorkbench(Card):
    """读取本地公开数据。页面离开后取消后台工作并停止绘图。"""

    def __init__(self, parent=None, *, root=None):
        super().__init__(parent=parent)
        self.root = data.DATA if root is None else root
        self.sequence = None
        self.paths = ()
        self._job = None
        self._stop = None
        self._poll = QTimer(self)
        self._poll.setInterval(40)
        self._poll.timeout.connect(self._collect)
        self._serial = 0
        self.view = SpatialView(self)
        self.view.setMinimumHeight(T("layout.control.h.md") * 14)
        self.angles = _choices(self, "观察视角", ["自由视角", "俯视", "跟随"], self._angle)
        self.tools = _choices(self, "操作工具", ["选择", "测距", "地面"], self._tool)
        self.panel_btn = _button(self, "检查器", self._toggle_panel)
        self.reload = _button(self, "重新读取", self._reload)
        self.download = _button(self, "下载数据", self._download, "link")
        self.fit = _button(self, "全图", self.view.fit_scene)
        self.restore = _button(self, "复位", self._reset)
        self.layout().addWidget(flow_row(self.angles, self.tools, self.restore, self.fit, self.panel_btn))
        body = QHBoxLayout()
        body.setSpacing(T("layout.gutter"))
        body.addWidget(self.view, 1)
        self.panel = QWidget(self)
        self.panel.setFixedWidth(T("layout.control.h.md")*9)
        set_property(self.panel, "role", "plain")
        body.addWidget(self.panel)
        self.layout().addLayout(body)
        self._make_panel()
        self.status = label(self, "", "sm", role="secondary", wrap=True)
        self.status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.layout().addLayout(_row(self.status, self.download, self.reload))
        self.view.camera_changed.connect(self._angle_changed)
        self.view.tool_changed.connect(self._tool_changed)
        self.view.selection_changed.connect(self._selection)
        self.view.measurement_finished.connect(self._measure)
        self.view.backend_changed.connect(self._backend)
        self._reload()

    def _make_panel(self):
        panel = QVBoxLayout(self.panel)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(T("layout.card.gap"))
        self.inspect = label(self.panel, "点选地图查看原始索引和坐标", "sm", role="secondary", wrap=True)
        self.stats = label(self.panel, "", "sm", role="secondary", wrap=True)
        self.dataset = ComboBox(parent=self.panel, placeholder="选择本地数据集")
        self.dataset.setAccessibleName("本地数据集")
        self.dataset.currentIndexChanged.connect(self._load)
        self.resolution = _choices(self.panel, "地图细节", ["融合图", "逐站全量"], self._load)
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
        panel.addWidget(label(self.panel, "点云图层", "md", "semibold"))
        panel.addWidget(self.color)
        panel.addLayout(_row(label(self.panel, "点径", "sm"), self.diameter, self.diameter_text))
        panel.addWidget(label(self.panel, "Blender 转台", "md", "semibold"))
        panel.addWidget(self.sensitivity)
        panel.addLayout(_row(label(self.panel, "反转滚轮", "sm"), None, self.reverse))
        panel.addStretch(1)
        panel.addWidget(label(self.panel, "选区与测量", "md", "semibold"))
        panel.addWidget(self.inspect)

    def _download(self):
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
        with QSignalBlocker(self.dataset):
            self.dataset.clear()
            self.dataset.addItems([p.stem.split("_", 1)[0].replace("stairs", "室内楼梯") for p in self.paths])
        self._load()

    def _load(self, *_):
        self._stop_job()
        self.sequence = None
        self.view.reset_stream()
        self.stats.clear()
        self._serial += 1
        if not self.paths:
            self.status.setText("将下载的 ZIP 放入 data/spatial/，然后重新读取。")
            self.view.set_texts({"empty": "下载公开地图后即可本地浏览"})
            return
        self.view.set_texts({"empty": "正在读取本地地图…"})
        self.status.setText("正在后台读取扫描数据")
        self._stop = Event()
        stop = self._stop
        self._cancel_connection = self.destroyed.connect(lambda *_: stop.set())
        self._job = _IO.submit(data.read_sequence, self.paths[self.dataset.currentIndex()],
                               full=bool(self.resolution.current()), cancelled=self._stop.is_set)
        if self.isVisible():
            self._poll.start()

    def _collect(self):
        if self._job is None or not self._job.done():
            return
        self._poll.stop()
        job, self._job = self._job, None
        try:
            sequence = job.result()
        except (ValueError, OSError, EOFError, RuntimeError, data.BadZipFile) as exc:
            self.view.set_texts({"empty": "本地地图不可用"})
            self.status.setText(f"读取失败 · {exc}")
            return
        self.sequence = sequence
        meta = FrameMeta(source=sequence.name, session=str(self._serial))
        self.view.activate_session(meta.source, meta.session, clock_id="recording")
        self.view.set_scene(SpatialScene(meta, revision=1, clouds=sequence.clouds, clock_id="recording"))
        self.view.set_texts({})
        self.view.set_config(height_range=(sequence.bounds[0][2], sequence.bounds[1][2]+1.e-6))
        self.color.set_item_enabled(1, any(b.intensity is not None for b in sequence.clouds))
        if self.color.current() == 1 and not any(b.intensity is not None for b in sequence.clouds):
            self.color.set_current(0)
        self._reset()
        self._backend()

    def _backend(self, *_):
        if self.sequence is not None:
            api = self.view.diagnostics().get("capabilities", {}).get("api", self.view.backend)
            self.stats.setText(f"{self.sequence.count:,} 点  ·  {len(self.sequence.scans)} 个测站  ·  {api}")
            self.status.setText("中键旋转    Shift + 中键平移    滚轮定点缩放    中键单击锁定中心")

    def _angle(self, mode):
        self.view.set_camera(("orbit", "top", "follow")[mode])
        if self.sequence and mode != 2:
            self.view.set_camera(self.view.camera.fitted(*self.sequence.bounds))

    def _angle_changed(self, camera):
        self.angles.set_current(camera.camera, emit=False)

    def _reset(self):
        self._angle(0)

    def _tool(self, index):
        self.view.set_tool(("select", "measure", "ground")[index])
        self.view.setFocus()

    def _tool_changed(self, key):
        self.tools.set_current(("select", "measure", "ground").index(key), emit=False)

    def _color(self, index):
        self.view.set_config(color_mode=("height", "intensity", "mono")[index])

    def _diameter(self, size):
        self.diameter_text.setText(f"{size} px")
        self.view.set_config(point_size=size)

    def _toggle_panel(self):
        self.panel.setVisible(self.panel.isHidden())

    def _navigation(self, *_):
        self.view.set_navigation(sensitivity=self.sensitivity.current(), reverse_wheel=self.reverse.isChecked())

    def _selection(self, item):
        if item is None:
            self.inspect.setText("点选地图查看原始索引和坐标")
        else:
            coords = "  ·  ".join(f"{n:.2f}" for n in item.point)
            self.inspect.setText(f"{item.object_id}  /  {item.source_id}\n{coords} m")

    def _measure(self, result):
        self.inspect.setText(f"空间 {result.distance:.2f} m   平面 {result.horizontal:.2f} m\n高差 {result.delta_z:+.2f} m")

    def showEvent(self, event):
        super().showEvent(event)
        if self._job is not None:
            self._poll.start()
        elif getattr(self, "_resume_load", False):
            self._resume_load = False
            self._load()

    def hideEvent(self, event):
        if self._job is not None:
            self._stop_job()
            self._resume_load = True
        self._poll.stop()
        super().hideEvent(event)


def create_page():
    return make_page("SpatialView 空间视图（EXP）",
                     "用实测激光扫描浏览三维环境。中键单击锁定旋转中心，按 C 解除，按 R 复位。",
                     [SpatialWorkbench()])
