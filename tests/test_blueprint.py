# -*- coding: utf-8 -*-
"""B1 蓝图组件库自测（BP_SPEC §8）。

直接运行（无 pytest 依赖）::

    QT_QPA_PLATFORM=offscreen python tests/test_blueprint.py

覆盖：
- 图模型增删改查；
- 边校验矩阵（类型不兼容拒绝 / any 通配 / 方向 / 自连 / 重复 / 单连接替换）；
- 图与画布序列化往返相等；
- 注册表：注册 / 搜索 / 分类 / create / body_builder 注入 / 引脚类型注册；
- 注册表 owner 命名空间隔离：同名类型跨 owner 共存、「owner + 全局」
  解析范围、异定义覆盖 WARNING、注销回退、画布 / 创建菜单 / 节点体
  按 owner 解析；
- 画布：add_node_at 位置、程序建边边部件几何、模拟引脚拖拽建边、
  橡皮筋框选、Delete 删除连带边、fit_view、缩放夹取、center_on；
- execution：start→running、finish→done + 耗时徽标像素断言、fail→error、
  reset 还原、路径高亮 flowing；
- NodeCreationMenu 搜索过滤与分类、兼容过滤；NodeContextMenu 动作信号；
- 亮 / 暗截图 tests/shots/blueprint_*.png（含多节点连线综合图）。
"""

import json
import logging
import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SHOTS = ROOT / "tests" / "shots"

_FAILURES = []


def check(name):
    """装饰器：登记一项检查，异常即记为失败。"""

    def deco(fn):
        try:
            fn()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()

    return deco


def assert_true(cond, msg=""):
    if not cond:
        raise AssertionError(f"断言失败 {msg}")


def assert_eq(actual, expected, msg=""):
    if actual != expected:
        raise AssertionError(f"{msg} 期望 {expected!r}，实际 {actual!r}")


# ---------------------------------------------------------------------------
# 应用与公共装置
# ---------------------------------------------------------------------------

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

app = QApplication.instance() or QApplication([])

from InstructionX_UIKit.theme import ThemeManager, T  # noqa: E402

ThemeManager.instance().apply(app)

from InstructionX_UIKit.blueprint import (  # noqa: E402
    PIN_COLORS,
    BlueprintGroup,
    BlueprintCanvas,
    BlueprintGraph,
    BlueprintNode,
    NodeContextMenu,
    NodeCreationMenu,
    NodeRegistry,
    NodeSpec,
    PinDirection,
    SpatialIndex,
    format_elapsed,
    pin_color,
    register_node_type,
    register_pin_type,
    types_compatible,
)


def _build_resize_body(node, container):
    """测试用自定义节点体：注入一个带 objectName 的 QLabel。"""
    label = QLabel(f"宽度: {node.properties.get('width', 512)}")
    label.setObjectName("resizeBodyLabel")
    container.layout().addWidget(label)


def register_test_types():
    """注册测试节点类型（重复调用安全：同 type_name 覆盖）。"""
    register_node_type(
        "load_image", "加载图像", "输入",
        outputs=[{"id": "img", "name": "图像", "data_type": "image"}],
        accent="primary", description="从磁盘加载图像",
    )
    register_node_type(
        "resize", "Resize", "处理",
        inputs=[{"id": "in", "name": "进入", "data_type": "exec"},
                {"id": "img", "name": "图像", "data_type": "image"}],
        outputs=[{"id": "out", "name": "退出", "data_type": "exec"},
                 {"id": "img", "name": "图像", "data_type": "image"}],
        accent="warning", body_builder=_build_resize_body,
        description="调整图像尺寸",
    )
    register_node_type(
        "infer", "模型推理", "模型",
        inputs=[{"id": "in", "name": "进入", "data_type": "exec"},
                {"id": "img", "name": "图像", "data_type": "image"}],
        outputs=[{"id": "out", "name": "退出", "data_type": "exec"},
                 {"id": "tensor", "name": "张量", "data_type": "tensor"}],
        accent="danger", description="运行模型推理",
    )
    register_node_type(
        "probe", "性能探针", "工具",
        inputs=[{"id": "any_in", "name": "任意", "data_type": "any", "multi": True}],
        outputs=[{"id": "any_out", "name": "任意", "data_type": "any"}],
        description="多连接 any 输入",
    )


def make_canvas(w=960, h=640):
    graph = BlueprintGraph()
    canvas = BlueprintCanvas(graph)
    canvas.resize(w, h)
    canvas.show()
    app.processEvents()
    return graph, canvas


# ---------------------------------------------------------------------------
# owner 命名空间隔离测试辅助
# ---------------------------------------------------------------------------

#: 两个测试用命名空间（不与其他用例的全局注册冲突）
_OWNER_A = "test_plugin_a"
_OWNER_B = "test_plugin_b"


class _ListHandler(logging.Handler):
    """收集日志记录的测试用处理器（用于断言 WARNING 是否触发）。"""

    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


def _build_owner_a_body(node, container):
    """owner A 的节点体构建器：注入带 objectName 的 QLabel。"""
    label = QLabel("A 节点体")
    label.setObjectName("ownerABody")
    container.layout().addWidget(label)


def _build_owner_b_body(node, container):
    """owner B 的节点体构建器：注入带 objectName 的 QLabel。"""
    label = QLabel("B 节点体")
    label.setObjectName("ownerBBody")
    container.layout().addWidget(label)


def register_owner_types():
    """注册 owner 测试类型（重复调用安全：同定义覆盖静默幂等）。

    - ``ns_node``：两个 owner 下同名异定义（A 输出 img/image，B 输出
      mat/tensor）；
    - ``ns_only_a``：仅 owner A 注册的私有类型（菜单范围断言用）；
    - ``ns_widget``：两个 owner 各自带不同 body_builder（节点体解析
      断言用）。
    """
    register_node_type(
        "ns_node", "命名空间节点 A", "输入", owner=_OWNER_A,
        outputs=[{"id": "img", "name": "图像", "data_type": "image"}],
        description="owner A 版本（image 输出）",
    )
    register_node_type(
        "ns_node", "命名空间节点 B", "IO", owner=_OWNER_B,
        outputs=[{"id": "mat", "name": "张量", "data_type": "tensor"}],
        description="owner B 版本（tensor 输出）",
    )
    register_node_type(
        "ns_only_a", "A 私有节点", "私有", owner=_OWNER_A,
        outputs=[{"id": "out", "name": "任意", "data_type": "any"}],
        description="仅 owner A 可见",
    )
    register_node_type(
        "ns_widget", "体节点", "工具", owner=_OWNER_A,
        body_builder=_build_owner_a_body, description="owner A 节点体",
    )
    register_node_type(
        "ns_widget", "体节点", "工具", owner=_OWNER_B,
        body_builder=_build_owner_b_body, description="owner B 节点体",
    )


# ---------------------------------------------------------------------------
# 1. 图模型增删改查
# ---------------------------------------------------------------------------

@check("图模型：节点 / 引脚 / 边增删查")
def _():
    graph = BlueprintGraph()
    a = BlueprintNode("start", "开始")
    a.add_output("out", "开始", "exec")
    b = BlueprintNode("infer", "推理")
    b.add_input("in", "进入", "exec")
    b.add_input("img", "图像", "image")
    b.add_output("tensor", "张量", "tensor")
    graph.add_node(a)
    graph.add_node(b)
    assert_true(graph.node(a.id) is a, "node()")
    assert_true(b.pin("img").data_type == "image", "pin()")
    edge = graph.add_edge(a.id, "out", b.id, "in")
    assert_true(edge is not None, "add_edge 应成功")
    assert_eq(len(graph.edges_of(b.id)), 1, "edges_of")
    seen = {"added": 0, "removed": 0, "enode": None}
    graph.edge_removed.connect(lambda _i: seen.__setitem__("removed", seen["removed"] + 1))
    graph.node_removed.connect(lambda i: seen.__setitem__("enode", i))
    graph.remove_node(b.id)
    assert_eq(seen["removed"], 1, "remove_node 应连带移除边")
    assert_eq(seen["enode"], b.id, "node_removed 信号")
    assert_eq(len(graph.edges()), 0, "边已清空")
    graph.clear()
    assert_eq(len(graph.nodes()), 0, "clear")


# ---------------------------------------------------------------------------
# 2. 图模型撤销 / 重做
# ---------------------------------------------------------------------------

@check("图模型：节点、边、清空与替换的撤销 / 重做")
def _():
    graph = BlueprintGraph()
    a = BlueprintNode("start", "开始", node_id="history-a")
    a.add_output("out", "输出", "exec")
    b = BlueprintNode("end", "结束", node_id="history-b")
    b.add_input("in", "输入", "exec")
    graph.add_node(a)
    graph.add_node(b)
    edge = graph.add_edge(a.id, "out", b.id, "in")
    assert_true(edge is not None, "历史边创建")

    states = []
    graph.history_changed.connect(lambda can_undo, can_redo:
                                  states.append((can_undo, can_redo)))
    assert_true(graph.undo(), "撤销边")
    assert_eq(len(graph.edges()), 0, "撤销边后为空")
    assert_true(graph.can_redo(), "边可重做")
    assert_true(graph.redo(), "重做边")
    assert_eq(graph.edges()[0].id, edge.id, "重做保留边 id")

    assert_true(graph.remove_node(b.id), "删除节点")
    assert_true(graph.undo(), "撤销删除节点")
    assert_true(graph.node(b.id) is b, "撤销保留节点对象")
    assert_eq(graph.edges()[0].id, edge.id, "撤销恢复边对象")
    assert_true(graph.redo(), "重做删除节点")
    assert_true(graph.node(b.id) is None, "重做删除节点")
    assert_eq(len(graph.edges()), 0, "重做删除连带边")

    assert_true(graph.undo(), "再次恢复节点")
    assert_true(graph.clear() is None, "clear 返回 None")
    assert_eq(len(graph.nodes()), 0, "清空图")
    assert_true(graph.undo(), "撤销清空")
    assert_eq(len(graph.nodes()), 2, "恢复清空前节点")
    assert_eq(len(graph.edges()), 1, "恢复清空前边")
    assert_true(graph.redo(), "重做清空")
    assert_eq(len(graph.nodes()), 0, "重做清空")
    assert_true(states, "history_changed 信号")

    loaded = BlueprintGraph.from_dict({"nodes": [], "edges": []})
    assert_true(not loaded.can_undo(), "加载图不应带编辑历史")


# ---------------------------------------------------------------------------
# 3. 节点位置历史
# ---------------------------------------------------------------------------

@check("图模型：批量节点位置可撤销 / 重做")
def _():
    graph = BlueprintGraph()
    node = BlueprintNode("node", "节点", node_id="position-node")
    graph.add_node(node)
    before = {node.id: QPointF(node.pos)}
    node.pos = QPointF(120.0, 80.0)
    after = {node.id: QPointF(node.pos)}
    assert_true(graph.record_node_positions(before, after), "记录位置")
    assert_true(graph.undo(), "撤销位置")
    assert_eq(node.pos, before[node.id], "位置恢复")
    assert_true(graph.redo(), "重做位置")
    assert_eq(node.pos, after[node.id], "位置重做")
    assert_true(not graph.record_node_positions(after, after), "相同位置不入历史")


# ---------------------------------------------------------------------------
# 4. 空间索引
# ---------------------------------------------------------------------------

