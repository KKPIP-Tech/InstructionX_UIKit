# -*- coding: utf-8 -*-
"""蓝图 Demo 页（BP_SPEC §7）。

展示 ``InstructionX_UIKit.blueprint`` 节点图组件的完整用法：

- 顶部工具条：运行 / 单步 / 重置 / 适应视图 / 保存 JSON / 加载 JSON /
  恢复示例图 / 大图基准 +
  状态标签；
- 中央 ``BlueprintCanvas``：预置「开始→加载图像→预处理→模型推理→
  后处理→保存结果」流水线（exec 链 + image/tensor 数据引脚混排）；
- 右侧属性面板：选中节点时显示其类型 / 标题 / 状态，并用
  ``playground.ParamForm`` 编辑属性（写回 ``node.properties``）；
- ``GraphNodeVisualContribution``：由本 Demo 提供 CNN 节点视觉 QWidget，
  展示宿主如何传入节点视觉内容和生命周期回调；
- 「用法与命名空间」页签：全部节点类型注册在 ``owner="uikit-demo"``
  命名空间（标准用法示范），另在 ``owner="other-plugin"`` 下注册同名
  但引脚定义不同的 ``load_image``，用小画布展示两个 owner 互不影响。

**纯模拟说明**：本页的「运行 / 单步」只驱动 ``ExecutionController``
的 UI 状态指示（running / done / 耗时徽标 / 路径高亮），不执行任何
真实业务逻辑（不读图、不跑模型）。

节点体说明：``body_builder`` 注入的属性编辑控件在画布内被画布置为
鼠标透明（避免与节点拖拽冲突），仅作展示；实际编辑请用右侧属性面板，
两者写回的都是同一份 ``node.properties``。
"""

import json
import math
import os
import random
import time
from functools import partial
from pathlib import Path

from PySide6.QtCore import (
    QEvent, QIODevice, QObject, QPointF, QRectF, QSaveFile, QSignalBlocker, Qt, QTimer,
)
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from InstructionX_UIKit.blueprint import (
    BlueprintCanvas,
    BlueprintGraph,
    BlueprintNode,
    GraphNodeVisualContribution,
    GraphNodeVisualRegistry,
    NodeRegistry,
    register_node_type,
)
from InstructionX_UIKit.components import Button, LineEdit, SegmentedControl
from InstructionX_UIKit.components.combo_box import ComboBox
from InstructionX_UIKit.components.slider import Slider
from InstructionX_UIKit.components.spin_box import SpinBox
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import CodeBlock, hint_label
from .playground import ParamForm

__all__ = ["create_page", "register_demo_node_types", "PROPERTY_SCHEMAS"]

#: offscreen 下降级读写当前工作目录的该文件（不弹文件对话框）
FALLBACK_JSON = "blueprint_demo.json"

#: 本演示页的注册表命名空间：全部节点类型注册在该 owner 下（标准用法示范）
DEMO_OWNER = "uikit-demo"
#: 命名空间隔离小节用的第二个 owner：注册同名异定义的 load_image 做对照
OTHER_OWNER = "other-plugin"
# 本 Demo 自己提供的视觉贡献 ID，UIKit 只消费宿主传入的注册表。
DEMO_VISUAL_ID = "uikit-demo.cnn-card"

# 大图 Demo 的固定规模。数据与生成逻辑属于 Demo，UIKit 只提供图模型和画布。
LARGE_GRAPH_NODE_COUNT = 1_000
LARGE_GRAPH_EDGE_COUNT = 5_000

# ---------------------------------------------------------------------------
# 节点属性 schema（右侧属性面板用）
#   ("int",    key, 标签, 默认, 最小, 最大)
#   ("float",  key, 标签, 默认, 最小, 最大)
#   ("choice", key, 标签, 默认, options)
#   ("text",   key, 标签, 默认)
#   ("bool",   key, 标签, 默认)
# ---------------------------------------------------------------------------
PROPERTY_SCHEMAS = {
    "load_image": [
        ("text", "path", "文件路径", "demo/input.png"),
        ("choice", "mode", "色彩模式", "RGB", ["RGB", "RGBA", "L"]),
    ],
    "noise": [
        ("int", "seed", "随机种子", 42, 0, 99999),
        ("text", "shape", "形状", "1x3x224x224"),
    ],
    "resize": [
        ("int", "width", "宽度", 640, 16, 4096),
        ("int", "height", "高度", 480, 16, 4096),
        ("choice", "interpolation", "插值", "bilinear",
         ["nearest", "bilinear", "bicubic", "lanczos"]),
    ],
    "normalize": [
        ("float", "mean", "均值", 0.5, 0.0, 1.0),
        ("float", "std", "标准差", 0.5, 0.01, 1.0),
    ],
    "gaussian_blur": [
        ("int", "radius", "半径", 5, 0, 50),
    ],
    "edge_detect": [
        ("choice", "method", "算法", "sobel", ["sobel", "canny", "laplacian"]),
        ("int", "threshold", "阈值", 128, 0, 255),
    ],
    "cnn": [
        ("int", "layers", "层数", 18, 1, 200),
        ("int", "channels", "通道数", 64, 8, 1024),
        ("text", "visual_note", "视觉说明", "Demo 提供的节点视觉"),
    ],
    "transformer": [
        ("int", "layers", "层数", 6, 1, 48),
        ("int", "heads", "注意力头", 8, 1, 32),
    ],
    "fusion": [
        ("float", "weight", "融合权重", 0.5, 0.0, 1.0),
    ],
    "save_result": [
        ("text", "path", "输出路径", "output/result.png"),
        ("choice", "format", "格式", "png", ["png", "jpg", "npy"]),
    ],
    "log_output": [
        ("choice", "level", "级别", "info", ["debug", "info", "warning", "error"]),
    ],
    "perf_probe": [
        ("int", "warn_ms", "告警阈值 ms", 500, 0, 100000),
        ("bool", "enabled", "启用", True),
    ],
}


def _defaults(type_name: str) -> dict:
    """取某节点类型的属性默认值字典。"""
    return {spec[1]: spec[3] for spec in PROPERTY_SCHEMAS.get(type_name, [])}


def apply_defaults(node) -> None:
    """把 schema 默认属性以 setdefault 方式写入 ``node.properties``。"""
    for key, value in _defaults(node.type_name).items():
        node.properties.setdefault(key, value)


def _validate_demo_properties(data) -> None:
    """只校验 Demo 自己需要读入编辑器的值，不解释其他宿主的未知字段。"""
    if not isinstance(data, dict):
        raise ValueError("蓝图文件需要对象")
    graph = data.get("graph", data)
    if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list):
        raise ValueError("蓝图缺少节点列表")
    for record in graph["nodes"]:
        if not isinstance(record, dict) or not isinstance(record.get("properties", {}), dict):
            raise ValueError("节点或属性格式无效")
        properties = record.get("properties", {})
        for spec in PROPERTY_SCHEMAS.get(record.get("type_name"), ()):
            kind, key, label, default = spec[:4]
            value = properties.get(key, default)
            if kind in ("int", "float"):
                valid = (type(value) in (int, float) and math.isfinite(value)
                         and spec[4] <= value <= spec[5]
                         and (kind == "float" or int(value) == value))
            elif kind == "choice":
                valid = value in spec[4]
            elif kind == "bool":
                valid = isinstance(value, bool)
            else:
                valid = isinstance(value, str)
            if not valid:
                raise ValueError(f"示例节点的“{label}”取值无效")


