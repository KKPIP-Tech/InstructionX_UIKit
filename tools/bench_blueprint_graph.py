# -*- coding: utf-8 -*-
"""BlueprintGraph 节点和连线模型基线脚本。

脚本只生成临时图模型，不属于 UIKit 运行时，也不包含 Demo 业务执行。
它测量模型构建、连线校验和 JSON 友好序列化，不代表真实 Canvas 绘制帧率。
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

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.blueprint import BlueprintGraph, BlueprintNode


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行 BlueprintGraph 模型基线")
    parser.add_argument("--nodes", type=int, default=1_000)
    parser.add_argument("--edges", type=int, default=5_000)
    return parser


def _build_node(index: int, input_count: int) -> BlueprintNode:
    node = BlueprintNode(
        f"node-{index}",
        f"节点 {index}",
        node_id=f"node-{index}",
    )
    node.add_output("out", "输出", "any")
    for slot in range(input_count):
        node.add_input(f"in-{slot}", f"输入 {slot}", "any")
    return node


def main() -> int:
    args = _parser().parse_args()
    if args.nodes <= 1 or args.edges <= 0:
        raise SystemExit("nodes 必须大于 1，edges 必须为正数")
    if args.edges > args.nodes * (args.nodes - 1):
        raise SystemExit("edges 超出无自连图的可测范围")

    app = QApplication.instance() or QApplication([])
    input_count = (args.edges + args.nodes - 1) // args.nodes
    graph = BlueprintGraph()
    tracemalloc.start()

    build_wall_start = time.perf_counter()
    build_cpu_start = time.process_time()
    for index in range(args.nodes):
        graph.add_node(_build_node(index, input_count))
    node_cpu = time.process_time() - build_cpu_start
    node_wall = time.perf_counter() - build_wall_start

    edge_wall_start = time.perf_counter()
    edge_cpu_start = time.process_time()
    accepted = 0
    for edge_index in range(args.edges):
        target = edge_index % args.nodes
        slot = edge_index // args.nodes
        source = (target + slot + 1) % args.nodes
        if graph.add_edge(
            f"node-{source}", "out", f"node-{target}", f"in-{slot}"
        ):
            accepted += 1
    edge_cpu = time.process_time() - edge_cpu_start
    edge_wall = time.perf_counter() - edge_wall_start

    serialize_wall_start = time.perf_counter()
    serialize_cpu_start = time.process_time()
    payload = graph.to_dict()
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    serialize_cpu = time.process_time() - serialize_cpu_start
    serialize_wall = time.perf_counter() - serialize_wall_start

    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    app.processEvents()

    report = {
        "nodes": len(graph.nodes()),
        "edges_requested": args.edges,
        "edges_accepted": accepted,
        "input_pins_per_node": input_count,
        "node_build_wall_seconds": round(node_wall, 6),
        "node_build_cpu_seconds": round(node_cpu, 6),
        "edge_build_wall_seconds": round(edge_wall, 6),
        "edge_build_cpu_seconds": round(edge_cpu, 6),
        "serialize_wall_seconds": round(serialize_wall, 6),
        "serialize_cpu_seconds": round(serialize_cpu, 6),
        "serialized_bytes": len(encoded.encode("utf-8")),
        "python_current_bytes": current_bytes,
        "python_peak_bytes": peak_bytes,
        "python_peak_mib": round(peak_bytes / 1024 / 1024, 3),
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if accepted == args.edges else 1


if __name__ == "__main__":
    raise SystemExit(main())