@check("空间索引在稠密、稀疏和大范围查询中合并暂不可见的运动连线")
def _():
    import random

    rng = random.Random(815)
    index = SpatialIndex(64)
    bounds = {}
    for i in range(1024):
        key = str(i)
        x, y = (i % 32) * 90, (i // 32) * 80
        rect = QRectF(x, y, 83, 28) if i % 100 else QRectF(x, y, 200000, 5200)
        index.insert(key, rect)
        bounds[key] = rect

    dynamic = {"8", "288", "908", "1018", "不存在"}
    for i in range(90):
        key = str(rng.randrange(len(bounds)))
        if i % 3 == 0:
            assert index.remove(key)
            del bounds[key]
        rect = QRectF(rng.randrange(-100, 3100), rng.randrange(-100, 3100),
                      rng.randrange(-150, 140), rng.randrange(-140, 160))
        index.update(key, rect)
        bounds[key] = rect.normalized()
        side = (52, 180, -1540, 1920, 200000)[i % 5]
        area = QRectF(rng.randrange(-60, 1800), rng.randrange(-60, 1800), side, side)
        normalized = area.normalized()
        expected = [item for item, box in bounds.items() if box.intersects(normalized)]
        moving = [item for item, box in bounds.items()
                  if item in dynamic or box.intersects(normalized)]
        assert_eq(index.query(area), expected)
        assert_eq(index._query_including(area, dynamic), moving)
    remote = QRectF(-400, -400, 10, 10)
    assert_eq(index.query(remote), [])
    assert_eq(index._query_including(remote, dynamic), [key for key in bounds if key in dynamic])
    index.clear()
    assert_eq(index._query_including(remote, dynamic), [])


@check("空间索引：矩形查询、更新、删除与插入顺序")
def _():
    index = SpatialIndex(cell_size=100)
    index.insert("first", QRectF(0, 0, 20, 20))
    index.insert("second", QRectF(180, 0, 20, 20))
    index.insert("negative", QRectF(-120, 0, 20, 20))
    assert_eq(index.query(QRectF(-10, -10, 40, 40)), ["first"], "正向查询")
    assert_eq(index.query(QRectF(160, -10, 60, 40)), ["second"], "远端查询")
    index.update("first", QRectF(180, 0, 20, 20))
    assert_eq(index.query(QRectF(160, -10, 60, 40)),
              ["first", "second"], "更新保留插入顺序")
    index.update("first", QRectF(300, 0, 20, 20))
    assert_eq(index.query(QRectF(0, 0, 50, 50)), [], "更新移除旧格")
    assert_eq(index.query(QRectF(290, 0, 40, 40)), ["first"], "更新进入新格")
    assert_true(index.remove("second"), "删除已存在 ID")
    assert_true(not index.remove("second"), "重复删除返回 False")
    assert_eq(len(index), 2, "索引数量")


# ---------------------------------------------------------------------------
# 5. 图节点搜索
# ---------------------------------------------------------------------------

@check("空间索引：超长连线和大范围框选的内存上限与回退顺序")
def _():
    index = SpatialIndex()
    small = QRectF(-20, -10, 50, 40)
    large = QRectF(-10000000, -20000000, 30000000, 40000000)
    index.insert("a", small)
    index.insert("b", large)
    index.insert("c", small)
    assert_eq(index.query(small), ["a", "b", "c"])
    assert_eq(index.query(large), ["a", "b", "c"])
    assert_true(len(index._cells) <= 4 and index._large == {"b"})
    index.update("b", QRectF(70, 80, 10, 10))
    index.update("c", large)
    assert_eq(index.query(small), ["a", "c"])
    assert_eq(index.query(large), ["a", "b", "c"])
    assert_true(index._large == {"c"} and index.remove("c"))
    assert_true(not index._large)
    for bad in (float("nan"), float("inf"), -float("inf")):
        try:
            index.insert("坏数据", QRectF(0, bad, 10, 20))
        except ValueError:
            pass
        else:
            raise AssertionError("非有限矩形不应进入索引")
        assert_eq(len(index), 2)
    index.update("a", large)
    index.clear()
    assert_true(not index._large and not index._cells)


@check("画布活动边与全量顺序、流动绘制和同 ID 撤销重建一致")
def _():
    import random
    from InstructionX_UIKit.blueprint.canvas_scene import (
        _edge_paths, blueprint_flow_key, blueprint_scene_key, build_blueprint_flow,
    )

    graph = BlueprintGraph()
    for i in range(70):
        node = BlueprintNode("sample", str(i), node_id=str(i))
        node.add_input("in")
        node.add_output("out")
        node.pos = QPointF(i * 160, 40)
        graph.add_node(node)
        if i:
            graph.add_edge(str(i - 1), "out", str(i), "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(900, 555)

    def verify():
        expected = tuple((k, e.hovered, e.selected, e.flowing)
                         for k, e in canvas._edge_widgets.items()
                         if e.hovered or e.selected or e.flowing)
        key = blueprint_scene_key(canvas)
        assert key.active_edges == expected
        assert key.active_edges is canvas._active_edge_states()
        assert blueprint_flow_key(canvas) == blueprint_flow_key(canvas, key)
        reference = []
        _edge_paths(reference, canvas, canvas._edge_spatial_index.query(canvas._visible_scene_rect()), True)
        layer = build_blueprint_flow(canvas)
        if layer is not None:
            assert layer.commands[3:-1] == tuple(reference)
        else:
            assert not reference
        return key

    try:
        rng = random.Random(44)
        edges = list(canvas._edge_widgets.values())
        for _ in range(100):
            edge = rng.choice(edges)
            field = rng.choice(["hovered", "selected", "flowing"])
            snapshot = verify()
            setattr(edge, field, not getattr(edge, field))
            assert snapshot != verify()
        canvas._update_edge_hover(QPointF(-360, -320))
        assert not any(e.hovered for e in edges)
        canvas._tick_flow()
        verify()
        key = edges[0].edge.id
        edges[0].set_flowing(True)
        graph.remove_edge(key)
        verify()
        assert graph.undo()
        new = canvas.edge_widget(key)
        assert new is not edges[0] and not new.flowing
        edges[0].hovered = True
        verify()
        new.flowing = True
        verify()
        graph.clear()
        verify()
        assert not canvas._active_edge_ids
        canvas._tick_flow()
        assert not canvas._flow_timer.isActive()
    finally:
        canvas.close()
        canvas.deleteLater()


@check("图模型：节点元数据搜索")
def _():
    graph = BlueprintGraph()
    graph.add_node(BlueprintNode("load_image", "加载图像", node_id="search-a"))
    graph.add_node(BlueprintNode("infer", "模型推理", node_id="search-b"))
    assert_eq([node.id for node in graph.search_nodes("图像")],
              ["search-a"], "标题搜索")
    assert_eq([node.id for node in graph.search_nodes("INFER")],
              ["search-b"], "类型名大小写")
    assert_eq([node.id for node in graph.search_nodes("search")],
              ["search-a", "search-b"], "ID 搜索")
    assert_eq(len(graph.search_nodes()), 2, "空查询返回全部")


# ---------------------------------------------------------------------------
# 6. 节点几何对齐
# ---------------------------------------------------------------------------

@check("画布：节点六向对齐、历史与空间索引")
def _():
    def create_graph():
        graph = BlueprintGraph()
        first = BlueprintNode("start", "开始", node_id="align-a")
        first.add_output("out", "输出", "exec")
        first.pos = QPointF(40, 80)
        first.properties["owner_data"] = "keep-a"
        second = BlueprintNode("middle", "中间处理节点很长", node_id="align-b")
        second.add_input("in", "输入", "exec")
        second.pos = QPointF(280, 180)
        second.properties["owner_data"] = "keep-b"
        third = BlueprintNode("end", "结束", node_id="align-c")
        third.add_input("in", "输入", "exec")
        third.pos = QPointF(150, 340)
        third.properties["owner_data"] = "keep-c"
        for node in (first, second, third):
            graph.add_node(node)
        edge = graph.add_edge(first.id, "out", second.id, "in")
        assert_true(edge is not None, "对齐前建边")
        graph.clear_history()
        canvas = BlueprintCanvas(graph)
        canvas.resize(900, 600)
        canvas.show()
        app.processEvents()
        return graph, canvas, (first, second, third), edge

    for mode in ("left", "right", "top", "bottom", "hcenter", "vcenter"):
        graph, canvas, nodes, edge = create_graph()
        try:
            canvas.select_nodes([node.id for node in nodes])
            edge_before = edge.to_dict()
            original = {node.id: QPointF(node.pos) for node in nodes}
            left = min(node.pos.x() for node in nodes)
            top = min(node.pos.y() for node in nodes)
            right = max(node.pos.x() + node.size.width() for node in nodes)
            bottom = max(node.pos.y() + node.size.height() for node in nodes)
            hcenter = (left + right) / 2.0
            vcenter = (top + bottom) / 2.0
            expected = {}
            for node in nodes:
                x, y = node.pos.x(), node.pos.y()
                if mode == "left":
                    x = left
                elif mode == "right":
                    x = right - node.size.width()
                elif mode == "top":
                    y = top
                elif mode == "bottom":
                    y = bottom - node.size.height()
                elif mode == "hcenter":
                    x = hcenter - node.size.width() / 2.0
                else:
                    y = vcenter - node.size.height() / 2.0
                expected[node.id] = (x, y)
            properties_before = {
                node.id: dict(node.properties) for node in nodes}
            assert_true(canvas.align_nodes(mode), f"{mode} 应改变位置")
            assert_eq(canvas.selected_nodes(), [node.id for node in nodes],
                      f"{mode} 保持选中顺序")
            for node in nodes:
                x, y = expected[node.id]
                assert_true(abs(node.pos.x() - x) < 1e-6 and
                            abs(node.pos.y() - y) < 1e-6,
                            f"{mode} 几何位置")
                indexed = canvas._spatial_index.rect(node.id)
                assert_true(indexed == QRectF(node.pos, node.size),
                            f"{mode} 更新空间索引")
                assert_eq(node.properties, properties_before[node.id],
                          f"{mode} 不修改业务属性")
            assert_eq(edge.to_dict(), edge_before, f"{mode} 保持边结构")
            assert_true(graph.undo(), f"{mode} 可撤销")
            for node in nodes:
                assert_eq(node.pos, original[node.id], f"{mode} 撤销位置")
            assert_true(graph.redo(), f"{mode} 可重做")
            for node in nodes:
                x, y = expected[node.id]
                assert_true(abs(node.pos.x() - x) < 1e-6 and
                            abs(node.pos.y() - y) < 1e-6,
                            f"{mode} 重做位置")
        finally:
            canvas.close()

    graph, canvas, nodes, _edge = create_graph()
    try:
        canvas.clear_selection()
        assert_true(not canvas.align_nodes("left"), "空选择不对齐")
        canvas.select_nodes([nodes[0].id])
        assert_true(not canvas.align_nodes("left"), "单节点不对齐")
        canvas.clear_selection()
        assert_true(canvas.align_nodes("right", [nodes[2].id, nodes[0].id]),
                    "显式节点列表对齐")
        assert_true(not canvas.align_nodes("right", [nodes[2].id,
                                                       nodes[0].id]),
                    "重复对齐为空操作")
        try:
            canvas.align_nodes("diagonal", [nodes[0].id, nodes[1].id])
        except ValueError:
            pass
        else:
            raise AssertionError("未知对齐模式应拒绝")
    finally:
        canvas.close()


# ---------------------------------------------------------------------------
# 7. 节点网格吸附
# ---------------------------------------------------------------------------

@check("画布：节点网格吸附、原点、历史与索引")
def _():
    graph = BlueprintGraph()
    first = BlueprintNode("start", "开始", node_id="snap-a")
    first.add_output("out", "输出", "exec")
    first.pos = QPointF(-31, -11)
    first.properties["owner_data"] = "keep-a"
    second = BlueprintNode("end", "结束", node_id="snap-b")
    second.add_input("in", "输入", "exec")
    second.pos = QPointF(31, 49)
    second.properties["owner_data"] = "keep-b"
    graph.add_node(first)
    graph.add_node(second)
    edge = graph.add_edge(first.id, "out", second.id, "in")
    assert_true(edge is not None, "吸附前建边")
    graph.clear_history()
    canvas = BlueprintCanvas(graph)
    canvas.resize(900, 600)
    canvas.show()
    app.processEvents()
    try:
        canvas.select_nodes([second.id, first.id])
        edge_before = edge.to_dict()
        properties_before = {
            first.id: dict(first.properties),
            second.id: dict(second.properties),
        }
        assert_true(canvas.snap_nodes(20), "默认原点网格吸附")
        assert_eq(first.pos, QPointF(-40, -20), "负坐标吸附")
        assert_eq(second.pos, QPointF(40, 40), "正坐标吸附")
        assert_eq(canvas.selected_nodes(), [second.id, first.id],
                  "吸附保持选中顺序")
        assert_eq(edge.to_dict(), edge_before, "吸附保持边结构")
        assert_eq(first.properties, properties_before[first.id],
                  "吸附不修改第一节点业务属性")
        assert_eq(second.properties, properties_before[second.id],
                  "吸附不修改第二节点业务属性")
        for node in (first, second):
            assert_eq(canvas._spatial_index.rect(node.id),
                      QRectF(node.pos, node.size), "吸附更新空间索引")
        assert_true(graph.undo(), "吸附可撤销")
        assert_eq(first.pos, QPointF(-31, -11), "撤销第一节点位置")
        assert_eq(second.pos, QPointF(31, 49), "撤销第二节点位置")
        assert_true(graph.redo(), "吸附可重做")
        assert_eq(first.pos, QPointF(-40, -20), "重做第一节点位置")
        assert_eq(second.pos, QPointF(40, 40), "重做第二节点位置")
        assert_true(not canvas.snap_nodes(20), "重复吸附不产生历史")

        canvas.clear_selection()
        assert_true(not canvas.snap_nodes(20), "空选择不吸附")
        first.pos = QPointF(13, 26)
        second.pos = QPointF(46, 71)
        canvas._update_view()
        graph.clear_history()
        assert_true(canvas.snap_nodes(20, [second.id, first.id],
                                       origin=QPointF(5, 7)),
                    "显式原点吸附")
        assert_eq(first.pos, QPointF(5, 27), "原点吸附第一节点")
        assert_eq(second.pos, QPointF(45, 67), "原点吸附第二节点")
        assert_eq(canvas.selected_nodes(), [], "显式吸附不改变选择")
        try:
            canvas.snap_nodes(0)
        except ValueError:
            pass
        else:
            raise AssertionError("零网格尺寸应拒绝")
    finally:
        canvas.close()


# ---------------------------------------------------------------------------
# 8. 图模型分组
# ---------------------------------------------------------------------------

@check("图模型：分组成员、历史、解组与节点恢复")
def _():
    graph = BlueprintGraph()
    first = BlueprintNode("start", "开始", node_id="group-a")
    first.add_output("out", "输出", "exec")
    second = BlueprintNode("end", "结束", node_id="group-b")
    second.add_input("in", "输入", "exec")
    third = BlueprintNode("other", "其他", node_id="group-c")
    for node in (first, second, third):
        graph.add_node(node)
    edge = graph.add_edge(first.id, "out", second.id, "in")
    assert_true(edge is not None, "分组测试建边")
    graph.clear_history()
    group = graph.create_group([second.id, first.id], "主流程", "group-main")
    assert_true(isinstance(group, BlueprintGroup), "创建分组类型")
    assert_eq(group.node_ids, [second.id, first.id], "成员顺序")
    assert_true(graph.group(group.id) is group, "分组对象身份")
    assert_true(graph.group_for_node(first.id) is group, "按节点查询分组")
    assert_eq(graph.group_for_node(third.id), None, "未分组节点")
    assert_true(graph.can_undo(), "创建分组写入历史")
    try:
        graph.create_group([], "空组")
    except ValueError:
        pass
    else:
        raise AssertionError("空分组应拒绝")
    for bad_ids, message in ((["missing"], "未知节点"),
                             ([first.id, first.id], "重复节点"),
                             ([first.id, third.id], "跨组节点")):
        try:
            graph.create_group(bad_ids, message)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{message}应拒绝")

    assert_true(graph.undo(), "撤销创建分组")
    assert_eq(graph.group(group.id), None, "撤销后无分组")
    assert_true(graph.redo(), "重做创建分组")
    assert_true(graph.group(group.id) is group, "重做保留分组对象")
    assert_true(graph.remove_group(group.id), "解组")
    assert_eq(graph.group_for_node(first.id), None, "解组后节点独立")
    assert_true(graph.undo(), "撤销解组")
    assert_true(graph.group(group.id) is group, "撤销解组保留对象")
    assert_true(graph.redo(), "重做解组")
    assert_true(not graph.remove_group(group.id), "重复解组返回 False")

    graph.undo()
    graph.clear_history()
    group = graph.group(group.id)
    assert_true(group is not None, "恢复分组")
    assert_true(graph.remove_node(first.id), "删除分组节点")
    assert_eq(group.node_ids, [second.id], "删除节点同步成员")
    assert_true(graph.undo(), "撤销删除分组节点")
    assert_true(graph.group(group.id) is group, "恢复节点保留分组对象")
    assert_eq(group.node_ids, [second.id, first.id], "恢复成员顺序")
    assert_eq(graph.edges()[0].id, edge.id, "恢复节点保留边")

    graph.clear_history()
    graph.clear()
    assert_eq(graph.groups(), [], "清空图同步清空分组")
    assert_true(graph.undo(), "撤销清空恢复分组")
    assert_true(graph.group(group.id) is group, "清空撤销保留分组对象")
    assert_eq(group.node_ids, [second.id, first.id], "清空撤销恢复成员")


# ---------------------------------------------------------------------------
# 9. 画布分组代理
# ---------------------------------------------------------------------------

@check("画布：分组代理、选择与外接矩形")
def _():
    graph = BlueprintGraph()
    first = BlueprintNode("start", "开始", node_id="canvas-group-a")
    first.pos = QPointF(80, 120)
    second = BlueprintNode("end", "结束", node_id="canvas-group-b")
    second.pos = QPointF(360, 260)
    graph.add_node(first)
    graph.add_node(second)
    graph.clear_history()
    canvas = BlueprintCanvas(graph)
    canvas.resize(900, 600)
    canvas.show()
    app.processEvents()
    try:
        canvas.select_nodes([second.id, first.id])
        group = canvas.group_nodes(title="流程", group_id="canvas-group")
        assert_true(group is not None, "当前选择创建分组")
        assert_eq(group.node_ids, [second.id, first.id], "代理保留选择顺序")
        bounds = canvas.group_bounds(group.id)
        expected = QRectF(first.pos, first.size).united(
            QRectF(second.pos, second.size)).adjusted(-20, -42, 20, 20)
        assert_eq(bounds, expected, "代理返回分组外接矩形")
        before_positions = {
            first.id: QPointF(first.pos),
            second.id: QPointF(second.pos),
        }
        assert_true(canvas.move_group(group.id, QPointF(25, -10)),
                    "显式平移分组")
        assert_eq(first.pos, before_positions[first.id] + QPointF(25, -10),
                  "平移第一节点")
        assert_eq(second.pos, before_positions[second.id] + QPointF(25, -10),
                  "平移第二节点")
        for node in (first, second):
            assert_eq(canvas._spatial_index.rect(node.id),
                      QRectF(node.pos, node.size), "平移更新空间索引")
        assert_true(graph.undo(), "分组平移可撤销")
        assert_eq(first.pos, before_positions[first.id], "撤销第一节点平移")
        assert_eq(second.pos, before_positions[second.id], "撤销第二节点平移")
        assert_true(graph.redo(), "分组平移可重做")
        assert_true(not canvas.move_group(group.id, QPointF()),
                    "零位移不产生历史")
        assert_true(not canvas.move_group("missing", QPointF(1, 1)),
                    "未知分组不平移")
        assert_true(canvas.ungroup_nodes(), "同组选择默认解组")
        assert_eq(graph.groups(), [], "默认解组结果")

        canvas.clear_selection()
        group = canvas.group_nodes([first.id, second.id], "显式流程",
                                   "explicit-group")
        assert_true(group is not None, "显式节点创建分组")
        assert_eq(canvas.selected_nodes(), [], "显式分组不改变选择")
        assert_true(not canvas.ungroup_nodes(), "无统一选择时不默认解组")
        assert_true(canvas.ungroup_nodes(group.id), "显式 ID 解组")

        first_group = canvas.group_nodes([first.id], "第一组", "group-a")
        second_group = canvas.group_nodes([second.id], "第二组", "group-b")
        assert_true(first_group is not None and second_group is not None,
                    "单节点分组")
        canvas.select_nodes([first.id, second.id])
        assert_true(not canvas.ungroup_nodes(), "跨组选择不默认解组")
        canvas.clear_selection()
        assert_true(canvas.group_nodes([]) is None, "空选择不创建分组")
    finally:
        canvas.close()


# ---------------------------------------------------------------------------
# 10. 边校验矩阵
# ---------------------------------------------------------------------------

@check("关联边索引：替换、移除、历史回放与画布加载和整图遍历结果一致")
def _():
    graph = BlueprintGraph()
    for name in "abcd":
        node = BlueprintNode("test", name, node_id=name)
        node.add_input("i")
        node.add_input("multi", multi=True)
        node.add_output("o")
        graph.add_node(node)

    def verify(g):
        for nid in "abcd":
            edges = [e for e in g.edges() if nid in (e.from_node, e.to_node)]
            assert_eq(g.edges_of(nid), edges, nid)
            assert_true(all(g.edge(e.id) is e for e in g.edges_of(nid)))
        assert_eq(len(g._incident_edges), sum(bool(g.edges_of(n)) for n in "abcd"))

    for src, dest, pin in [("a", "b", "i"), ("a", "c", "multi"),
                           ("b", "c", "multi"), ("d", "b", "i")]:
        assert_true(graph.add_edge(src, "o", dest, pin))
        verify(graph)
    for step in (graph.undo, graph.redo, lambda: graph.remove_node("b"),
                 graph.undo, graph.redo, graph.undo):
        assert_true(step())
        verify(graph)
    data = graph.to_dict()
    canvas = BlueprintCanvas(BlueprintGraph())
    canvas.from_dict({"graph": data})
    verify(canvas.graph)
    canvas.graph.clear()
    verify(canvas.graph)
    assert_true(canvas.graph.undo())
    verify(canvas.graph)
    canvas.close()
    data["edges"].append(dict(data["edges"][0]))
    try:
        BlueprintGraph.from_dict(data)
    except ValueError:
        pass
    else:
        raise AssertionError("应拒绝重复的连线 ID")


@check("原位改接：同位置改引脚、端点校验、冲突替换、往返顺序与路径高亮")
def _():
    graph = BlueprintGraph()
    for i, nid in enumerate("abcd"):
        node = BlueprintNode("test", nid, node_id=nid)
        node.pos = QPointF(40 + 240 * (i % 2), 20 + 210 * (i // 2))
        node.add_input("same", data_type="image")
        node.add_input("m", multi=True)
        node.add_output("same", data_type="image")
        node.add_output("second", data_type="tensor")
        graph.add_node(node)
    other = graph.add_edge("c", "same", "d", "same")
    edge = graph.add_edge("a", "same", "b", "same")
    extra = graph.add_edge("d", "same", "b", "m")
    canvas = BlueprintCanvas(graph)
    try:
        graph.clear_history()
        initial = graph.to_dict()
        signals = []
        graph.edge_reconnected.connect(lambda e: signals.append(("模型", e.id)))
        canvas.edge_reconnected.connect(lambda e: signals.append(("画布", e.id)))
        canvas._select_edge(edge.id, False)
        widget = canvas.edge_widget(edge.id)
        canvas.execution().set_path(["a", "b"])
        assert_true(widget.flowing)
        old_path = widget.path()
        old_color = widget._color()
        revision = graph.revision
        assert_true(graph.reconnect_edge(edge.id) is edge)
        assert_true(graph.reconnect_edge("未知", from_node="b") is None)
        for invalid in (dict(to_node="a"), dict(to_pin="无效"),
                        dict(from_node="未知"), dict(from_pin="second"),
                        dict(from_node="d", to_pin="m")):
            assert_true(graph.reconnect_edge(edge.id, **invalid) is None)
        assert_eq(signals, [])
        assert_eq(graph.revision, revision)
        assert_true(not graph.can_undo())
        assert_true(graph.reconnect_edge(edge.id, to_node="d") is edge)
        assert_true(graph.edge(other.id) is None)
        assert_true(widget is canvas.edge_widget(edge.id))
        assert_true(widget.selected and not widget.flowing)
        assert_true(widget.path() is not old_path)
        assert_eq(canvas._edge_spatial_index.rect(edge.id), widget.bounding_rect())
        assert_eq(len(signals), 2)
        assert_true(graph.undo())
        assert_eq(initial, graph.to_dict())
        assert_true(graph.edge(other.id) is other and widget.flowing)
        assert_true(not graph.can_undo())
        assert_true(graph.redo() and graph.undo())
        assert_true(graph.reconnect_edge(edge.id, from_pin="second", to_pin="m") is edge)
        assert_true(widget._color() != old_color)
        assert_true(widget.flowing and graph.edge(extra.id) is extra)
        assert_true(graph.reconnect_edge(edge.id, from_node="c") is edge)
        assert_true(not widget.flowing)
        for node in graph.nodes():
            assert_eq(graph.edges_of(node.id), [e for e in graph.edges()
                                                if node.id in (e.to_node, e.from_node)])
        data = graph.to_dict()
        assert_eq(BlueprintGraph.from_dict(data).to_dict(), data)
        assert_true(graph.undo() and graph.undo())
        assert_eq(initial, graph.to_dict())
    finally:
        canvas.close()


@check("边校验矩阵：类型 / 方向 / 自连 / 重复 / 单连接替换 / multi")
def _():
    graph = BlueprintGraph()
    src = BlueprintNode("load_image", "加载")
    src.add_output("img", "图像", "image")
    src.add_output("any_o", "任意", "any")
    exe = BlueprintNode("start", "开始")
    exe.add_output("out", "开始", "exec")
    dst = BlueprintNode("infer", "推理")
    dst.add_input("in", "进入", "exec")
    dst.add_input("img", "图像", "image")
    dst.add_input("tensor", "张量", "tensor")
    dst.add_input("multi_in", "任意多", "any", multi=True)
    dst.add_output("out", "退出", "exec")
    for n in (src, exe, dst):
        graph.add_node(n)

    # 类型不兼容拒绝
    assert_true(graph.add_edge(src.id, "img", dst.id, "tensor") is None,
                "image→tensor 应拒绝")
    assert_true(graph.add_edge(exe.id, "out", dst.id, "img") is None,
                "exec→image 应拒绝")
    # any 通配（双向）
    assert_true(graph.add_edge(src.id, "any_o", dst.id, "img") is not None,
                "any→image 应通过")
    assert_true(graph.add_edge(src.id, "img", dst.id, "multi_in") is not None,
                "image→any(multi) 应通过")
    # 方向校验
    assert_true(graph.add_edge(dst.id, "in", src.id, "img") is None,
                "输入当输出应拒绝")
    assert_true(graph.add_edge(src.id, "img", dst.id, "out") is None,
                "输出当输入应拒绝")
    # 自连拒绝
    assert_true(graph.add_edge(dst.id, "out", dst.id, "in") is None,
                "自连应拒绝")
    # 重复拒绝
    e1 = graph.add_edge(exe.id, "out", dst.id, "in")
    assert_true(e1 is not None, "exec 首次应成功")
    assert_true(graph.add_edge(exe.id, "out", dst.id, "in") is None,
                "完全重复应拒绝")
    # 单连接替换：非 multi 输入接新边时旧边自动移除
    removed = []
    graph.edge_removed.connect(removed.append)
    src2 = BlueprintNode("start", "开始2")
    src2.add_output("out", "开始", "exec")
    graph.add_node(src2)
    e2 = graph.add_edge(src2.id, "out", dst.id, "in")
    assert_true(e2 is not None, "替换边应成功")
    assert_true(e1.id in removed, "旧边应被自动移除")
    assert_true(graph.edge(e1.id) is None and graph.edge(e2.id) is not None,
                "单连接替换结果")
    # multi 输入允许第二条
    e3 = graph.add_edge(src.id, "any_o", dst.id, "multi_in")
    assert_true(e3 is not None, "multi 第二连接应允许")
    # 不存在的节点 / 引脚
    assert_true(graph.add_edge("nope", "x", dst.id, "in") is None, "坏节点")
    assert_true(graph.add_edge(src.id, "nope", dst.id, "in") is None, "坏引脚")


# ---------------------------------------------------------------------------
# 3. 序列化往返
# ---------------------------------------------------------------------------

@check("加载拒绝错误结构、端点和视图，原图、选择、历史和运行状态不变")
def _():
    from copy import deepcopy
    graph, canvas = make_canvas()
    for i, nid in enumerate("abc"):
        node = BlueprintNode("test", nid, node_id=nid)
        node.pos = QPointF(i * 218, 120)
        node.add_output("out", data_type="image")
        node.add_input("in", data_type="image")
        graph.add_node(node)
    edge = graph.add_edge("a", "out", "b", "in")
    canvas.select_nodes(["b"])
    canvas.set_zoom(1.25)
    canvas.center_on("a")
    canvas.execution().start("b")
    data = canvas.to_dict()
    revision = graph.revision
    try:
        for change in (
            lambda d: d.update(view=[]),
            lambda d: d.update(graph={}),
            lambda d: d["view"].update(zoom="inf"),
            lambda d: d["view"].update(offset=[2]),
            lambda d: d["graph"]["edges"][0].update(to_pin="missing"),
            lambda d: d["graph"]["edges"][0].update(from_node="b"),
            lambda d: d["graph"]["edges"][0].update(to_node="missing"),
            lambda d: d["graph"]["edges"].append(dict(edge.to_dict(), id="new", from_node="c")),
            lambda d: d["graph"]["nodes"][0].update(pos=[float("nan"), 2]),
            lambda d: d["graph"]["nodes"][0].update(accent="invalid"),
            lambda d: d["graph"]["nodes"][0].update(pos=[1e40, 0]),
            lambda d: d["graph"]["nodes"][1]["inputs"][0].update(data_type="tensor"),
            lambda d: d["graph"]["nodes"][1]["inputs"][0].update(direction="output"),
            lambda d: d["graph"]["nodes"][1]["inputs"].append({"id": "in"}),
            lambda d: d["graph"].update(nodes=[{}]),
            lambda d: d["graph"].update(schema_version=999),
            lambda d: d["graph"].update(groups=[{"id": "g", "node_ids": ["x"]}]),
        ):
            bad = deepcopy(data)
            change(bad)
            try:
                canvas.from_dict(bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f"错误蓝图被接受：{bad!r}")
            assert_eq(canvas.selected_nodes(), ["b"])
            assert_eq(graph.revision, revision)
            assert_true(graph.can_undo() and graph.edge(edge.id) is edge)
            assert_eq(canvas.to_dict(), data)
            assert_eq(graph.node("b").status, "running")
        legacy = deepcopy(data)
        legacy["graph"]["nodes"][0]["outputs"][0].pop("direction")
        canvas.from_dict(legacy)
        assert_eq(canvas.to_dict(), data)
        assert_true(not graph.can_undo() and not canvas.selected_nodes())
        assert_true(not canvas.execution()._active)
    finally:
        canvas.close()


@check("序列化：graph 与 canvas 往返相等")
def _():
    graph = BlueprintGraph()
    a = BlueprintNode("load_image", "加载图像")
    a.add_output("img", "图像", "image")
    a.pos = QPointF(10.5, 20.25)
    a.properties["path"] = "/tmp/a.png"
    b = BlueprintNode("infer", "推理")
    b.add_input("img", "图像", "image")
    b.add_output("tensor", "张量", "tensor")
    b.pos = QPointF(300.0, 40.0)
    graph.add_node(a)
    graph.add_node(b)
    graph.add_edge(a.id, "img", b.id, "img")
    graph.create_group([b.id, a.id], "推理流程", "serialize-group")
    text = json.dumps(graph.to_dict(), ensure_ascii=False)
    graph2 = BlueprintGraph.from_dict(json.loads(text))
    assert_eq(graph2.to_dict(), graph.to_dict(), "graph 往返应相等")
    assert_eq(graph2.group("serialize-group").node_ids, [b.id, a.id],
              "分组往返成员顺序")
    assert_eq(graph.to_dict()["schema_version"], BlueprintGraph.SCHEMA_VERSION,
              "图 Schema 版本")
    legacy = graph.to_dict()
    legacy.pop("schema_version")
    assert_eq(BlueprintGraph.from_dict(legacy).to_dict(), graph.to_dict(),
              "无版本旧图兼容")
    old_without_groups = graph.to_dict()
    old_without_groups.pop("schema_version")
    old_without_groups.pop("groups")
    assert_eq(BlueprintGraph.from_dict(old_without_groups).groups(), [],
              "旧图缺少 groups 字段兼容")
    try:
        BlueprintGraph.from_dict({
            "schema_version": BlueprintGraph.SCHEMA_VERSION + 1,
            "nodes": [],
            "edges": [],
        })
    except ValueError:
        pass
    else:
        raise AssertionError("未来图 Schema 版本必须拒绝")

    # 画布视图状态
    register_test_types()
    g1, c1 = make_canvas()
    n1 = c1.add_node_at("load_image", QPointF(60, 80))
    n2 = c1.add_node_at("infer", QPointF(420, 200))
    g1.add_edge(n1.id, "img", n2.id, "img")
    g1.create_group([n1.id, n2.id], "画布流程", "canvas-group")
    c1.set_zoom(1.5)
    data = c1.to_dict()
    c1.from_dict(json.loads(json.dumps(data, ensure_ascii=False)))
    assert_true(abs(c1.zoom() - 1.5) < 1e-6, "zoom 还原")
    assert_eq(c1.graph.to_dict(), data["graph"], "画布图往返相等")
    assert_eq(c1.graph.group("canvas-group").title, "画布流程",
              "画布分组往返")
    c1.close()


# ---------------------------------------------------------------------------
# 4. 注册表
# ---------------------------------------------------------------------------

@check("注册表：注册 / 搜索 / 分类 / create / body_builder / 引脚类型")
def _():
    register_test_types()
    reg = NodeRegistry.instance()
    assert_true(reg.spec("start") is not None, "内置 start 应存在")
    assert_true("流程" in reg.categories() and "处理" in reg.categories(),
                "categories")
    hits = reg.search("resize")
    assert_true(any(s.type_name == "resize" for s in hits), "search 命中类型名")
    hits = reg.search("图像")
    assert_true(any(s.type_name == "load_image" for s in hits), "search 命中描述")
    assert_true(all(s.category == "模型" for s in reg.specs("模型")),
                "specs(category)")
    node = reg.create("infer")
    assert_eq([p.id for p in node.inputs], ["in", "img"], "create 输入引脚")
    assert_eq(node.accent, "danger", "create accent")
    # body_builder 注入
    g, c = make_canvas()
    rb = c.add_node_at("resize", QPointF(100, 100))
    w = c.node_widget(rb.id)
    assert_true(w._body is not None, "body 容器应存在")
    assert_true(w._body.findChild(QLabel, "resizeBodyLabel") is not None,
                "body_builder 注入的 QLabel 应存在")
    c.close()
    # 引脚类型注册
    register_pin_type("audio", "#E0A030")
    assert_eq(PIN_COLORS["audio"], "#E0A030", "register_pin_type")
    assert_eq(pin_color("audio"), "#E0A030", "pin_color hex")
    assert_true(pin_color("int") == str(T("color.success")), "pin_color 令牌键")
    assert_true(types_compatible("any", "image") and not types_compatible("int", "str"),
                "types_compatible")


# ---------------------------------------------------------------------------
# 4b. 注册表：owner 命名空间隔离
# ---------------------------------------------------------------------------

@check("注册表 owner：共存 / 解析范围 / 覆盖 WARNING / 注销回退")
def _():
    register_test_types()
    register_owner_types()
    reg = NodeRegistry.instance()
    # 同名类型在两个 owner 下共存，各得各的定义
    spec_a = reg.spec("ns_node", owner=_OWNER_A)
    spec_b = reg.spec("ns_node", owner=_OWNER_B)
    assert_eq(spec_a.title, "命名空间节点 A", "owner A spec")
    assert_eq(spec_b.title, "命名空间节点 B", "owner B spec")
    assert_eq(spec_a.outputs[0]["id"], "img", "owner A 引脚定义")
    assert_eq(spec_b.outputs[0]["id"], "mat", "owner B 引脚定义")
    assert_eq(spec_a.owner, _OWNER_A, "spec.owner 回写")
    # 指定 owner 的解析范围为「该 owner + 全局」
    assert_true(reg.spec("start", owner=_OWNER_A) is not None,
                "owner 画布可用全局内置 start")
    assert_true(reg.spec("resize", owner=_OWNER_A) is not None,
                "owner 解析回退全局类型")
    cats_a = reg.categories(owner=_OWNER_A)
    assert_true("输入" in cats_a and "流程" in cats_a,
                "categories 含本空间与全局")
    assert_true("IO" not in cats_a, "categories 不含其他 owner 的分类")
    hits = reg.search("ns_node", owner=_OWNER_A)
    assert_eq(len(hits), 1, "search 只命中本空间（+全局）的同名类型")
    assert_eq(hits[0].owner, _OWNER_A, "search 命中本空间定义")
    # create 按 owner 解析引脚
    node_a = reg.create("ns_node", owner=_OWNER_A)
    assert_eq([p.id for p in node_a.outputs], ["img"], "create owner A 引脚")
    node_b = reg.create("ns_node", owner=_OWNER_B)
    assert_eq([p.id for p in node_b.outputs], ["mat"], "create owner B 引脚")
    # 不传 owner 旧行为：全局优先；全局未命中跨空间多命中记 WARNING
    handler = _ListHandler()
    reg_logger = logging.getLogger("InstructionX_UIKit.blueprint.registry")
    reg_logger.addHandler(handler)
    try:
        spec_any = reg.spec("ns_node")
        assert_true(spec_any is not None, "跨空间兜底仍返回定义")
        assert_true(any(r.levelno >= logging.WARNING for r in handler.records),
                    "多命名空间命中应记 WARNING")
        # 同空间重复注册：同定义静默幂等，异定义覆盖记 WARNING
        handler.records.clear()
        register_owner_types()
        assert_eq(len(handler.records), 0, "同定义重复注册应静默")
        register_node_type(
            "ns_node", "命名空间节点 A2", "输入", owner=_OWNER_A,
            outputs=[{"id": "pix", "name": "像素", "data_type": "image"}],
        )
        assert_true(any(r.levelno >= logging.WARNING for r in handler.records),
                    "同空间异定义覆盖应记 WARNING")
        assert_eq(reg.spec("ns_node", owner=_OWNER_A).outputs[0]["id"], "pix",
                  "覆盖后新定义生效")
        register_owner_types()  # 恢复 A 原定义，保证用例可重入
    finally:
        reg_logger.removeHandler(handler)
    # unregister：owner 优先，未命中回退全局
    assert_true(reg.unregister("ns_node", owner=_OWNER_B), "注销 owner B 定义")
    assert_true(reg.spec("ns_node", owner=_OWNER_B) is None,
                "注销后回退全局仍未命中")
    assert_true(reg.spec("ns_node", owner=_OWNER_A) is not None,
                "注销不影响其他 owner")
    register_owner_types()  # 恢复 B，保证用例可重入
    # 不传 owner 的旧调用对全局类型行为不变
    assert_true(reg.spec("load_image") is not None, "全局类型查询不受影响")


@check("画布 / 菜单 / 节点体：owner 透传解析")
def _():
    register_test_types()
    register_owner_types()
    g = BlueprintGraph()
    c = BlueprintCanvas(g, owner=_OWNER_A)
    c.resize(960, 640)
    c.show()
    app.processEvents()
    # 画布按 owner 创建节点（标题 / 引脚来自本空间 spec）
    n = c.add_node_at("ns_node", QPointF(80, 120))
    assert_eq(n.title, "命名空间节点 A", "画布按 owner 创建节点")
    assert_eq([p.id for p in n.outputs], ["img"], "画布节点引脚来自 owner spec")
    s = c.add_node_at("start", QPointF(80, 320))
    assert_true(s is not None, "全局内置类型仍可用于 owner 画布")
    # 创建菜单只列「该 owner + 全局」：A 私有类型对 B 不可见
    menu_a = NodeCreationMenu(c, owner=_OWNER_A)
    menu_a.popup_at(QPoint(50, 50))
    app.processEvents()
    types_a = menu_a.matching_types()
    assert_true("ns_only_a" in types_a, "菜单含本空间私有类型")
    assert_true("start" in types_a and "resize" in types_a, "菜单含全局类型")
    menu_a.close()
    menu_b = NodeCreationMenu(c, owner=_OWNER_B)
    menu_b.popup_at(QPoint(50, 50))
    app.processEvents()
    types_b = menu_b.matching_types()
    assert_true("ns_only_a" not in types_b, "其他空间私有类型不可见")
    assert_true("ns_node" in types_b, "本空间同名类型可见")
    menu_b.close()
    # 节点体 body_builder 按 owner 解析
    w_node = c.add_node_at("ns_widget", QPointF(420, 120))
    w = c.node_widget(w_node.id)
    assert_true(w._body is not None, "body 容器应存在")
    assert_true(w._body.findChild(QLabel, "ownerABody") is not None,
                "节点体应使用 owner A 的 body_builder")
    assert_true(w._body.findChild(QLabel, "ownerBBody") is None,
                "节点体不应使用其他 owner 的 body_builder")
    c.close()


# ---------------------------------------------------------------------------
# 5. 画布：add_node_at / 边部件几何
# ---------------------------------------------------------------------------

@check("画布：add_node_at 位置与程序建边边部件几何")
def _():
    register_test_types()
    g, c = make_canvas()
    a = c.add_node_at("load_image", QPointF(80, 120))
    b = c.add_node_at("infer", QPointF(460, 240))
    assert_eq((a.pos.x(), a.pos.y()), (80.0, 120.0), "node.pos")
    wa = c.node_widget(a.id)
    tl = wa.geometry().topLeft()
    expect = c.scene_to_view(a.pos)
    assert_true(abs(tl.x() - expect.x()) < 2 and abs(tl.y() - expect.y()) < 2,
                "控件几何应与视图变换一致")
    edge = g.add_edge(a.id, "img", b.id, "img")
    assert_true(edge is not None, "建边")
    ew = c.edge_widget(edge.id)
    assert_true(ew is not None, "边部件存在")
    src = c.pin_scene_pos(a.id, "img")
    tgt = c.pin_scene_pos(b.id, "img")
    assert_true((ew.source_pos() - src).manhattanLength() < 0.01
                and (ew.target_pos() - tgt).manhattanLength() < 0.01,
                "边端点应等于引脚场景坐标")
    br = ew.bounding_rect()
    assert_true(br.contains(src) and br.contains(tgt), "外接矩形含端点")
    assert_true(ew.contains((src + tgt) / 2, tol=40), "中点附近命中")
    c.close()


# ---------------------------------------------------------------------------
# 6. 画布：模拟引脚拖拽建边
# ---------------------------------------------------------------------------

@check("画布：拖动中断后位置、热区、边和历史保持一致")
def _():
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent

    register_test_types()
    graph, canvas = make_canvas()
    try:
        a = canvas.add_node_at("load_image", QPointF(80, 120))
        b = canvas.add_node_at("resize", QPointF(490, 150))
        edge = graph.add_edge(a.id, "img", b.id, "img")
        starts = {a.id: QPointF(a.pos), b.id: QPointF(b.pos)}
        moved = []
        canvas.node_moved.connect(lambda nid, pos: moved.append((nid, pos)))
        for action in ("取消", "失焦", "隐藏", "删除", "丢失松手"):
            canvas.show()
            app.processEvents()
            canvas.select_nodes([a.id, b.id])
            graph.clear_history()
            widget = canvas.node_widget(a.id)
            QTest.mousePress(widget, Qt.LeftButton, pos=QPoint(40, 12))
            assert canvas._drag is not None
            canvas._drag_to(QPointF(165, 144))
            assert a.pos == starts[a.id] + QPointF(45, 12)
            if action == "取消":
                QTest.keyClick(canvas, Qt.Key_Escape)
            elif action == "失焦":
                app.sendEvent(canvas, QEvent(QEvent.WindowDeactivate))
            elif action == "隐藏":
                canvas.hide()
            elif action == "删除":
                assert graph.remove_node(b.id) and graph.undo()
            else:
                local = QPointF(68, 17)
                event = QMouseEvent(QEvent.MouseMove, local, widget.mapToGlobal(local),
                                    Qt.NoButton, Qt.NoButton, Qt.NoModifier)
                app.sendEvent(widget, event)
                assert len(moved) == 2 and a.pos == starts[a.id] + QPointF(45, 12)
                assert graph.undo()
            assert canvas._drag is None and not canvas._drag_moved
            assert not graph.can_undo() and (action == "丢失松手" or not moved)
            QTest.mouseRelease(widget, Qt.LeftButton, pos=QPoint(10, 10))
            for nid, point in starts.items():
                assert graph.node(nid).pos == point
                assert canvas._spatial_index.rect(nid).topLeft() == point
                assert canvas.node_widget(nid).pos() == point.toPoint()
            assert canvas._edge_spatial_index.rect(edge.id) == canvas.edge_widget(
                edge.id).bounding_rect()
    finally:
        canvas.close()


@check("画布：Shift 改接输入和输出，多线歧义、取消、失焦及外部删除")
def _():
    from PySide6.QtCore import QEvent
    graph, canvas = make_canvas()
    for i, nid in enumerate("abcd"):
        node = BlueprintNode("test", nid, node_id=nid)
        node.pos = QPointF(60 + i % 2 * 410, 80 + i // 2 * 210)
        node.add_input("i")
        node.add_output("o")
        graph.add_node(node)
    edge = graph.add_edge("a", "o", "b", "i")
    graph.clear_history()
    canvas.fit_view()
    app.processEvents()

    def press(nid, pin_id):
        handle = canvas.node_widget(nid).pin_widget(pin_id)
        QTest.mousePress(handle, Qt.LeftButton, Qt.ShiftModifier, handle.rect().center())

    def release(nid, pin_id):
        handle = canvas.node_widget(nid).pin_widget(pin_id)
        pos = handle.mapTo(canvas, handle.rect().center())
        QTest.mouseMove(canvas, pos)
        assert_eq(canvas._wire_target[0], nid)
        assert_true(graph.edge(edge.id) is edge)
        preview = canvas._wire.path()
        QTest.mouseRelease(canvas, Qt.LeftButton, Qt.ShiftModifier, pos)
        assert_true(canvas._wire is None)
        assert_eq(canvas.edge_widget(edge.id).path(), preview)

    try:
        press("b", "i")
        assert_true(canvas._wire_edge is edge and not canvas._wire.reverse)
        release("d", "i")
        assert_eq(edge.to_node, "d")
        assert_true(graph.undo() and edge.to_node == "b")
        press("a", "o")
        assert_true(canvas._wire_edge is edge and canvas._wire.reverse)
        release("c", "o")
        assert_eq(edge.from_node, "c")
        assert_true(graph.undo() and edge.from_node == "a")
        for how in ("空白", "键盘", "失焦", "停用"):
            press("b", "i")
            assert_true(canvas._wire is not None)
            if how == "键盘":
                QTest.keyClick(canvas, Qt.Key_Escape)
            elif how == "失焦":
                app.sendEvent(canvas, QEvent(QEvent.WindowDeactivate))
            elif how == "停用":
                canvas.on_ui_deactivated()
                canvas.on_ui_activated()
            QTest.mouseRelease(canvas, Qt.LeftButton, Qt.ShiftModifier, QPoint(8, 8))
            assert_true(not graph.can_undo() and graph.edge(edge.id) is edge)
            assert_true(canvas._wire is canvas._wire_edge is canvas._pending_wire is None)
        other = graph.add_edge("a", "o", "d", "i")
        press("a", "o")
        assert_true(canvas._wire is None)
        QTest.mouseRelease(canvas, Qt.LeftButton, Qt.ShiftModifier, QPoint(8, 8))
        canvas._select_edge(edge.id, False)
        press("a", "o")
        release("c", "o")
        assert_eq(edge.from_node, "c")
        assert_eq(other.from_node, "a")
        press("c", "o")
        graph.remove_edge(edge.id)
        assert_true(canvas._wire is canvas._wire_edge is None)
        QTest.mouseRelease(canvas, Qt.LeftButton, Qt.ShiftModifier, QPoint(8, 8))
    finally:
        canvas.close()


@check("节点：不同缩放下输入输出热区中心精确对准引脚")
def _():
    from InstructionX_UIKit.blueprint import BlueprintNode, NodeWidget

    node = BlueprintNode("test", "非整数缩放")
    node.add_input("i")
    node.add_output("o")
    node.add_output("next")
    view = NodeWidget(node)
    try:
        for scale in (1.0, 0.93103448, 0.4375, 0.667, 1.125, 1.375, 1.786, 2.0):
            view.apply_view(QPointF(3.4, 6.7), scale)
            for key in ("i", "o", "next"):
                pin = view.pin_widget(key)
                center = pin.mapTo(view, pin.rect().center())
                expected = (pin.logical_center() * scale).toPoint()
                assert center == expected, (key, scale, center, expected)
    finally:
        view.deleteLater()


@check("画布：运行时新增同名输入输出后可直接拖线，方向内禁止重复")
def _():
    graph, canvas = make_canvas()
    try:
        a = canvas.add_node(BlueprintNode("test", "甲"), QPointF(30, 60))
        b = canvas.add_node(BlueprintNode("test", "乙"), QPointF(375, 60))
        a.add_output("data")
        source = canvas.node_widget(a.id).pin_widget("data", PinDirection.Output)
        a.add_input("data")
        b.add_input("data")
        target = canvas.node_widget(b.id).pin_widget("data", PinDirection.Input)
        app.processEvents()
        assert_true(source.isVisible() and target.isVisible())
        assert_true(canvas.node_widget(a.id).pin_widget("data", PinDirection.Output) is source)
        for add in (a.add_input, a.add_output):
            try:
                add("data")
            except ValueError:
                pass
            else:
                raise AssertionError("引脚同向重复应被拒绝")
        QTest.mousePress(source, Qt.LeftButton, pos=source.rect().center())
        assert_true(canvas._wire is not None)
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=target.mapTo(canvas, target.rect().center()))
        assert_eq(len(graph.edges()), 1)
        edge = graph.edges()[0]
        assert_eq((edge.from_node, edge.to_node), (a.id, b.id))
        assert_eq(canvas.edge_widget(edge.id).source_pos(), source.scene_center())
        assert_eq(canvas.edge_widget(edge.id).target_pos(), target.scene_center())
    finally:
        canvas.close()


@check("画布：屏幕外引脚按需创建，首次显示和移出再返回保留原生拖线与几何")
def _():
    graph, canvas = make_canvas()
    try:
        for index in range(16):
            node = BlueprintNode("item", str(index), node_id=str(index))
            node.pos = QPointF(30 + index * 2100, 30)
            node.add_input("i")
            node.add_output("o")
            graph.add_node(node)
        app.processEvents()
        first = canvas.node_widget("0")
        assert_true(first._handles_ready and len(first._handles) == 2)
        assert_eq(sum(len(w._handles) for w in canvas._node_widgets.values()), 2)
        hidden = canvas.node_widget("7")
        hidden.node.add_input("later")
        assert_true(not hidden._handles)
        pin = hidden.pin_widget("later")
        assert_true(not pin.isVisible() and pin.y() > hidden.pin_widget("i").y())
        canvas.set_zoom(0.6)
        canvas.center_on("7")
        app.processEvents()
        assert_true(hidden.pin_widget("later") is pin and pin.isVisible())
        canvas.center_on("11")
        app.processEvents()
        target = canvas.node_widget("11")
        assert_true(target._handles_ready and target.pin_widget("o").isVisible())
        QTest.mousePress(target.pin_widget("o"), Qt.LeftButton)
        assert_true(canvas._wire is not None)
        QTest.keyClick(canvas, Qt.Key_Escape)
        assert_true(canvas._wire is None)
        canvas.center_on("7")
        assert_true(hidden.pin_widget("later") is pin and pin.isVisible())
    finally:
        canvas.close()


@check("画布：QTest 模拟引脚拖拽建边（临时线 + 磁吸）")
def _():
    register_test_types()
    g, c = make_canvas()
    a = c.add_node_at("load_image", QPointF(80, 120))
    b = c.add_node_at("resize", QPointF(520, 120))
    c.fit_view()
    app.processEvents()
    wa, wb = c.node_widget(a.id), c.node_widget(b.id)
    h_out = wa.pin_widget("img", PinDirection.Output)
    h_in = wb.pin_widget("img", PinDirection.Input)
    assert_true(h_out is not None and h_in is not None, "引脚热区存在")
    QTest.mousePress(h_out, Qt.LeftButton, pos=h_out.rect().center())
    assert_true(c._wire is not None, "按下引脚应出现临时线")
    target_view = h_in.mapTo(c, h_in.rect().center())
    mid = QPoint((h_out.mapTo(c, h_out.rect().center()).x() + target_view.x()) // 2,
                 target_view.y())
    QTest.mouseMove(c, mid)
    QTest.mouseMove(c, target_view)
    app.processEvents()
    assert_true(c._wire_target is not None, "磁吸应命中兼容引脚")
    QTest.mouseRelease(c, Qt.LeftButton, pos=target_view)
    app.processEvents()
    assert_eq(len(g.edges()), 1, "拖拽松开应建边")
    edge = g.edges()[0]
    assert_eq((edge.from_node, edge.from_pin, edge.to_node, edge.to_pin),
              (a.id, "img", b.id, "img"), "边端点正确")
    c.close()


# ---------------------------------------------------------------------------
# 7. 画布：橡皮筋框选 / Ctrl 多选 / Delete
# ---------------------------------------------------------------------------

@check("蓝图只发最终选区，保持顺序、Ctrl 追加和边选择，忽略重复或已失效节点")
def _():
    graph, canvas = make_canvas()
    for key in "abc":
        node = BlueprintNode("item", key, node_id=key)
        node.add_input("i")
        node.add_output("o")
        graph.add_node(node)
    edge = graph.add_edge("a", "o", "b", "i")
    events = []
    settled = []
    canvas.selection_changed.connect(lambda ids: events.append((ids, canvas.selected_edges())))
    canvas.selection_settled.connect(lambda ids: settled.append((ids, canvas.selected_edges())))
    canvas.clear_selection()
    canvas.select_nodes(iter(["b", "a", "b", "缺失"]))
    canvas.select_nodes(["b", "a"])
    canvas.toggle_node_selected("缺失")
    assert_eq(events, [(["b", "a"], [])])
    stayed = canvas.node_widget("a")
    calls = []
    original = stayed.set_selected

    def tracked(on):
        calls.append(on)
        original(on)

    stayed.set_selected = tracked
    try:
        canvas.select_nodes(["a", "c"])
        canvas.select_nodes(["c", "a"])
        assert_eq(calls, [])
        assert_true(stayed.is_selected() and not canvas.node_widget("b").is_selected())
    finally:
        stayed.set_selected = original
    canvas._select_edge(edge.id, True)
    canvas._select_edge(edge.id, True)
    canvas.select_nodes(["a", "b"], additive=True)
    assert_true(canvas._edge_widgets[edge.id].selected)
    canvas.select_nodes(["c", "a", "b"])
    assert_true(not canvas._edge_widgets[edge.id].selected)
    canvas._select_edge(edge.id, False)
    graph.remove_edge(edge.id)
    canvas.clear_selection()
    assert_eq(events, [
        (["b", "a"], []), (["a", "c"], []), (["c", "a"], []),
        (["c", "a"], [edge.id]), (["c", "a", "b"], [edge.id]),
        (["c", "a", "b"], []), ([], [edge.id]), ([], []),
    ])
    assert_eq(settled, events)
    canvas.close()


@check("蓝图按下后延至手势结束通知选区，撤销、失焦和删除不留下旧节点")
def _():
    from PySide6.QtCore import QEvent

    graph, canvas = make_canvas()
    for i, key in enumerate("abcd"):
        node = BlueprintNode("item", key, node_id=key)
        node.pos = QPointF(40 + 215 * i, 120)
        graph.add_node(node)
    group = graph.create_group(["a", "b"])
    graph.clear_history()
    early, late = [], []
    canvas.selection_changed.connect(early.append)
    canvas.selection_settled.connect(late.append)

    def press(key, modifiers=Qt.NoModifier):
        widget = canvas.node_widget(key)
        canvas._node_press(widget, QPointF(widget.pos()) + QPointF(24, 10), modifiers)

    try:
        press("a")
        assert_eq(early, [["a"]])
        assert_eq(late, [])
        canvas._end_drag()
        assert_eq(late, early)
        press("a")
        canvas._drag_to(QPointF(160, 130))
        canvas._end_drag()
        assert_eq(late, [["a"]])
        assert graph.undo()
        press("b")
        canvas._drag_to(QPointF(350, 155))
        assert_eq(late, [["a"]])
        QTest.keyClick(canvas, Qt.Key_Escape)
        assert_eq(late, [["a"], ["b"]])
        press("a", Qt.ControlModifier)
        assert_eq(early[-1], ["b", "a"])
        assert len(late) == 2
        QApplication.sendEvent(canvas, QEvent(QEvent.WindowDeactivate))
        assert_eq(late, early)
        press("a", Qt.ControlModifier)
        assert canvas._drag is None and late[-1] == ["b"]
        header = canvas.scene_to_view(canvas.group_bounds(group.id).topLeft()) + QPointF(25, 10)
        QTest.mousePress(canvas, Qt.LeftButton, pos=header.toPoint())
        assert canvas._drag and early[-1] == ["a", "b"] and late[-1] == ["b"]
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=header.toPoint())
        assert_eq(late, early)
        press("c")
        canvas._drag_to(QPointF(490, 145))
        n = len(late)
        graph.remove_items(node_ids=["c", "b"])
        assert_eq(late[n:], [[]])
        assert canvas._drag is None

        def drop_immediately(ids):
            if "d" in ids:
                graph.remove_node("d")

        canvas.selection_changed.connect(drop_immediately)
        press("d")
        assert_eq(late[n:], [[], []])
        assert canvas._drag is None and not canvas.selected_nodes()
    finally:
        canvas.close()


@check("图与画布一次删除多个节点和连线，撤销恢复对象、顺序、分组和关联索引")
def _():
    graph, canvas = make_canvas()
    for key in "abcdef":
        node = BlueprintNode("item", key, node_id=key)
        node.add_input("i", multi=True)
        node.add_output("o")
        node.pos = QPointF(20 + 110 * len(graph.nodes()), 30)
        graph.add_node(node)
    edges = [graph.add_edge(a, "o", b, "i")
             for a, b in ("ab", "bc", "cd", "de", "ef", "ea", "ac", "cf", "db", "fa")]
    nodes = graph.nodes()
    group = graph.create_group(["e", "b", "d", "a"])
    graph.clear_history()
    initial = graph.to_dict()
    canvas.select_nodes(["b", "d"])
    canvas._select_edge(edges[4].id, True)
    canvas._select_edge(edges[0].id, True)
    events, removed = [], []
    canvas.selection_changed.connect(events.append)
    graph.edge_removed.connect(removed.append)
    QTest.keyClick(canvas, Qt.Key_Delete)
    app.processEvents()
    assert_eq(events, [[]])
    assert_eq(len(removed), len(set(removed)))
    assert_eq(group.node_ids, ["e", "a"])
    assert_eq([node.id for node in graph.nodes()], list("acef"))
    assert_eq([e for e in graph.edges()], [edges[i] for i in (5, 6, 7, 9)])
    after = graph.to_dict()
    for _index in range(5):
        assert_true(graph.undo() and not graph.can_undo())
        assert_eq(graph.to_dict(), initial)
        assert_true(graph.group(group.id) is group)
        assert_true(all(graph.edge(e.id) is e for e in edges))
        assert_true(all(graph.node(n.id) is n for n in nodes))
        for node in nodes:
            assert_eq(graph.edges_of(node.id), [e for e in edges if node.id in
                                                (e.to_node, e.from_node)])
        assert_true(graph.redo() and not graph.can_redo())
        assert_eq(graph.to_dict(), after)
        app.processEvents()
    assert_true(graph.undo())
    assert_true(not graph.remove_items(node_ids=["缺失"]) and graph.can_redo())
    canvas._disconnect_node("c")
    assert_eq(graph.edges_of("c"), [])
    assert_true(graph.undo())
    assert_eq(graph.to_dict(), initial)
    assert_true(graph.remove_items(node_ids=["b", "b"], edge_ids=[edges[0].id] * 2))
    assert_true(graph.undo())
    assert_eq(graph.to_dict(), initial)
    canvas.close()


@check("画布：平移与框选接收松手时的最终位移，右击菜单保留点击容差")
def _():
    register_test_types()
    graph, canvas = make_canvas()
    try:
        a = canvas.add_node_at("load_image", QPointF(270, 140))
        b = canvas.add_node_at("resize", QPointF(600, 180))
        graph.clear_history()
        viewport = canvas._viewport
        target = canvas.node_widget(a.id)
        menus = []
        canvas._open_node_menu = lambda node, _pos: menus.append(node.node.id)
        QTest.mousePress(viewport, Qt.MiddleButton, pos=QPoint(20, 28))
        QTest.mouseMove(viewport, QPoint(80, 58))
        assert_eq(canvas._offset, QPointF(60, 30))
        QTest.mouseRelease(viewport, Qt.MiddleButton, pos=QPoint(120, 68))
        assert_eq(canvas._offset, QPointF(100, 40))
        assert_eq(target.pos(), QPoint(370, 180))
        QTest.mousePress(viewport, Qt.LeftButton, pos=QPoint(12, 18))
        QTest.mouseMove(viewport, QPoint(60, 50))
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=QPoint(510, 300))
        assert_eq(canvas.selected_nodes(), [a.id])
        QTest.mousePress(viewport, Qt.LeftButton, Qt.ControlModifier, QPoint(940, 520))
        QTest.mouseRelease(viewport, Qt.LeftButton, Qt.ControlModifier, QPoint(712, 236))
        assert_eq(set(canvas.selected_nodes()), {a.id, b.id})
        for widget in (target, viewport):
            initial = QPointF(canvas._offset)
            QTest.mousePress(widget, Qt.RightButton, pos=QPoint(12, 8))
            QTest.mouseRelease(widget, Qt.RightButton, pos=QPoint(32, 16))
            assert_eq(canvas._offset, initial + QPointF(20, 8))
            assert_true(not canvas._rpan and canvas._rpress is None)
        assert_eq(menus, [])
        QTest.mousePress(target, Qt.RightButton, pos=QPoint(12, 8))
        QTest.mouseRelease(target, Qt.RightButton, pos=QPoint(14, 9))
        assert_eq(menus, [a.id])
        QTest.keyPress(canvas, Qt.Key_Space)
        initial = QPointF(canvas._offset)
        QTest.mousePress(viewport, Qt.LeftButton, pos=QPoint(88, 48))
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=QPoint(28, 18))
        QTest.keyRelease(canvas, Qt.Key_Space)
        assert_eq(canvas._offset, initial - QPointF(60, 30))
        assert_eq(target.pos(), canvas.scene_to_view(a.pos).toPoint())
        assert_true(not graph.can_undo() and not canvas._gesture_deferred)
    finally:
        canvas.close()


@check("画布：失焦、切页、Esc、松手丢失安全终止平移与框选，缩放定时器停止")
def _():
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent

    register_test_types()
    graph, canvas = make_canvas()
    try:
        node = canvas.add_node_at("load_image", QPointF(120, 120))
        graph.clear_history()
        viewport = canvas._viewport
        for button in (Qt.MiddleButton, Qt.LeftButton, Qt.RightButton):
            for action in ("失焦", "切页", "取消", "丢失松手"):
                target = canvas.node_widget(node.id) if button == Qt.RightButton else viewport
                start = QPoint(14, 8)
                QTest.mousePress(target, button, pos=start)
                QTest.mouseMove(target, start + QPoint(12, 6))
                assert_true(canvas._panning or canvas._rpan or canvas._band is not None)
                offset = QPointF(canvas._offset)
                if action == "失焦":
                    app.sendEvent(canvas, QEvent(QEvent.WindowDeactivate))
                elif action == "切页":
                    canvas.hide()
                    canvas.show()
                elif action == "取消":
                    QTest.keyClick(canvas, Qt.Key_Escape)
                else:
                    pos = QPointF(66, 60)
                    app.sendEvent(target, QMouseEvent(
                        QEvent.MouseMove, pos, target.mapToGlobal(pos),
                        Qt.NoButton, Qt.NoButton, Qt.NoModifier))
                assert_true(not canvas._panning and not canvas._rpan)
                assert_true(canvas._rpress is None and canvas._band is None)
                assert_true(not canvas._gesture_deferred and not canvas._space_down)
                QTest.mouseRelease(target, button, pos=QPoint(470, 440))
                assert_eq(canvas._offset, offset)
                assert_eq(canvas.selected_nodes(), [])
        QTest.mousePress(viewport, Qt.MiddleButton, pos=QPoint(14, 8))
        QTest.keyClick(canvas, Qt.Key_Space)
        QTest.mousePress(viewport, Qt.LeftButton, pos=QPoint(14, 8))
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=QPoint(18, 8))
        assert_true(canvas._panning and canvas._band is None)
        QTest.mouseRelease(viewport, Qt.MiddleButton, pos=QPoint(26, 14))
        assert_true(not canvas._panning)
        QTest.keyPress(canvas, Qt.Key_Space)
        canvas.set_zoom(1.2)
        assert_true(canvas._zoom_settle.isActive())
        canvas.hide()
        assert_true(not canvas._zoom_settle.isActive() and not canvas._zooming)
        assert_true(not canvas._space_down and not graph.can_undo())
    finally:
        canvas.close()