# ---------------------------------------------------------------------------
# body_builder：节点体内嵌属性编辑控件（写回 node.properties）
# 注：画布将节点体置为鼠标透明（避免与拖拽冲突），此处控件作展示用；
# 交互编辑由右侧属性面板完成。
# ---------------------------------------------------------------------------

class _BodyBinding(QObject):
    """由示例控件持有，节点更新时同步显示值，销毁时自动断开。"""

    def __init__(self, node, control, key):
        super().__init__(control)
        self.node, self.key = node, key
        node.changed.connect(self.refresh)

    def refresh(self) -> None:
        control = self.parent()
        value = self.node.properties.get(self.key)
        if value is None:
            return
        with QSignalBlocker(control):
            if isinstance(control, ComboBox):
                control.setCurrentIndex(control.findData(value))
            else:
                control.setValue(int(value))


def _mini_label(text: str, parent) -> QLabel:
    lab = QLabel(text, parent)
    set_property(lab, "role", "tertiary")
    return lab


def _body_row(container, label, widget, node, key) -> None:
    row = QWidget(container)
    row.setAttribute(Qt.WA_TransparentForMouseEvents, False)
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    lay.addWidget(_mini_label(label, row))
    lay.addWidget(widget, 1)
    container.layout().addWidget(row)
    _BodyBinding(node, widget, key)
    # sm 控件实际绘制约 24–26px 高；NodeWidget 依容器 sizeHint 计算
    # 节点体区高度，构造期 sizeHint 偏小会导致行重叠，故显式保底
    row.setMinimumHeight(26)


def build_resize_body(node, container) -> None:
    """Resize 节点体：宽 / 高 SpinBox + 插值 ComboBox（写回 properties）。"""
    apply_defaults(node)
    width = SpinBox(16, 4096, int(node.properties["width"]), size="sm")
    width.valueChanged.connect(
        lambda v: node.properties.__setitem__("width", int(v)))
    _body_row(container, "宽", width, node, "width")
    height = SpinBox(16, 4096, int(node.properties["height"]), size="sm")
    height.valueChanged.connect(
        lambda v: node.properties.__setitem__("height", int(v)))
    _body_row(container, "高", height, node, "height")
    combo = ComboBox(size="sm")
    for item in ("nearest", "bilinear", "bicubic", "lanczos"):
        combo.addItem(item, item)
    combo.setCurrentIndex(max(0, combo.findData(node.properties["interpolation"])))
    combo.currentIndexChanged.connect(
        lambda i: node.properties.__setitem__("interpolation", combo.itemData(i)))
    _body_row(container, "插值", combo, node, "interpolation")


def build_blur_body(node, container) -> None:
    """高斯模糊节点体：半径 Slider（写回 properties）。"""
    apply_defaults(node)
    slider = Slider(minimum=0, maximum=50, value=int(node.properties["radius"]))
    slider.set_tip_enabled(False)
    slider.valueChanged.connect(
        lambda v: node.properties.__setitem__("radius", int(v)))
    _body_row(container, "半径", slider, node, "radius")


def build_transformer_body(node, container) -> None:
    """Transformer 节点体：层数 / 注意力头 SpinBox（写回 properties）。"""
    apply_defaults(node)
    layers = SpinBox(1, 48, int(node.properties["layers"]), size="sm")
    layers.valueChanged.connect(
        lambda v: node.properties.__setitem__("layers", int(v)))
    _body_row(container, "层数", layers, node, "layers")
    heads = SpinBox(1, 32, int(node.properties["heads"]), size="sm")
    heads.valueChanged.connect(
        lambda v: node.properties.__setitem__("heads", int(v)))
    _body_row(container, "头数", heads, node, "heads")


class _CnnCard(QFrame):
    """由 Demo 提供 CNN 节点视觉，直接观察当前节点的示例属性。"""

    def __init__(self, node, parent):
        super().__init__(parent)
        self.node = node
        set_property(self, "role", "card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        title = QLabel("Demo 节点视觉", self)
        set_font(title, "font.xs", "semibold")
        set_property(title, "role", "primary")
        layout.addWidget(title)
        self.note = QLabel(self)
        self.note.setTextFormat(Qt.PlainText)
        self.note.setWordWrap(True)
        set_property(self.note, "role", "tertiary")
        layout.addWidget(self.note)
        self.metrics = QLabel(self)
        self.metrics.setTextFormat(Qt.PlainText)
        set_property(self.metrics, "role", "secondary")
        layout.addWidget(self.metrics)
        node.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        values = self.node.properties
        self.note.setText(str(values.get("visual_note", "")))
        self.metrics.setText(
            f"层数 {values.get('layers', 0)}    通道数 {values.get('channels', 0)}")


def build_cnn_visual(node, parent):
    """将宿主节点数据交给当前示例的视觉控件。"""
    return _CnnCard(node, parent)


def destroy_cnn_visual(visual) -> None:
    """释放 Demo 创建的视觉 QWidget。"""
    visual.deleteLater()


# ---------------------------------------------------------------------------
# 节点类型注册（模块级；重复 import 时同名覆盖，安全）
# ---------------------------------------------------------------------------

_EXEC_IN = {"id": "in", "name": "进入", "data_type": "exec"}
_EXEC_OUT = {"id": "out", "name": "退出", "data_type": "exec"}


def register_demo_node_types() -> None:
    """注册 Demo 全部节点类型（分类：流程 / 输入 / 处理 / 模型 / 输出 / 工具）。

    库内置 ``start``（流程）之外注册 12 种；其中 resize /
    gaussian_blur / transformer 使用 ``body_builder``，CNN 使用本页注册的
    ``GraphNodeVisualContribution``。

    **标准用法示范**：全部类型注册到 ``owner=DEMO_OWNER`` 命名空间——
    同一应用内建议统一用自己的 owner 注册，与其他来源注册的同名类型
    互不覆盖（见「用法与命名空间」页签）。
    """
    # 统一为每次注册注入 owner 命名空间（等价于每个调用显式传 owner=...）
    _register = partial(register_node_type, owner=DEMO_OWNER)
    # -- 输入 -------------------------------------------------------------
    _register(
        "load_image", "加载图像", "输入",
        inputs=[dict(_EXEC_IN)],
        outputs=[dict(_EXEC_OUT),
                 {"id": "img", "name": "图像", "data_type": "image"}],
        accent="primary", description="从磁盘加载图像（image 输出）",
    )
    _register(
        "noise", "随机噪声", "输入",
        inputs=[dict(_EXEC_IN)],
        outputs=[dict(_EXEC_OUT),
                 {"id": "tensor", "name": "噪声", "data_type": "tensor"}],
        accent="primary", description="生成随机噪声张量（tensor 输出）",
    )
    # -- 处理 -------------------------------------------------------------
    _register(
        "resize", "Resize", "处理",
        inputs=[dict(_EXEC_IN),
                {"id": "img", "name": "图像", "data_type": "image"}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "img", "name": "图像", "data_type": "image"}],
        accent="warning", body_builder=build_resize_body,
        description="调整图像尺寸（宽 / 高 / 插值可编辑）",
    )
    _register(
        "normalize", "归一化", "处理",
        inputs=[dict(_EXEC_IN),
                {"id": "img", "name": "图像", "data_type": "image"}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "tensor", "name": "张量", "data_type": "tensor"}],
        accent="warning", description="图像归一化为张量（预处理）",
    )
    _register(
        "gaussian_blur", "高斯模糊", "处理",
        inputs=[dict(_EXEC_IN),
                {"id": "img", "name": "图像", "data_type": "image"}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "img", "name": "图像", "data_type": "image"}],
        accent="warning", body_builder=build_blur_body,
        description="高斯模糊（半径 Slider 可调）",
    )
    _register(
        "edge_detect", "边缘检测", "处理",
        inputs=[dict(_EXEC_IN),
                {"id": "tensor", "name": "张量", "data_type": "tensor"}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "img", "name": "边缘图", "data_type": "image"}],
        accent="warning", description="从张量提取边缘（后处理）",
    )
    # -- 模型 -------------------------------------------------------------
    _register(
        "cnn", "CNN 模块", "模型",
        inputs=[dict(_EXEC_IN),
                {"id": "tensor", "name": "张量", "data_type": "tensor"}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "tensor", "name": "特征", "data_type": "tensor"}],
        accent="danger", visual_id=DEMO_VISUAL_ID,
        description="卷积骨干（层数 / 通道数可编辑）",
    )
    _register(
        "transformer", "Transformer 模块", "模型",
        inputs=[dict(_EXEC_IN),
                {"id": "tensor", "name": "张量", "data_type": "tensor"}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "tensor", "name": "特征", "data_type": "tensor"}],
        accent="danger", body_builder=build_transformer_body,
        description="注意力模块（层数 / 头数可编辑）",
    )
    _register(
        "fusion", "融合", "模型",
        inputs=[dict(_EXEC_IN),
                {"id": "tensor_a", "name": "张量 A", "data_type": "tensor"},
                {"id": "tensor_b", "name": "张量 B", "data_type": "tensor"}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "tensor", "name": "融合", "data_type": "tensor"}],
        accent="danger", description="两路 tensor 加权融合",
    )
    # -- 输出 -------------------------------------------------------------
    _register(
        "save_result", "保存结果", "输出",
        inputs=[dict(_EXEC_IN),
                {"id": "img", "name": "图像", "data_type": "image"}],
        accent="success", description="把结果写出到磁盘",
    )
    _register(
        "log_output", "日志输出", "输出",
        inputs=[dict(_EXEC_IN),
                {"id": "msg", "name": "消息", "data_type": "any", "multi": True}],
        accent="success", description="打印任意数据到日志",
    )
    # -- 工具 -------------------------------------------------------------
    _register(
        "perf_probe", "性能探针", "工具",
        inputs=[dict(_EXEC_IN),
                {"id": "any_in", "name": "观测", "data_type": "any", "multi": True}],
        outputs=[dict(_EXEC_OUT),
                 {"id": "any_out", "name": "透传", "data_type": "any"}],
        accent="primary", description="统计上游耗时并透传数据",
    )


