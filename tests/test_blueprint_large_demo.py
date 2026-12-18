# -*- coding: utf-8 -*-
"""蓝图 Demo 大图基准回归。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from demo.pages.blueprint import (
    BlueprintDemoPage,
    LARGE_GRAPH_EDGE_COUNT,
    LARGE_GRAPH_NODE_COUNT,
)


def main() -> int:
    app = QApplication.instance() or QApplication([])
    page = BlueprintDemoPage()
    page.resize(1280, 800)
    page.show()
    app.processEvents()

    page.build_large_graph()
    app.processEvents()
    assert len(page.graph.nodes()) == LARGE_GRAPH_NODE_COUNT
    assert len(page.graph.edges()) == LARGE_GRAPH_EDGE_COUNT
    nodes = page.graph.nodes()
    for index, node in enumerate(nodes):
        widget = page.canvas.node_widget(node.id)
        assert widget._spinner is None and widget._pulse_timer is None
        assert node.accent == "primary"
        if index >= 20:
            above = nodes[index - 20]
            assert node.pos.y() > above.pos.y() + above.size.height(), index
        if index % 20:
            left = nodes[index - 1]
            assert node.pos.x() > left.pos.x() + left.size.width(), index
    assert page.status_label.text() == (
        f"已构建大图基准（{LARGE_GRAPH_NODE_COUNT} 节点 / "
        f"{LARGE_GRAPH_EDGE_COUNT} 边）"
    )
    page.node_search.setText("demo-large-node-998")
    page.find_button.click()
    assert page.canvas.selected_nodes() == ["demo-large-node-998"]
    assert page.canvas.rect().contains(page.canvas.node_widget("demo-large-node-998").geometry())

    page.restore_preset()
    app.processEvents()
    assert len(page.graph.nodes()) == 6
    assert len(page.graph.edges()) == 9
    assert page.status_label.text() == "已恢复示例图（6 节点 / 9 边）"
    page.close()
    print("[通过] 蓝图 Demo 提供 1000 节点 / 5000 连线大图基准")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