@check("画布：橡皮筋框选选中、Delete 删除连带边")
def _():
    register_test_types()
    g, c = make_canvas()
    a = c.add_node_at("load_image", QPointF(80, 120))
    b = c.add_node_at("resize", QPointF(420, 120))
    d = c.add_node_at("infer", QPointF(760, 120))
    g.add_edge(a.id, "img", b.id, "img")
    g.add_edge(b.id, "img", d.id, "img")
    assert_eq(len(g.edges()), 2, "同名 id 进/出引脚建边（方向特定查找）")
    c.set_zoom(1.0)
    app.processEvents()

    def vp(sp):
        p = c.scene_to_view(QPointF(*sp))
        return QPoint(int(p.x()), int(p.y()))

    # 框选覆盖 a 与 b（不含 d）
    QTest.mousePress(c, Qt.LeftButton, pos=vp((40, 60)))
    QTest.mouseMove(c, vp((700, 320)))
    app.processEvents()
    assert_true(c._band is not None, "框选进行中")
    QTest.mouseRelease(c, Qt.LeftButton, pos=vp((700, 320)))
    app.processEvents()
    assert_eq(set(c.selected_nodes()), {a.id, b.id}, "框选应选中 a/b")

    # Ctrl 点选 d 追加
    wd = c.node_widget(d.id)
    QTest.mouseClick(wd, Qt.LeftButton, Qt.ControlModifier,
                     pos=QPoint(int(wd.width() / 2), 8))
    assert_eq(set(c.selected_nodes()), {a.id, b.id, d.id}, "Ctrl 多选")

    # Delete 删除：3 节点 + 2 边全清
    before = g.to_dict()
    g.clear_history()
    c.setFocus()
    QTest.keyClick(c, Qt.Key_Delete)
    app.processEvents()
    assert_eq(len(g.nodes()), 0, "Delete 删除节点")
    assert_eq(len(g.edges()), 0, "连带边删除")
    QTest.keyClick(c, Qt.Key_Z, Qt.ControlModifier)
    assert_eq(g.to_dict(), before)
    assert_true(not g.can_undo())
    c.close()


