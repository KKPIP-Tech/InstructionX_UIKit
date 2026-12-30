# -*- coding: utf-8 -*-
"""混合选择的蓝图删除、重复删除、分支撤销与重载。额外按文档核实反向索引。"""

import json

from tests.formal.protocol import Scenario
from tests.test_invariant_blueprint import BlueprintGraph, EDGES, NODES, original

IDS = dict(enumerate((*NODES, *EDGES), 1))
NUMBERS = {name: ident for ident, name in IDS.items()}


def samples():
    yield Scenario("批量删除成员并包含一条关联边", [[0], [1, 3, 1, 3, 6, 9], [2], [3], [4], [2]])
    yield Scenario("未知选择不打断重做", [[0], [1, 2, 6], [2], [1, 9], [1], [3]])
    yield Scenario("撤销后切换删除范围", [[0], [1, 7], [1, 4], [2], [1, 3, 8], [3], [2], [2]])
    yield Scenario("只删除边，空组在重新加载后仍保留", [[0], [1, 5, 6, 7, 8], [1, 1, 3], [4], [1, 2, 4]])
    yield Scenario("删除全部再依次还原", [[0], [1, 4], [1, 3], [1, 1], [1, 2], [1, 2], [2], [2], [2], [2]])


def snapshot(graph, changed):
    doc = graph.to_dict()
    nodes = [item["id"] for item in doc["nodes"]]
    edges = [item["id"] for item in doc["edges"]]
    assert [node.id for node in graph.nodes()] == nodes
    assert [edge.id for edge in graph.edges()] == edges
    groups = doc["groups"]
    assert [group["id"] for group in groups] == ["left", "right"]
    for edge in doc["edges"]:
        src, dst = edge["from_node"], edge["to_node"]
        assert src in nodes and dst in nodes and src + dst == edge["id"]
    for key in NODES:
        assert sorted(e.id for e in graph.edges_of(key)) == sorted(e for e in edges if key in e)
        group = graph.group_for_node(key)
        membership = [g["id"] for g in groups if key in g["node_ids"]]
        assert membership == ([group.id] if group else [])
    row = [int(changed), int(graph.can_undo()), int(graph.can_redo())]
    for section in (nodes, edges, *(g["node_ids"] for g in groups)):
        row.extend(NUMBERS[k] for k in section)
        row.append(0)
    return row


def observe(events):
    assert events[0] == [0]
    graph = BlueprintGraph.from_dict(original())
    result = [snapshot(graph, False)]
    for row in events[1:]:
        before = graph.to_dict()
        match row:
            case [1, *ids]:
                nodes = [IDS.get(k, "?") for k in ids if k not in range(5, 9)]
                edges = [IDS.get(k, "?") for k in ids if k not in range(1, 5)]
                changed = graph.remove_items(node_ids=nodes, edge_ids=edges)
            case [2]:
                changed = graph.undo()
            case [3]:
                changed = graph.redo()
            case [4]:
                graph = BlueprintGraph.from_dict(json.loads(json.dumps(before)))
                changed = False
            case _:
                raise ValueError(f"未知蓝图操作 {row}")
        assert changed == (before != graph.to_dict())
        result.append(snapshot(graph, changed))
    return result


def violation(observed):
    for row in observed:
        entries = row[3:]
        assert entries.count(0) == 4
        members = entries[:entries.index(0)]
        assert set(members) == {i for i in entries[entries.index(0)+1:] if i in range(1, 5)}
    return ""
