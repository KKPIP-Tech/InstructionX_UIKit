# -*- coding: utf-8 -*-
"""蓝图批量删除的穷举检查。用有序文档和端点集合独立核对撤销、索引与序列化。"""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from PySide6.QtCore import QCoreApplication
from InstructionX_UIKit.blueprint.model import BlueprintGraph, BlueprintNode
from tests.perf.qt_window_check import checked_callbacks

APP = QCoreApplication.instance() or QCoreApplication([])
NODES = "ABCD"
EDGES = ("AB", "AC", "BD", "CD")


def original():
    graph = BlueprintGraph()
    for key in NODES:
        node = BlueprintNode("block", "步骤" + key, node_id=key)
        node.add_input("in", multi=key == "D")
        node.add_output("out")
        graph.add_node(node)
    graph.create_group(["C", "A"], group_id="left")
    graph.create_group(["B", "D"], group_id="right")
    doc = graph.to_dict()
    # 用固定的边标识和端点，不从图的反向索引计算期望。
    doc["edges"] = [dict(id=key, from_node=key[0], from_pin="out", to_node=key[1], to_pin="in")
                    for key in EDGES]
    return doc


def without(document, nodes, edges):
    result = deepcopy(document)
    result["nodes"] = [n for n in result["nodes"] if n["id"] not in nodes]
    result["edges"] = [e for e in result["edges"] if e["id"] not in edges
                       and not nodes.intersection((e["from_node"], e["to_node"]))]
    for group in result["groups"]:
        group["node_ids"] = [key for key in group["node_ids"] if key not in nodes]
    return result


class GraphContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.start = original()

    def check_graph(self, graph, doc):
        self.assertEqual(graph.to_dict(), doc)
        self.assertEqual([e.id for e in graph.edges()], [e["id"] for e in doc["edges"]])
        for key in NODES:
            incident = [e["id"] for e in doc["edges"] if key in (e["from_node"], e["to_node"])]
            self.assertCountEqual([edge.id for edge in graph.edges_of(key)], incident)
            groups = [g["id"] for g in doc["groups"] if key in g["node_ids"]]
            group = graph.group_for_node(key)
            self.assertEqual([group.id] if group else [], groups)

    def test_remove_subsets(self):
        """四节点四条边的每种混选，附带重复和未知标识，只允许产生一步历史。"""
        for mask in range(1 << (len(NODES) + len(EDGES))):
            nodes = [n for i, n in enumerate(NODES) if mask & (1 << i)]
            edges = [e for i, e in enumerate(EDGES, len(NODES)) if mask & (1 << i)]
            with self.subTest(nodes=nodes, edges=edges):
                self.exercise(nodes, edges)

    def exercise(self, nodes, edges):
        graph = BlueprintGraph.from_dict(deepcopy(self.start))
        self.check_graph(graph, self.start)
        after = without(self.start, set(nodes), set(edges))
        node_events, edge_events, history = [], [], []
        graph.node_removed.connect(node_events.append)
        graph.edge_removed.connect(edge_events.append)
        graph.history_changed.connect(lambda undo, redo: history.append((undo, redo)))
        revision = graph.revision
        changed = graph.remove_items(node_ids=[*reversed(nodes), "?", *nodes],
                                     edge_ids=[*edges, "?", *edges])
        self.assertEqual(changed, bool(nodes or edges))
        self.check_graph(graph, after)
        self.assertCountEqual(node_events, nodes)
        self.assertCountEqual(edge_events, set(EDGES) - {e["id"] for e in after["edges"]})
        if not changed:
            self.assertEqual(graph.revision, revision)
            self.assertEqual(history, [])
            return
        self.assertGreater(graph.revision, revision)
        self.assertEqual(history, [(True, False)])
        # 即使一个组的所有成员都被移除，保存后也应能原样打开。
        saved = json.loads(json.dumps(graph.to_dict()))
        restored = BlueprintGraph.from_dict(saved)
        self.check_graph(restored, after)
        self.assertFalse(restored.can_undo() or restored.can_redo())
        self.assertTrue(graph.undo())
        self.assertFalse(graph.can_undo())
        self.check_graph(graph, self.start)
        revision = graph.revision
        self.assertFalse(graph.remove_items(node_ids="?", edge_ids="?"))
        self.assertEqual(graph.revision, revision)
        self.assertTrue(graph.redo())
        self.check_graph(graph, after)
        self.assertEqual(history, [(True, False), (False, True), (True, False)])

    def test_reconnect_displace_then_delete(self):
        """把 B→D 改到单输入 C，会替换 A→C，检验两步历史与关联边同步。"""
        graph = BlueprintGraph.from_dict(deepcopy(self.start))
        edge = graph.edge("BD")
        self.assertIs(graph.reconnect_edge("BD", to_node="C"), edge)
        changed = without(self.start, set(), {"AC"})
        changed["edges"][1]["to_node"] = "C"
        self.check_graph(graph, changed)
        self.assertTrue(graph.remove_node("C"))
        after = without(changed, {"C"}, set())
        self.check_graph(graph, after)
        for action, expected in ((graph.undo, changed), (graph.undo, self.start),
                                 (graph.redo, changed), (graph.redo, after)):
            self.assertTrue(action())
            self.check_graph(graph, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