# ---------------------------------------------------------------------------
# 8. 画布：缩放 / fit_view / center_on
# ---------------------------------------------------------------------------

@check("画布：缩放夹取、fit_view、center_on")
def _():
    register_test_types()
    g, c = make_canvas()
    a = c.add_node_at("load_image", QPointF(0, 0))
    b = c.add_node_at("infer", QPointF(1200, 800))
    c.set_zoom(0.1)
    assert_true(abs(c.zoom() - 0.25) < 1e-6, "缩放下限")
    c.set_zoom(9.0)
    assert_true(abs(c.zoom() - 2.5) < 1e-6, "缩放上限")
    c.fit_view()
    app.processEvents()
    assert_true(0.25 <= c.zoom() <= 2.5, "fit_view 缩放合法")
    for nid in (a.id, b.id):
        w = c.node_widget(nid)
        assert_true(w.geometry().intersects(c.rect()), "fit_view 后节点可见")
    c.center_on(a.id)
    app.processEvents()
    center_scene = c.view_to_scene(QPointF(c.width() / 2, c.height() / 2))
    na = c.graph.node(a.id)
    node_center = na.pos + QPointF(na.size.width() / 2, na.size.height() / 2)
    assert_true((center_scene - node_center).manhattanLength() < 4.0,
                "center_on 对准节点中心")
    assert_eq([node.id for node in c.search_nodes("load")], [a.id],
              "画布代理搜索")
    assert_true(c.focus_node(a.id), "focus_node 找到节点")
    assert_eq(c.selected_nodes(), [a.id], "focus_node 默认选中")
    assert_true(not c.focus_node("missing"), "focus_node 未命中")
    c.close()


