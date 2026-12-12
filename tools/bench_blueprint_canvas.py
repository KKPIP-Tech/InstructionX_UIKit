# -*- coding: utf-8 -*-
"""BlueprintCanvas 大图 offscreen 抓帧基线。

脚本只在 tools 中生成临时 Graph 模型数据，测量 Canvas 子控件抓帧和显式
RHI 快照的耗时、CPU 和 Python 分配峰值。结果用于定位 Graph Canvas 大图
瓶颈，不能替代真实窗口的呈现帧率、原生输入或 4K 验收。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import tracemalloc
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, QEvent
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.blueprint.scene_snapshot import build_scene_snapshot


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行 BlueprintCanvas 大图基线")
    parser.add_argument("--nodes", type=int, default=1_000)
    parser.add_argument("--edges", type=int, default=5_000)
    parser.add_argument("--frames", type=int, default=3)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    return parser


def _build_node(index: int, input_count: int) -> BlueprintNode:
    node = BlueprintNode(
        f"canvas-node-{index}",
        f"节点 {index}",
        node_id=f"canvas-node-{index}",
    )
    node.add_output("out", "输出", "any")
    for slot in range(input_count):
        node.add_input(f"in-{slot}", f"输入 {slot}", "any")
    return node


def _build_graph(nodes: int, edges: int) -> BlueprintGraph:
    input_count = (edges + nodes - 1) // nodes
    graph = BlueprintGraph()
    for index in range(nodes):
        node = _build_node(index, input_count)
        node.pos = QPointF((index % 20) * 240.0, (index // 20) * 160.0)
        graph.add_node(node)
    for edge_index in range(edges):
        target = edge_index % nodes
        slot = edge_index // nodes
        source = (target + slot + 1) % nodes
        graph.add_edge(
            f"canvas-node-{source}",
            "out",
            f"canvas-node-{target}",
            f"in-{slot}",
        )
    return graph


def main() -> int:
    args = _parser().parse_args()
    if args.nodes <= 1 or args.edges <= 0 or args.frames <= 0:
        raise SystemExit("nodes 必须大于 1，edges 和 frames 必须为正数")
    if args.edges > args.nodes * (args.nodes - 1):
        raise SystemExit("edges 超出无自连图的可测范围")
    if args.width <= 0 or args.height <= 0:
        raise SystemExit("width 和 height 必须为正数")

    app = QApplication.instance() or QApplication([])
    tracemalloc.start()
    build_start = time.perf_counter()
    graph = _build_graph(args.nodes, args.edges)
    canvas = BlueprintCanvas(graph)
    canvas.resize(args.width, args.height)
    canvas.show()
    app.processEvents()
    build_wall = time.perf_counter() - build_start

    canvas_times: list[float] = []
    canvas_cpu_times: list[float] = []
    snapshot_times: list[float] = []
    snapshot_cpu_times: list[float] = []
    for _ in range(args.frames):
        app.processEvents()
        started = time.perf_counter()
        cpu_started = time.process_time()
        canvas.grab()
        canvas_times.append(time.perf_counter() - started)
        canvas_cpu_times.append(time.process_time() - cpu_started)

        app.processEvents()
        started = time.perf_counter()
        cpu_started = time.process_time()
        build_scene_snapshot(canvas, 1.0)
        snapshot_times.append(time.perf_counter() - started)
        snapshot_cpu_times.append(time.process_time() - cpu_started)

    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    canvas.close()
    canvas.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()

    report = {
        "nodes": len(graph.nodes()),
        "edges_requested": args.edges,
        "edges_accepted": len(graph.edges()),
        "frames": args.frames,
        "viewport_size": [args.width, args.height],
        "build_wall_seconds": round(build_wall, 6),
        "canvas_grab_wall_seconds": [round(value, 6) for value in canvas_times],
        "canvas_grab_cpu_seconds": [round(value, 6) for value in canvas_cpu_times],
        "rhi_snapshot_wall_seconds": [round(value, 6) for value in snapshot_times],
        "rhi_snapshot_cpu_seconds": [round(value, 6) for value in snapshot_cpu_times],
        "canvas_grab_wall_ms_per_frame": round(
            sum(canvas_times) * 1000 / len(canvas_times), 6),
        "rhi_snapshot_wall_ms_per_frame": round(
            sum(snapshot_times) * 1000 / len(snapshot_times), 6),
        "python_current_bytes": current_bytes,
        "python_peak_bytes": peak_bytes,
        "python_peak_mib": round(peak_bytes / 1024 / 1024, 3),
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if len(graph.edges()) == args.edges else 1


if __name__ == "__main__":
    raise SystemExit(main())
