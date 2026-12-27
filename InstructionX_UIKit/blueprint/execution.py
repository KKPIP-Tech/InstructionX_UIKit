# -*- coding: utf-8 -*-
"""运行指示（BP_SPEC §6）——ComfyUI 式执行状态展示。

``ExecutionController`` 提供**纯 UI** 的运行指示 API：把节点标记为
running / done / error、展示耗时徽标、高亮执行路径上的边（流动虚线）。

重要：本控制器**不执行任何业务逻辑**——不调度、不求值、不跑模型。
它只接收开发者（或模拟器，如 Demo 的 QTimer 顺序模拟）发来的状态
通知并驱动界面反馈。

用法::

    ex = canvas.execution()
    ex.set_path([n1.id, n2.id, n3.id])   # 可选：路径边流动虚线
    ex.start(n1.id)                       # running：脉冲描边 + 旋转圈
    ex.finish(n1.id, 123.0)               # done：success 描边 + "123 ms" 徽标
    ex.fail(n2.id, "模拟失败")            # error：danger 描边 + tooltip
    ex.reset()                            # 全部回 idle，清耗时与路径
"""

import time

from PySide6.QtCore import QObject, Signal

__all__ = ["ExecutionController"]


class ExecutionController(QObject):
    """节点图运行指示控制器（纯 UI，无业务执行）。

    信号:
        node_started(str): 某节点进入 running。
        node_finished(str, float): 某节点完成，参数为耗时毫秒。
        finished(): 所有曾 running 的节点均已结束（finish / fail）。

    由 ``BlueprintCanvas.execution()`` 取得（画布持有唯一实例）。
    """

    node_started = Signal(str)
    node_finished = Signal(str, float)
    finished = Signal()

    def __init__(self, canvas, parent=None):
        super().__init__(parent or canvas)
        self._canvas = canvas
        self._t0 = {}
        self._active = set()
        self._path_edges = []
        self._path_nodes = ()

    # -- 节点状态 ----------------------------------------------------------
    def start(self, node_id: str) -> None:
        """标记节点 running（脉冲描边 + 标题栏旋转圈），记录起始时刻。

        幂等：已在 running 的节点重复调用直接返回——不覆盖起始时刻
        （耗时计时的 t0 保持首次 start）、不重复发射 ``node_started``。
        """
        node = self._canvas.graph.node(node_id)
        if node is None:
            return
        if node_id in self._active:
            return
        self._t0[node_id] = time.perf_counter()
        self._active.add(node_id)
        node.set_status("running")
        self.node_started.emit(node_id)

    def finish(self, node_id: str, elapsed_ms=None) -> None:
        """标记节点 done：success 描边 + 耗时徽标。

        参数:
            node_id: 节点 id。
            elapsed_ms: 耗时毫秒；缺省自动计时（自 ``start`` 起算，
                未 ``start`` 过则为 0）。
        """
        node = self._canvas.graph.node(node_id)
        if node is None:
            return
        t0 = self._t0.pop(node_id, None)
        if elapsed_ms is None:
            elapsed_ms = ((time.perf_counter() - t0) * 1000.0
                          if t0 is not None else 0.0)
        self._active.discard(node_id)
        node.set_elapsed_ms(elapsed_ms)
        node.set_status("done")
        self.node_finished.emit(node_id, float(elapsed_ms))
        self._maybe_finished()

    def fail(self, node_id: str, message: str = "") -> None:
        """标记节点 error：danger 描边 + 错误图标，tooltip 显示 ``message``。"""
        node = self._canvas.graph.node(node_id)
        if node is None:
            return
        self._active.discard(node_id)
        self._t0.pop(node_id, None)
        node.error_message = str(message)
        node.set_status("error")
        self._maybe_finished()

    # -- 路径高亮 ----------------------------------------------------------
    def set_path(self, node_ids) -> None:
        """高亮执行路径上的边（流动虚线动画）。

        参数:
            node_ids: 按执行顺序排列的节点 id 序列；相邻两节点之间
                已存在的边将被标记为 flowing。
        """
        self._path_nodes = tuple(node_ids)
        self._refresh_path()

    def _refresh_path(self) -> None:
        """仅在调用方给出高亮路径后跟随建边、改接和撤销。"""
        if not self._path_nodes and not self._path_edges:
            return
        graph = self._canvas.graph
        ids = self._path_nodes
        current = []
        for a, b in zip(ids, ids[1:]):
            for edge in graph.edges_of(a):
                if edge.from_node == a and edge.to_node == b:
                    widget = self._canvas.edge_widget(edge.id)
                    if widget is not None:
                        widget.set_flowing(True)
                        current.append(widget)
        retained = set(current)
        for widget in self._path_edges:
            if widget not in retained:
                widget.set_flowing(False)
        self._path_edges = current
        if self._path_edges:
            self._canvas._ensure_flow_timer()

    def path_edge_ids(self) -> list:
        """当前被高亮的路径边 id 列表（测试 / 调试用）。"""
        return [w.edge.id for w in self._path_edges]

    def _clear_path(self) -> None:
        self._path_nodes = ()
        for widget in self._path_edges:
            widget.set_flowing(False)
        self._path_edges = []

    # -- 复位 --------------------------------------------------------------
    def reset(self) -> None:
        """全部节点回 idle、清耗时与错误信息、取消路径高亮。"""
        self._clear_path()
        self._active.clear()
        self._t0.clear()
        for node in self._canvas.graph.nodes():
            # 无变化时不要触发节点重排及相邻连线的路径、空间索引更新。
            if node.status == "idle" and node.elapsed_ms is None and node.error_message == "":
                continue
            node.error_message = ""
            if node.elapsed_ms is not None or node.status == "idle":
                # 仅残留错误文案的空闲节点也需要一次 changed 来清除提示。
                node.set_elapsed_ms(None)
            node.set_status("idle")

    # -- 内部 --------------------------------------------------------------
    def _discard_node(self, node) -> None:
        """删除中的节点不能保留活动计时或在撤销后无故恢复旋转。"""
        if node.id not in self._active:
            return
        self._active.discard(node.id)
        self._t0.pop(node.id, None)
        node.set_status("idle")
        self._maybe_finished()

    def _maybe_finished(self) -> None:
        if not self._active:
            self.finished.emit()