# ---------------------------------------------------------------------------
# 9. execution 运行指示
# ---------------------------------------------------------------------------

@check("执行重置仅刷新有变化的节点，重复重置不触发连线重算")
def _():
    register_test_types()
    g, c = make_canvas()
    try:
        nodes = [c.add_node_at("resize", QPointF(20 + i * 120, 100))
                 for i in range(6)]
        g.add_edge(nodes[0].id, "out", nodes[1].id, "in")
        ex = c.execution()
        ex.set_path([nodes[0].id, nodes[1].id])
        assert_true(ex.path_edge_ids())
        ex.start(nodes[0].id)
        ex.finish(nodes[1].id, 0)
        ex.fail(nodes[2].id, "模拟错误")
        nodes[3].set_elapsed_ms(0)
        nodes[4].error_message = "残留提示"
        changed = []
        for node in nodes:
            node.changed.connect(lambda key=node.id: changed.append(key))
        ex.reset()
        assert_eq(set(changed), {n.id for n in nodes[:5]})
        assert_true(all(n.status == "idle" and n.elapsed_ms is None
                        and n.error_message == "" for n in nodes))
        assert_true(not ex.path_edge_ids() and not ex._active and not ex._t0)
        changed.clear()
        ex.reset()
        assert_eq(changed, [])
    finally:
        c.close()
        c.deleteLater()