# 模块级注册（库内置 "start" 节点保证开箱即有）
register_demo_node_types()


def register_other_owner_types() -> None:
    """在 ``owner=OTHER_OWNER`` 下注册同名异定义类型（命名空间隔离演示）。

    与 ``DEMO_OWNER`` 下的 ``load_image`` 同名，但标题 / 引脚定义不同：
    该版本输出 ``mat``（tensor）而非 ``img``（image）。两个 owner 的
    同名类型在注册表中共存、互不影响。
    """
    register_node_type(
        "load_image", "载入图像（张量）", "IO",
        inputs=[dict(_EXEC_IN)],
        outputs=[dict(_EXEC_OUT),
                 {"id": "mat", "name": "张量", "data_type": "tensor"}],
        accent="primary", description="另一插件的同名类型：输出 tensor",
        owner=OTHER_OWNER,
    )


# 命名空间隔离演示用注册（模块级，幂等）
register_other_owner_types()


# ---------------------------------------------------------------------------
# exec 链拓扑排序
# ---------------------------------------------------------------------------

def exec_order(graph: BlueprintGraph) -> list:
    """按 exec 引脚连线做拓扑排序，返回节点 id 执行序列。

    只考虑目标引脚为 ``exec`` 类型的边；图中无 exec 边时回退为
    全部节点的插入序（保证「运行」总有可视反馈）。
    """
    exec_edges = []
    for edge in graph.edges():
        node = graph.node(edge.to_node)
        if node is None:
            continue
        pin = next((p for p in node.inputs if p.id == edge.to_pin), None)
        if pin is not None and pin.data_type == "exec":
            exec_edges.append(edge)
    if not exec_edges:
        return [n.id for n in graph.nodes()]
    involved = []
    for edge in exec_edges:
        for nid in (edge.from_node, edge.to_node):
            if nid not in involved:
                involved.append(nid)
    indeg = {nid: 0 for nid in involved}
    adj = {nid: [] for nid in involved}
    for edge in exec_edges:
        indeg[edge.to_node] += 1
        adj[edge.from_node].append(edge.to_node)
    queue = [nid for nid in involved if indeg[nid] == 0]
    order = []
    while queue:
        nid = queue.pop(0)
        order.append(nid)
        for nxt in adj[nid]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(involved):  # 有环：剩余按插入序兜底
        order.extend(nid for nid in involved if nid not in order)
    return order


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------

class _NodeTitleEdit(LineEdit):
    """由演示宿主处理标题校验，Enter 提交，Esc 撤销尚未提交的输入。"""

    def __init__(self, graph, node, canvas, parent):
        super().__init__(text=node.title, size="sm", parent=parent)
        self._graph = graph
        self._node = node
        self._canvas = canvas
        self._title = node.title
        self.setAccessibleName("节点标题")
        self.setToolTip("按 Enter 确认，Esc 取消")
        node.changed.connect(self._sync_title)
        self.editingFinished.connect(self._commit)
        self.returnPressed.connect(self._finish)

    def _sync_title(self):
        if self._title != self._node.title:
            self._title = self._node.title
            self.setText(self._title)

    def _commit(self):
        if self._graph.node(self._node.id) is not self._node:
            return
        title = self.text().strip()
        if title:
            self._graph.rename_node(self._node.id, title)
        self.setText(self._node.title)

    def _finish(self):
        self._commit()
        self._canvas.setFocus(Qt.OtherFocusReason)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.setText(self._node.title)
            self._canvas.setFocus(Qt.OtherFocusReason)
            event.accept()
            return
        super().keyPressEvent(event)