@check("execution：start/finish/fail/reset 与耗时徽标像素")
def _():
    register_test_types()
    g, c = make_canvas()
    a = c.add_node_at("start", QPointF(60, 100))
    b = c.add_node_at("resize", QPointF(360, 100))
    d = c.add_node_at("infer", QPointF(660, 100))
    g.add_edge(a.id, "out", b.id, "in")
    g.add_edge(b.id, "out", d.id, "in")
    ex = c.execution()
    fired = {"finished": 0, "nf": []}
    ex.finished.connect(lambda: fired.__setitem__("finished", fired["finished"] + 1))
    ex.node_finished.connect(lambda i, ms: fired["nf"].append((i, ms)))

    # start → running
    ex.start(a.id)
    app.processEvents()
    assert_eq(a.status, "running", "running 状态")
    wa = c.node_widget(a.id)
    assert_true(wa._spinner.isVisible(), "running 旋转圈可见")

    # finish → done + 徽标
    ex.finish(a.id, 12.0)
    app.processEvents()
    assert_eq(a.status, "done", "done 状态")
    assert_eq(wa.elapsed_text(), "12 ms", "耗时徽标文本")
    assert_true(fired["nf"] and abs(fired["nf"][0][1] - 12.0) < 1e-6,
                "node_finished 信号")
    assert_eq(format_elapsed(1200), "1.2 s", "秒格式")

    # 耗时徽标像素存在：徽标矩形内应有文字色像素
    img = wa.grab().toImage()
    scale = wa.width() / wa.node.size.width()
    br = wa.badge_rect()
    assert_true(not br.isNull(), "徽标矩形存在")
    from PySide6.QtGui import QColor
    text_c = QColor(str(T("color.text.secondary")))
    found = 0
    for x in range(int(br.x() * scale), min(img.width(), int((br.x() + br.width()) * scale))):
        for y in range(int(br.y() * scale), min(img.height(), int((br.y() + br.height()) * scale))):
            pc = img.pixelColor(x, y)
            if pc.alpha() > 200 and abs(pc.red() - text_c.red()) < 40 \
                    and abs(pc.green() - text_c.green()) < 40 \
                    and abs(pc.blue() - text_c.blue()) < 40:
                found += 1
    assert_true(found >= 2, f"徽标文字像素应存在（实测 {found}）")

    # 路径高亮
    ex.set_path([a.id, b.id, d.id])
    app.processEvents()
    flowing = [ew.edge.id for ew in c._edge_widgets.values() if ew.flowing]
    assert_eq(len(flowing), 2, "路径两条边应 flowing")
    assert_true(c._flow_timer.isActive(), "流动定时器应启动")

    # fail → error
    ex.start(b.id)
    ex.fail(b.id, "模拟失败")
    app.processEvents()
    assert_eq(b.status, "error", "error 状态")
    assert_true("模拟失败" in c.node_widget(b.id).toolTip(), "error tooltip")

    # finished 信号：active 清空后触发
    assert_true(fired["finished"] >= 1, "finished 信号")

    # reset → 全部 idle、耗时清空、路径取消
    ex.reset()
    app.processEvents()
    assert_true(all(n.status == "idle" for n in g.nodes()), "reset 回 idle")
    assert_true(all(n.elapsed_ms is None for n in g.nodes()), "reset 清耗时")
    assert_true(all(not ew.flowing for ew in c._edge_widgets.values()),
                "reset 取消路径")
    c.close()