class BlueprintDemoPage(QWidget):
    """蓝图演示页：工具条 + 画布 + 右侧属性面板。

    公开属性（供测试 / 外部集成）：
        ``graph`` / ``canvas`` / ``status_label`` / ``panel_form``；
        ``delay_range``：运行模拟每节点随机耗时区间（ms），测试可置
        ``(0, 0)`` 加速。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.delay_range = (200, 800)
        self._order = []
        self._idx = 0
        self._t0 = 0.0
        self._gen = 0          # 运行世代：reset 后使旧定时器回调失效
        self._step_total = 0.0
        self._search_key = ""
        self._search_last = None
        self._group_number = 0
        self._paused_at = None
        self._remaining_ms = None
        self._node_started_at = 0.0
        self._graph_steps = None
        self._progress_due = 0.0
        self._graph_timer = QTimer(self)
        self._graph_timer.setSingleShot(True)
        self._graph_timer.setTimerType(Qt.PreciseTimer)
        self._graph_timer.timeout.connect(self._advance_graph_change)
        self._mode = "run"     # "run"（QTimer 连续）/ "step"（逐节点）

        self.graph = BlueprintGraph()
        # 先接默认属性槽，保证 NodeWidget 构建时 properties 已就位
        self.graph.node_added.connect(apply_defaults)
        # 标准用法示范：画布携带 owner，节点创建 / 创建菜单 / 节点体
        # 均按「DEMO_OWNER + 全局（内置 start 等）」范围解析
        self.visual_registry = GraphNodeVisualRegistry(self)
        self.visual_registry.register(GraphNodeVisualContribution(
            visual_id=DEMO_VISUAL_ID,
            node_type="cnn",
            title="Demo CNN 节点视觉",
            owner=DEMO_OWNER,
            version="1.0",
            factory=build_cnn_visual,
            destroy=destroy_cnn_visual,
        ))
        self.canvas = BlueprintCanvas(
            self.graph,
            self,
            owner=DEMO_OWNER,
            visual_registry=self.visual_registry,
        )

        root = QVBoxLayout(self)
        pad = T("layout.page.pad")
        root.setContentsMargins(pad, pad, pad, pad)
        root.setSpacing(T("layout.gutter"))
        head = QHBoxLayout()
        head.setSpacing(T("layout.header.gap"))
        title = QLabel("蓝图（节点图）", self)
        set_font(title, "font.title.lg", "bold")
        head.addWidget(title)
        self.undo_button = Button("撤销", size="sm", parent=self)
        self.redo_button = Button("重做", size="sm", parent=self)
        for button, key, callback in (
            (self.undo_button, QKeySequence.StandardKey.Undo, self.graph.undo),
            (self.redo_button, QKeySequence.StandardKey.Redo, self.graph.redo),
        ):
            button.setEnabled(False)
            shortcut = QKeySequence(key).toString(QKeySequence.NativeText)
            button.setToolTip(f"{button.text()}（{shortcut}）")
            button.clicked.connect(callback)
            head.addWidget(button)
        self.graph.history_changed.connect(self._update_history_buttons)
        head.addStretch(1)
        self.section_switch = SegmentedControl(["节点编辑", "用法与命名空间"], parent=self)
        head.addWidget(self.section_switch)
        root.addLayout(head)

        self.editor = QWidget(self)
        editor_layout = QVBoxLayout(self.editor)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(T("layout.gutter"))
        editor_layout.addWidget(hint_label(
            "拖动节点或分组标题移动，滚轮缩放，右键平移或创建节点。"
            "拖引脚连线，Shift 拖引脚改接，Esc 取消，Delete 删除。"))
        editor_layout.addLayout(self._build_toolbar())
        body = QHBoxLayout()
        body.setSpacing(T("layout.gutter"))
        body.addWidget(self.canvas, 1)
        self._graph_progress = QLabel(self.editor)
        self._graph_progress.setAlignment(Qt.AlignCenter)
        self._graph_progress.setWordWrap(True)
        self._graph_progress.setMinimumSize(self.canvas.minimumSize())
        self._graph_progress.setSizePolicy(self.canvas.sizePolicy())
        self._graph_progress.hide()
        body.addWidget(self._graph_progress, 1)
        self.panel = self._build_panel()
        body.addWidget(self.panel, 0)
        editor_layout.addLayout(body, 1)
        self.status_label = QLabel("就绪", self.editor)
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.setWordWrap(True)
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        set_property(self.status_label, "role", "secondary")
        editor_layout.addWidget(self.status_label)
        self.sections = QStackedWidget(self)
        self.sections.addWidget(self.editor)
        root.addWidget(self.sections, 1)

        self.guide = QScrollArea(self)
        self.guide.setFrameShape(QFrame.NoFrame)
        self.guide.setWidgetResizable(True)
        self.guide.setWidget(self._build_owner_section())
        self.sections.addWidget(self.guide)
        self.section_switch.currentChanged.connect(self._show_section)
        self._needs_initial_view = True
        self._needs_guide_view = True

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._complete_node)
        self.editor.installEventFilter(self)
        for changed in (self.graph.node_added, self.graph.node_removed,
                        self.graph.edge_added, self.graph.edge_removed,
                        self.graph.edge_reconnected):
            changed.connect(self._on_graph_edit)

        # 画布即时高亮，属性控件等松手或取消后再按最新选区生成。
        self.canvas.selection_changed.connect(self._refresh_edit_actions)
        self.canvas.selection_settled.connect(self._on_selection)
        self.canvas.node_rename_requested.connect(self._request_rename)
        self.canvas.node_properties_requested.connect(self._show_properties)
        self.graph.group_added.connect(self._refresh_edit_actions)
        self.graph.group_removed.connect(self._refresh_edit_actions)

        self._build_preset()
        self._refresh_edit_actions()
        self._on_selection([])

    def eventFilter(self, watched, event):
        if watched is getattr(self, "editor", None):
            if event.type() == QEvent.Hide:
                self.on_ui_deactivated()
            elif event.type() == QEvent.Show:
                self.on_ui_activated()
        elif event.type() == QEvent.WindowStateChange and watched is self.window():
            if watched.isMinimized():
                self.on_ui_deactivated()
            elif event.oldState() & Qt.WindowMinimized:
                self.on_ui_activated()
        return super().eventFilter(watched, event)

    def _can_run(self) -> bool:
        # 最小化后 Qt 可能再次派发子控件的 Show，窗口还原时却只有状态通知。
        return self.editor.isVisible() and not self.window().isMinimized()

    def on_ui_deactivated(self) -> None:
        """切页、隐藏或最小化时暂停建图并保留节点模拟时间。"""
        self._graph_timer.stop()
        if getattr(self, "_timer", None) is not None and self._timer.isActive():
            self._remaining_ms = max(0, self._timer.remainingTime())
            self._paused_at = time.perf_counter()
            self._timer.stop()

    def on_ui_activated(self) -> None:
        if self._graph_steps is not None and self._can_run():
            self._graph_timer.start(1)
        if self._paused_at is not None and self._can_run():
            elapsed = time.perf_counter() - self._paused_at
            self._t0 += elapsed
            self._node_started_at += elapsed
            delay = self._remaining_ms
            self._paused_at = self._remaining_ms = None
            self._timer.start(delay)

    def _on_graph_edit(self, *_args) -> None:
        if self._order:
            self.reset_run()
            self.status_label.setText("节点或连线已变更，模拟已重置")

    def showEvent(self, event) -> None:
        """首次进入才调整示例视图，切页回来保留用户的位置与缩放。"""
        super().showEvent(event)
        self.window().installEventFilter(self)
        self.on_ui_activated()
        if self._needs_initial_view:
            self._needs_initial_view = False
            if self.width() < 4 * T("layout.sidebar.w"):
                self._toggle_panel()
            self.layout().activate()
            self.sections.layout().activate()
            self.editor.layout().activate()
            self._frame_preset()

    def hideEvent(self, event) -> None:
        if not event.spontaneous():
            self.window().removeEventFilter(self)
        self.on_ui_deactivated()
        super().hideEvent(event)

    def _frame_preset(self) -> None:
        # 示例优先以原始大小展示可编辑节点，缩小时仍保留四周拖动空间。
        bounds = QRectF()
        for node in self.graph.nodes():
            bounds = bounds.united(QRectF(node.pos, node.size))
        self.canvas.fit_view()
        inset = 2 * T("layout.page.pad")
        zoom = min(1.0, self.canvas.width() / (bounds.width() + inset),
                   self.canvas.height() / (bounds.height() + inset))
        self.canvas.set_zoom(zoom)

    def _show_section(self, index: int) -> None:
        self.sections.setCurrentIndex(index)
        self.undo_button.setVisible(index == 0)
        self.redo_button.setVisible(index == 0)
        if index == 1 and self._needs_guide_view:
            self._needs_guide_view = False
            self.owner_canvas.fit_view()
            if self.owner_canvas.zoom() > 1.0:
                self.owner_canvas.set_zoom(1.0)

    def _update_history_buttons(self, undo: bool, redo: bool) -> None:
        if self._graph_steps is not None:
            return
        self.undo_button.setEnabled(undo)
        self.redo_button.setEnabled(redo)

    def _toggle_panel(self) -> None:
        show = self.panel.isHidden()
        if show:
            self._on_selection(self.canvas.selected_nodes(), opening=True)
        self.panel.setVisible(show)
        self.panel_button.setText("收起工具" if show else "编辑工具")

    # ------------------------------------------------------------------ 工具条
    def _build_toolbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(T("layout.inline.gap"))
        self.run_button = Button("运行", variant="primary", size="sm")
        self.run_button.clicked.connect(self.run_all)
        self.step_button = Button("单步", size="sm")
        self.step_button.clicked.connect(self.step_once)
        self.reset_button = Button("重置", size="sm")
        self.reset_button.clicked.connect(self.reset_run)
        self.fit_button = Button("适应视图", size="sm")
        self.fit_button.clicked.connect(self.canvas.fit_view)
        self.save_button = Button("保存 JSON", size="sm")
        self.save_button.clicked.connect(self.save_json)
        self.load_button = Button("加载 JSON", size="sm")
        self.load_button.clicked.connect(self.load_json)
        self.restore_preset_button = Button("恢复示例图", size="sm")
        self.restore_preset_button.clicked.connect(self._request_preset)
        self.large_graph_button = Button("大图基准", size="sm")
        self.large_graph_button.clicked.connect(self._request_large_graph)
        self.panel_button = Button("收起工具", size="sm", parent=self.editor)
        self.panel_button.clicked.connect(self._toggle_panel)
        for btn in (self.run_button, self.step_button, self.reset_button,
                    self.fit_button, self.save_button, self.load_button,
                    self.restore_preset_button, self.large_graph_button):
            bar.addWidget(btn)
        bar.addStretch(1)
        bar.addWidget(self.panel_button)
        return bar

    # ------------------------------------------------------------------ 属性面板
    def _build_panel(self) -> QFrame:
        panel = QFrame(self.editor)
        panel.setFrameShape(QFrame.Shape.StyledPanel)
        panel.setFixedWidth(300)
        lay = QVBoxLayout(panel)
        pad = T("layout.card.pad_x")
        lay.setContentsMargins(pad, T("layout.card.pad_top"), pad, T("layout.card.pad_bottom"))
        lay.setSpacing(T("layout.card.gap"))
        head = QLabel("编辑工具", panel)
        set_font(head, "font.title.sm", "semibold")
        lay.addWidget(head)
        search = QHBoxLayout()
        search.setSpacing(T("layout.inline.gap"))
        self.node_search = LineEdit(
            placeholder="节点标题、类型或 ID", size="sm", clearable=True, parent=panel)
        self.node_search.setAccessibleName("查找蓝图节点")
        self.node_search.returnPressed.connect(self._find_next)
        self.find_button = Button("查找", size="sm", parent=panel)
        self.find_button.clicked.connect(self._find_next)
        search.addWidget(self.node_search, 1)
        search.addWidget(self.find_button)
        lay.addLayout(search)
        groups = QHBoxLayout()
        groups.setSpacing(T("layout.inline.gap"))
        self.group_button = Button("分组", size="sm", parent=panel)
        self.ungroup_button = Button("解组", size="sm", parent=panel)
        self.snap_button = Button("吸附网格", size="sm", parent=panel)
        self.group_button.clicked.connect(self._group_selection)
        self.ungroup_button.clicked.connect(self._ungroup_selection)
        self.snap_button.clicked.connect(self._snap_selection)
        for button in (self.group_button, self.ungroup_button, self.snap_button):
            groups.addWidget(button, 1)
        lay.addLayout(groups)
        align = QHBoxLayout()
        align.setSpacing(T("layout.inline.gap"))
        self.align_mode = ComboBox(size="sm", parent=panel)
        self.align_mode.setAccessibleName("节点对齐方式")
        for label, key in (("左侧", "left"), ("水平居中", "hcenter"),
                           ("右侧", "right"), ("顶部", "top"),
                           ("垂直居中", "vcenter"), ("底部", "bottom")):
            self.align_mode.addItem(label, key)
        self.align_button = Button("对齐", size="sm", parent=panel)
        self.align_button.clicked.connect(self._align_selection)
        align.addWidget(self.align_mode, 1)
        align.addWidget(self.align_button)
        lay.addLayout(align)
        properties = QLabel("节点属性", panel)
        set_font(properties, "font.title.sm", "semibold")
        lay.addWidget(properties)
        scroller = self._property_scroll = QScrollArea(panel)
        scroller.setFrameShape(QFrame.NoFrame)
        scroller.setWidgetResizable(True)
        self._panel_host = QWidget(scroller)
        self._panel_node = None
        self._panel_hint = QLabel(self._panel_host)
        self._panel_hint.setWordWrap(True)
        self._panel_hint.setTextFormat(Qt.PlainText)
        set_property(self._panel_hint, "role", "tertiary")
        host_lay = QVBoxLayout(self._panel_host)
        host_lay.setContentsMargins(0, 0, 0, 0)
        host_lay.setSpacing(T("layout.field.gap"))
        scroller.setWidget(self._panel_host)
        lay.addWidget(scroller, 1)
        return panel

    def _find_next(self) -> None:
        keyword = self.node_search.text().strip()
        if not keyword:
            self.status_label.setText("请输入节点标题、类型或 ID")
            self.node_search.setFocus()
            return
        matches = self.canvas.search_nodes(keyword)
        if not matches:
            self._search_last = None
            self.status_label.setText("未找到匹配的节点")
            return
        index = 0
        if keyword.casefold() == self._search_key:
            for i, node in enumerate(matches):
                if node.id == self._search_last:
                    index = (i + 1) % len(matches)
                    break
        node = matches[index]
        self._search_key, self._search_last = keyword.casefold(), node.id
        self.canvas.focus_node(node.id)
        self.status_label.setText(f"匹配 {index + 1}/{len(matches)} · {node.title}")

    def _refresh_edit_actions(self, *_args) -> None:
        ids = self.canvas.selected_nodes()
        groups = [self.graph.group_for_node(nid) for nid in ids]
        self.group_button.setEnabled(len(ids) > 1 and not any(groups))
        self.ungroup_button.setEnabled(bool(groups) and groups[0] is not None
                                       and all(group is groups[0] for group in groups))
        self.snap_button.setEnabled(bool(ids))
        self.align_button.setEnabled(len(ids) > 1)

    def _group_selection(self) -> None:
        self._group_number += 1
        group = self.canvas.group_nodes(title=f"分组 {self._group_number}")
        if group:
            self.status_label.setText(f"{group.title} · 拖动组框标题可整体移动")

    def _ungroup_selection(self) -> None:
        if self.canvas.ungroup_nodes():
            self.status_label.setText("已解组，保留节点与连线")

    def _snap_selection(self) -> None:
        changed = self.canvas.snap_nodes(self.canvas.visible_grid_size())
        self.status_label.setText("选中节点已吸附网格" if changed else "选中节点已在网格上")

    def _align_selection(self) -> None:
        changed = self.canvas.align_nodes(self.align_mode.currentData())
        self.status_label.setText("已对齐选中节点" if changed else "选中节点已对齐")

    # -------------------------------------------------------- 命名空间隔离小节
    def _build_owner_section(self) -> QFrame:
        """命名空间隔离演示：同名类型在两个 owner 下共存、互不影响。

        左侧实时展示 ``NodeRegistry.spec`` 按 owner 查询的结果，右侧
        小画布以 ``owner=OTHER_OWNER`` 视角创建同名 ``load_image``
        （输出 ``mat``/tensor，与本页画布的 ``img``/image 版本不同）。
        """
        frame = QFrame(self)
        set_property(frame, "role", "card")
        lay = QVBoxLayout(frame)
        pad = T("layout.card.pad_x")
        lay.setContentsMargins(pad, T("layout.card.pad_top"), pad, T("layout.card.pad_bottom"))
        lay.setSpacing(T("layout.gutter"))
        lay.addWidget(hint_label(
            "节点类型、数据与运行逻辑由宿主提供。「运行」和「单步」只模拟界面状态，"
            "不会执行模型或读写节点中的文件。"))
        lay.addWidget(hint_label(
            "按住 Shift 从已连接的引脚拖到另一个同方向引脚即可改接。"
            "多条连线共用引脚时先单击选中要改接的线。按 Esc 或在空白处松手保留原线。"))
        lay.addWidget(CodeBlock(
            'register_node_type("resize", "调整尺寸", "处理", owner="uikit-demo")\n'
            'registry = GraphNodeVisualRegistry()\n'
            'canvas = BlueprintCanvas(\n'
            '    graph, owner="uikit-demo", visual_registry=registry)\n'
            'canvas.selection_settled.connect(update_form)  # 松手后按最终选区更新属性\n'
            'canvas.node_rename_requested.connect(edit_title)\n'
            'canvas.node_properties_requested.connect(show_properties)\n'
            '# 宿主创建节点和连线后，改接输入端并保留连线 ID\n'
            'graph.reconnect_edge(edge.id, to_node=target.id, to_pin="in")\n'
            'canvas.snap_nodes(canvas.visible_grid_size())', caption="用法"))

        head = QLabel("命名空间隔离（owner）")
        set_font(head, "font.title.sm", "semibold")
        set_property(head, "role", "primary")
        lay.addWidget(head)

        lay.addWidget(hint_label(
            '两个插件可能注册同名节点类型（如 "load_image"）但引脚定义不同。'
            "各自带上 owner 注册即可共存；画布 / 创建菜单 / 节点体在指定 "
            "owner 时按「该 owner + 全局」范围解析，互不干扰；不传 owner "
            "的旧调用行为完全不变。"))
        lay.addWidget(CodeBlock(
            'register_node_type("load_image", ..., owner="uikit-demo")'
            "    # 输出 img(image)\n"
            'register_node_type("load_image", ..., owner="other-plugin")'
            "    # 输出 mat(tensor)，同名不冲突"))

        reg = NodeRegistry.instance()
        row = QHBoxLayout()
        row.setSpacing(T("layout.gutter"))
        info = QVBoxLayout()
        info.setSpacing(T("layout.field.gap"))
        for owner, label in ((DEMO_OWNER, "本页画布"),
                             (OTHER_OWNER, "右侧小画布")):
            spec = reg.spec("load_image", owner=owner)
            outs = "、".join(f"{p['id']}({p.get('data_type', 'any')})"
                             for p in spec.outputs)
            info.addWidget(hint_label(
                f'{label} spec("load_image", owner="{owner}")：'
                f"标题「{spec.title}」/ 分类「{spec.category}」/ 输出 {outs}",
                role="tertiary"))
        info.addStretch(1)
        row.addLayout(info, 1)

        # 第二画布：other-plugin 视角（全局内置 start 仍可用）
        other_graph = BlueprintGraph()
        other_canvas = BlueprintCanvas(other_graph, parent=frame, owner=OTHER_OWNER)
        self.owner_canvas = other_canvas
        n_start = other_canvas.add_node_at("start", QPointF(16, 68))
        n_load = other_canvas.add_node_at("load_image", QPointF(220, 104))
        other_graph.add_edge(n_start.id, "out", n_load.id, "in")
        row.addWidget(other_canvas, 1)
        lay.addLayout(row)
        lay.addStretch(1)
        return frame

    def _show_properties(self, node_id: str) -> bool:
        if self.graph.node(node_id) is None:
            return False
        if self.canvas.selected_nodes() != [node_id] or self.canvas.selected_edges():
            self.canvas.select_nodes([node_id])
        if self.panel.isHidden():
            self._toggle_panel()
        elif self._panel_node is not self.graph.node(node_id):
            self._on_selection([node_id])
        self._property_scroll.verticalScrollBar().setValue(0)
        return True

    def _request_rename(self, node_id: str) -> None:
        if self._show_properties(node_id) and self.title_edit is not None:
            # 布局稍后才会显示新建控件，立即输入的首个按键可能仍交给画布。
            self.title_edit.show()
            self.title_edit.setFocus(Qt.OtherFocusReason)
            self.title_edit.selectAll()

    def _clear_panel(self) -> None:
        lay = self._panel_host.layout()
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                # 保持原有父子关系直到 Qt 销毁，避免属性控件短暂变为顶层窗口。
                w.hide()
                if w is not self._panel_hint:
                    w.deleteLater()
        self._panel_node = None
        self.panel_form = None
        self.title_edit = None
        self._panel_status = None

    def _on_selection(self, node_ids, *, opening=False) -> None:
        """切换单选属性，空选和多选共用提示，边变化保留当前编辑进度。"""
        lay = self._panel_host.layout()
        node = self.graph.node(node_ids[0]) if len(node_ids) == 1 else None
        if self.panel.isHidden() and not opening:
            # 窄窗口默认收起编辑工具，不能继续为每次拖动构建不可见表单。
            if self._panel_node is not None and self._panel_node is not node:
                self._clear_panel()
            return
        if node is None:
            text = (f"已选中 {len(node_ids)} 个节点，可以分组或对齐。"
                    if node_ids else "单击节点查看属性。按住 Ctrl 单击或拖动空白区域可多选。")
            self._panel_hint.setText(text)
            if lay.indexOf(self._panel_hint) < 0:
                self._clear_panel()
                lay.addWidget(self._panel_hint)
                lay.addStretch(1)
                self._panel_hint.show()
            return
        if self._panel_node is node:
            return
        self._clear_panel()
        self._panel_node = node
        apply_defaults(node)

        def info(text, role="secondary"):
            lab = QLabel(text, self._panel_host)
            lab.setTextFormat(Qt.PlainText)
            lab.setWordWrap(True)
            set_property(lab, "role", role)
            lay.addWidget(lab)
            return lab

        info("标题")
        self.title_edit = _NodeTitleEdit(self.graph, node, self.canvas, self._panel_host)
        lay.addWidget(self.title_edit)
        info(f"类型：{node.type_name}    ID：{node.id}", role="tertiary")
        self._panel_status = info("", role="tertiary")
        self._refresh_panel_status()

        schema = PROPERTY_SCHEMAS.get(node.type_name)
        if not schema:
            info("该节点无可编辑属性。", role="tertiary")
            lay.addStretch(1)
            return
        form = ParamForm(self._panel_host)
        for spec in schema:
            kind, key, label, default = spec[:4]
            value = node.properties.get(key, default)
            # 延迟销毁的表单不能通过输入回调持有整页。只绑定目标节点与字段。
            cb = partial(self._set_prop, node, key)
            if kind == "int":
                form.add_int(label, int(value), spec[4], spec[5], cb, key=key)
            elif kind == "float":
                form.add_float(label, float(value), spec[4], spec[5], cb, key=key)
            elif kind == "choice":
                form.add_choice(label, list(spec[4]), value, cb, key=key)
            elif kind == "bool":
                form.add_bool(label, bool(value), cb, key=key)
            elif kind == "text":
                form.add_text(label, str(value), cb, key=key)
        lay.addWidget(form)
        lay.addStretch(1)
        self.panel_form = form

    def _refresh_panel_status(self) -> None:
        node = self._panel_node
        if node is None or self._panel_status is None:
            return
        states = {"idle": "就绪", "running": "运行中", "done": "已完成", "error": "出错"}
        text = states.get(node.status, node.status)
        if node.elapsed_ms is not None:
            text += f"    耗时 {node.elapsed_ms:.0f} ms"
        self._panel_status.setText(text)

    @staticmethod
    def _set_prop(node, key, value) -> None:
        """属性面板写回 ``node.properties`` 并刷新节点外观。"""
        node.properties[key] = value
        node.changed.emit()

    # ------------------------------------------------------------------ 预置图
    def _build_preset(self) -> None:
        """开始→加载图像→预处理(归一化)→模型推理(CNN)→后处理(边缘检测)→保存。"""
        g = self.graph
        n_start = self.canvas.add_node_at("start", QPointF(40, 60))
        n_load = self.canvas.add_node_at("load_image", QPointF(292, 60))
        n_pre = self.canvas.add_node_at("normalize", QPointF(544, 60))
        n_pre.set_title("预处理（归一化）")
        n_cnn = self.canvas.add_node_at("cnn", QPointF(40, 308))
        n_cnn.set_title("模型推理（CNN）")
        n_post = self.canvas.add_node_at("edge_detect", QPointF(292, 308))
        n_post.set_title("后处理（边缘检测）")
        n_save = self.canvas.add_node_at("save_result", QPointF(544, 308))
        # exec 链
        g.add_edge(n_start.id, "out", n_load.id, "in")
        g.add_edge(n_load.id, "out", n_pre.id, "in")
        g.add_edge(n_pre.id, "out", n_cnn.id, "in")
        g.add_edge(n_cnn.id, "out", n_post.id, "in")
        g.add_edge(n_post.id, "out", n_save.id, "in")
        # 数据引脚（image / tensor 混排）
        g.add_edge(n_load.id, "img", n_pre.id, "img")
        g.add_edge(n_pre.id, "tensor", n_cnn.id, "tensor")
        g.add_edge(n_cnn.id, "tensor", n_post.id, "tensor")
        g.add_edge(n_post.id, "img", n_save.id, "img")
        self.preset_ids = [n_start.id, n_load.id, n_pre.id,
                           n_cnn.id, n_post.id, n_save.id]
        g.clear_history()

    def _request_large_graph(self) -> None:
        self._start_graph_change(large=True)

    def _request_preset(self) -> None:
        if (self._graph_steps is None and len(self.graph.nodes()) <= 64
                and len(self.graph.edges()) <= 256):
            self.restore_preset()
            return
        self._start_graph_change(large=False)

    def _start_graph_change(self, *, large: bool) -> None:
        """仅按钮操作分批执行。用恢复示例图中断正在生成的大图。"""
        self._graph_timer.stop()
        if self._graph_steps is not None:
            self._graph_steps.close()
        self.reset_run()
        self.canvas.clear_selection()
        self._graph_steps = self._change_graph(large)
        self._progress_due = 0.0
        self.undo_button.setEnabled(False)
        self.redo_button.setEnabled(False)
        self.restore_preset_button.setEnabled(large)
        self.status_label.setText("生成中，点击“恢复示例图”可取消" if large else "正在恢复示例图")
        self._graph_progress.setText(self.status_label.text())
        self.canvas.hide()
        self._graph_progress.show()
        self._enable_graph_tools(False)
        if self._can_run():
            self._graph_timer.start(1)

    def _enable_graph_tools(self, enabled: bool) -> None:
        for control in (self.run_button, self.step_button, self.reset_button,
                        self.fit_button, self.save_button, self.load_button,
                        self.large_graph_button, self.panel, self.panel_button):
            control.setEnabled(enabled)

    def _advance_graph_change(self) -> None:
        """每批在主线程中限制生成时间，不递归处理事件或跨线程访问控件。"""
        steps = self._graph_steps
        if steps is None or not self._can_run():
            return
        deadline = time.perf_counter() + 0.006
        try:
            while True:
                stage, done, total = next(steps)
                if time.perf_counter() >= deadline:
                    break
        except StopIteration:
            self._end_graph_change()
            return
        except Exception:
            self.restore_preset()
            self.status_label.setText("建图失败，已恢复示例图")
            raise
        self.graph.clear_history()
        # 大窗口每次更新文字也需要合成，进度显示不必追随每个小批次。
        now = time.perf_counter()
        if now >= self._progress_due:
            self._graph_progress.setText(f"{stage}  {done} / {total}")
            self._progress_due = now + 0.04
        if self._can_run():
            self._graph_timer.start(1)

    def _end_graph_change(self) -> None:
        self._graph_timer.stop()
        self._graph_steps.close()
        self._graph_steps = None
        self.graph.clear_history()
        # 显示时 QRhiWidget 可立即绘制，随后父布局还会再次合成。
        # 只在同一次布局交接内合并请求，避免首个提交前重画整张大图。
        enabled = self.canvas.updatesEnabled()
        if enabled:
            self.canvas.setUpdatesEnabled(False)
        try:
            self._graph_progress.hide()
            self.canvas.show()
        finally:
            if enabled:
                self.canvas.setUpdatesEnabled(True)
        self.restore_preset_button.setEnabled(True)
        self._enable_graph_tools(True)

    def _change_graph(self, large: bool):
        # 先移除边再移除节点，避免单个高连接度节点一次清理全部连线。
        for items, batch, key, stage in (
            (self.graph.edges(), 192, "edge_ids", "正在清理连线"),
            (self.graph.nodes(), 32, "node_ids", "正在清理节点"),
        ):
            for start in range(0, len(items), batch):
                part = items[start:start + batch]
                self.graph.remove_items(**{key: [item.id for item in part]})
                yield stage, start + len(part), len(items)
        self.graph.clear()
        self.graph.clear_history()
        if large:
            yield from self._large_graph_steps()
            # 生成期间窗口可以调整大小。按占位区域适应视图，提前准备
            # 即将显示的节点和连线，避免集中到画布重新显示的同一帧。
            while True:
                size = self._graph_progress.size()
                self.canvas.resize(size)
                self.canvas.fit_view()
                for stage, done, total in self.canvas.iter_prepare_view(batch_size=12):
                    label = "正在准备节点交互" if stage == "nodes" else "正在准备连线"
                    yield label, done, total
                if size == self._graph_progress.size():
                    break
            self._finish_large_graph()
        else:
            self.canvas.resize(self._graph_progress.size())
            self._finish_preset()

    def _prepare_graph(self) -> None:
        if self._graph_steps is not None:
            # 程序化请求可以取代未完成的批次，在新图完成前不显示半张图。
            self._graph_timer.stop()
            self._graph_steps.close()
            self.canvas.resize(self._graph_progress.size())
        self.reset_run()
        self.graph.clear()
        self.graph.clear_history()

    def restore_preset(self) -> None:
        """同步清空当前 Demo 图并恢复六节点示例图。"""
        self._prepare_graph()
        self._finish_preset()
        if self._graph_steps is not None:
            self._end_graph_change()

    def _finish_preset(self) -> None:
        self._build_preset()
        self.canvas.clear_selection()
        self._frame_preset()
        self.status_label.setText("已恢复示例图（6 节点 / 9 边）")

    def build_large_graph(self) -> None:
        """同步构建相同规模的基准图，供调用方直接使用已就绪的图。"""
        self._prepare_graph()
        for _ in self._large_graph_steps():
            pass
        self.canvas.fit_view()
        self._finish_large_graph()
        if self._graph_steps is not None:
            self._end_graph_change()

    def _large_graph_steps(self):
        nodes = []
        input_count = LARGE_GRAPH_EDGE_COUNT // LARGE_GRAPH_NODE_COUNT
        # 画布收到节点后会按字体、引脚和宿主属性计算真实尺寸。
        # 逐行累计，避免上一行的末尾引脚被下一行标题覆盖。
        x = y = row_height = 0.0
        gap = float(T("layout.gutter"))
        for index in range(LARGE_GRAPH_NODE_COUNT):
            if index and index % 20 == 0:
                y += row_height + 2 * gap
                x = row_height = 0.0
            node = BlueprintNode(
                "perf_probe",
                f"基准节点 {index}",
                node_id=f"demo-large-node-{index}",
            )
            node.accent = "primary"
            node.pos = QPointF(x, y)
            node.add_output("out", "输出", "any")
            for slot in range(input_count):
                node.add_input(f"in-{slot}", f"输入 {slot}", "any")
            nodes.append(node)
            self.graph.add_node(node)
            x += node.size.width() + 80.0
            row_height = max(row_height, node.size.height())
            yield "正在创建节点", index + 1, LARGE_GRAPH_NODE_COUNT

        for edge_index in range(LARGE_GRAPH_EDGE_COUNT):
            target = edge_index % LARGE_GRAPH_NODE_COUNT
            slot = edge_index // LARGE_GRAPH_NODE_COUNT
            source = (target + slot + 1) % LARGE_GRAPH_NODE_COUNT
            self.graph.add_edge(
                nodes[source].id,
                "out",
                nodes[target].id,
                f"in-{slot}",
            )
            yield "正在连接引脚", edge_index + 1, LARGE_GRAPH_EDGE_COUNT

    def _finish_large_graph(self) -> None:
        # 基准图是 Demo 数据快照，构建完成后不让生成过程污染用户撤销历史。
        self.graph.clear_history()
        self.canvas.clear_selection()
        self.status_label.setText(
            f"已构建大图基准（{LARGE_GRAPH_NODE_COUNT} 节点 / "
            f"{LARGE_GRAPH_EDGE_COUNT} 边）")

    # ------------------------------------------------------------------ 运行模拟
    def run_all(self) -> None:
        """「运行」：按 exec 链拓扑序，QTimer 逐节点模拟 200–800ms 随机耗时。"""
        self._mode = "run"
        self._prepare_run()
        self._begin_node()

    def step_once(self) -> None:
        """「单步」：每次点击推进一个节点（立即完成，耗时取随机模拟值）。"""
        if not self._order or self._idx >= len(self._order):
            self._mode = "step"
            self._prepare_run()
        elif self._mode == "run":
            # 用户中途切换到单步时接管当前节点，旧超时不能再推进下一个节点。
            self._stop_timer()
            self._mode = "step"
            self._step_total = sum(self.graph.node(nid).elapsed_ms or 0.0
                                   for nid in self._order[:self._idx])
        if not self._order:
            return
        ex = self.canvas.execution()
        nid = self._order[self._idx]
        ms = float(random.randint(*self.delay_range))
        ex.start(nid)
        ex.finish(nid, ms)
        self._step_total += ms
        self._idx += 1
        self._after_node(ms)

    def _stop_timer(self) -> None:
        self._gen += 1
        self._timer.stop()
        self._paused_at = self._remaining_ms = None

    def reset_run(self) -> None:
        """「重置」：中断进行中的模拟，全部节点回 idle。"""
        self._stop_timer()
        self._order = []
        self._idx = 0
        self.canvas.execution().reset()
        self._refresh_panel_status()
        self.status_label.setText("就绪")

    def _prepare_run(self) -> None:
        self._stop_timer()
        self.canvas.execution().reset()
        self._order = exec_order(self.graph)
        self._idx = 0
        self._step_total = 0.0
        if not self._order:
            self.status_label.setText("请先添加节点")
            return
        self._t0 = time.perf_counter()
        self.canvas.execution().set_path(self._order)

    def _begin_node(self) -> None:
        if self._idx >= len(self._order):
            return
        nid = self._order[self._idx]
        self.canvas.execution().start(nid)
        self._node_started_at = time.perf_counter()
        self._refresh_panel_status()
        gen = self._gen
        delay = random.randint(*self.delay_range)
        self.status_label.setText(
            f"运行中 {self._idx + 1}/{len(self._order)} …")
        self._timer.start(delay)
        self._timer.setProperty("gen", gen)
        if not self._can_run():
            self.on_ui_deactivated()

    def _complete_node(self) -> None:
        if (self._timer.property("gen") != self._gen or self._mode != "run"
                or self._idx >= len(self._order) or self._paused_at is not None):
            return  # 已被重置 / 新一轮取代
        nid = self._order[self._idx]
        elapsed = (time.perf_counter() - self._node_started_at) * 1000.0
        self.canvas.execution().finish(nid, elapsed)
        self._idx += 1
        node = self.graph.node(nid)
        self._after_node(node.elapsed_ms if node is not None else 0.0)
        if self._idx < len(self._order):
            self._begin_node()

    def _after_node(self, _ms: float) -> None:
        if self._idx >= len(self._order) and self._order:
            if self._mode == "step":
                total = self._step_total  # 单步：累计模拟耗时
            else:
                total = (time.perf_counter() - self._t0) * 1000.0
            self.status_label.setText(
                f"模拟完成：{len(self._order)} 个节点 · 总耗时 {total:.0f} ms"
                "（纯模拟，无业务逻辑）")
        elif self._mode == "step":
            self.status_label.setText(f"单步 {self._idx}/{len(self._order)}")
        self._refresh_panel_status()

    # ------------------------------------------------------------------ 序列化
    def _json_path(self, save: bool) -> str:
        """取 JSON 路径：offscreen 降级为 cwd 下固定文件，否则弹文件对话框。"""
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return str(Path.cwd() / FALLBACK_JSON)
        if save:
            path, _ = QFileDialog.getSaveFileName(
                self, "保存蓝图 JSON", FALLBACK_JSON, "JSON 文件 (*.json)")
        else:
            path, _ = QFileDialog.getOpenFileName(
                self, "加载蓝图 JSON", "", "JSON 文件 (*.json)")
        return path

    def save_json(self) -> None:
        """保存整张图（含位置与 zoom/offset）到 JSON。"""
        path = self._json_path(save=True)
        if not path:
            return
        try:
            raw = json.dumps(self.canvas.to_dict(), ensure_ascii=False, indent=2,
                             allow_nan=False).encode("utf-8")
            file = QSaveFile(path)
            if not file.open(QIODevice.WriteOnly):
                raise OSError(file.errorString())
            if file.write(raw) != len(raw):
                file.cancelWriting()
                raise OSError(file.errorString())
            if not file.commit():
                raise OSError(file.errorString())
        except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
            self.status_label.setText(f"保存失败：{exc}")
            return
        self.status_label.setText(f"已保存：{path}")

    def load_json(self) -> None:
        """从 JSON 恢复整张图（节点 / 边 / 视图状态）。"""
        path = self._json_path(save=False)
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                data = json.load(fh)
            _validate_demo_properties(data)
            self.canvas.from_dict(data)
        except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
            self.status_label.setText(f"加载失败：{exc}")
            return
        self.reset_run()
        if not data.get("view"):
            self.canvas.fit_view()
        self.status_label.setText(
            f"已加载：{path}（{len(self.graph.nodes())} 节点 / "
            f"{len(self.graph.edges())} 边）")


def create_page() -> QWidget:
    """页面工厂：返回蓝图演示页（``BlueprintDemoPage``）。"""
    return BlueprintDemoPage()