# ---------------------------------------------------------------------------
# 10. NodeCreationMenu / NodeContextMenu
# ---------------------------------------------------------------------------

@check("菜单：创建菜单搜索 / 分类 / 兼容过滤，节点菜单动作信号")
def _():
    register_test_types()
    g, c = make_canvas()
    menu = NodeCreationMenu(c)
    chosen = []
    menu.type_chosen.connect(chosen.append)
    menu.popup_at(QPoint(50, 50))
    app.processEvents()
    all_types = menu.matching_types()
    for t in ("start", "load_image", "resize", "infer", "probe"):
        assert_true(t in all_types, f"创建菜单应含 {t}")
    # 分类头存在（列表项多于可选类型数）
    assert_true(menu.list.count() > len(all_types), "分类头应占行")
    # 搜索过滤
    menu.search_edit.setText("resize")
    app.processEvents()
    assert_eq(menu.matching_types(), ["resize"], "搜索过滤")
    # 兼容过滤：只留拥有 Input 且兼容 image 引脚的类型
    menu.search_edit.clear()
    menu._compatible = (PinDirection.Input, "image")
    menu._rebuild()
    compat = menu.matching_types()
    assert_true("resize" in compat and "infer" in compat, "兼容过滤保留")
    assert_true("start" not in compat and "load_image" not in compat,
                "兼容过滤剔除")
    # 回车创建第一项
    menu._compatible = None
    menu.search_edit.setText("probe")
    app.processEvents()
    menu.search_edit.returnPressed.emit()
    app.processEvents()
    assert_eq(chosen, ["probe"], "回车应选第一项")
    # 新契约（708f905 起）：选定条目即 close() 自毁（WA_DeleteOnClose），
    # 此处收尾关闭时菜单可能已销毁，需容错
    try:
        menu.close()
    except RuntimeError:
        pass

    # 节点右键菜单
    fired = []
    nmenu = NodeContextMenu("node-x", c)
    nmenu.delete_requested.connect(fired.append)
    nmenu.add_custom_action("自定义", lambda nid: fired.append("custom:" + nid))
    texts = [a.text() for a in nmenu.actions()]
    for t in ("重命名", "复制", "断开所有连线", "删除", "自定义"):
        assert_true(any(t in x for x in texts), f"动作 {t} 应存在")
    for a in nmenu.actions():
        if a.text() == "删除":
            a.trigger()
        if a.text() == "自定义":
            a.trigger()
    assert_true("node-x" in fired and "custom:node-x" in fired, "动作信号")
    c.close()


# ---------------------------------------------------------------------------
# 11. 截图：亮 / 暗 / 多节点综合
# ---------------------------------------------------------------------------

def build_showcase():
    """构建综合展示图：开始→加载→预处理→推理→保存，多类型引脚混排。"""
    register_node_type(
        "preprocess", "预处理", "处理",
        inputs=[{"id": "in", "name": "进入", "data_type": "exec"},
                {"id": "img", "name": "图像", "data_type": "image"}],
        outputs=[{"id": "out", "name": "退出", "data_type": "exec"},
                 {"id": "img", "name": "图像", "data_type": "image"}],
        accent="warning", description="归一化 / 裁剪",
    )
    register_node_type(
        "save", "保存结果", "输出",
        inputs=[{"id": "in", "name": "进入", "data_type": "exec"},
                {"id": "tensor", "name": "张量", "data_type": "tensor"}],
        accent="success", description="写出到磁盘",
    )
    register_test_types()
    g, c = make_canvas(1100, 680)
    n_start = c.add_node_at("start", QPointF(40, 90))
    n_load = c.add_node_at("load_image", QPointF(40, 300))
    n_pre = c.add_node_at("preprocess", QPointF(360, 180))
    n_infer = c.add_node_at("infer", QPointF(680, 180))
    n_save = c.add_node_at("save", QPointF(950, 240))
    n_probe = c.add_node_at("probe", QPointF(680, 460))
    g.add_edge(n_start.id, "out", n_pre.id, "in")
    g.add_edge(n_load.id, "img", n_pre.id, "img")
    g.add_edge(n_pre.id, "out", n_infer.id, "in")
    g.add_edge(n_pre.id, "img", n_infer.id, "img")
    g.add_edge(n_infer.id, "out", n_save.id, "in")
    g.add_edge(n_infer.id, "tensor", n_save.id, "tensor")
    g.add_edge(n_infer.id, "tensor", n_probe.id, "any_in")
    ex = c.execution()
    ex.set_path([n_start.id, n_pre.id, n_infer.id, n_save.id])
    ex.start(n_start.id)
    ex.finish(n_start.id, 12.0)
    ex.start(n_pre.id)
    ex.finish(n_pre.id, 45.0)
    ex.start(n_infer.id)      # running
    n_probe.properties["note"] = "示例属性"
    n_probe.changed.emit()
    c.select_nodes([n_pre.id])
    c.fit_view()
    app.processEvents()
    return g, c


@check("截图：亮 / 暗 / 多节点综合图")
def _():
    SHOTS.mkdir(parents=True, exist_ok=True)
    ThemeManager.instance().set_mode("light")
    app.processEvents()
    g, c = build_showcase()
    pm = c.grab()
    assert_true(pm.save(str(SHOTS / "blueprint_light.png")), "亮截图保存")
    pm2 = c.grab()
    assert_true(pm2.save(str(SHOTS / "blueprint_overview.png")), "综合图保存")
    ThemeManager.instance().set_mode("dark")
    app.processEvents()
    QTest.qWait(120)
    pm3 = c.grab()
    assert_true(pm3.save(str(SHOTS / "blueprint_dark.png")), "暗截图保存")
    # 主题切换真实生效：两图平均亮度应显著不同
    def avg_lum(pixmap):
        img = pixmap.toImage().scaled(64, 64)
        total = 0
        for x in range(img.width()):
            for y in range(img.height()):
                cc = img.pixelColor(x, y)
                total += (cc.red() + cc.green() + cc.blue()) / 3
        return total / (img.width() * img.height())
    assert_true(avg_lum(pm) - avg_lum(pm3) > 20, "亮暗主题像素差异")
    ThemeManager.instance().set_mode("light")
    app.processEvents()
    c.close()


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def main():
    print("== B1 蓝图组件库自测 ==")
    # 触发所有 @check（模块加载时已执行，此处仅汇总）
    print(f"\n共 {len(_FAILURES)} 项失败" if _FAILURES else "\n全部通过")
    for name in _FAILURES:
        print(f"  失败: {name}")
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
