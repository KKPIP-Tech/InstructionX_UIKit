# -*- coding: utf-8 -*-
"""节点视觉工厂接入 NodeWidget 与 BlueprintCanvas 的回归测试。"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

from PySide6.QtWidgets import QApplication, QLabel, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.blueprint import (
    BlueprintCanvas,
    BlueprintGraph,
    GraphNodeVisualContribution,
    GraphNodeVisualRegistry,
    NodeRegistry,
    NodeWidget,
    register_node_type,
)
from InstructionX_UIKit.blueprint.scene_snapshot import build_scene_snapshot


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def _register_type(type_name: str, visual_id: str, owner: str) -> None:
    register_node_type(
        type_name,
        "视觉节点",
        "测试",
        owner=owner,
        visual_id=visual_id,
    )


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def factory_and_release() -> None:
        owner = "visual-widget-owner"
        type_name = "visual_widget_node"
        visual_id = "visual-widget.body"
        destroyed = []
        _register_type(type_name, visual_id, owner)
        registry = GraphNodeVisualRegistry()
        registry.register(
            GraphNodeVisualContribution(
                visual_id,
                type_name,
                "视觉体",
                owner=owner,
                factory=lambda node, parent: QLabel(
                    f"Demo 由宿主传入: {node.properties['text']}", parent
                ),
                enabled_when=lambda node: False,
                destroy=lambda visual: destroyed.append(visual.text()),
            )
        )
        node = NodeRegistry.instance().create(type_name, owner=owner)
        node.properties["text"] = "sample"
        host = QWidget()
        widget = NodeWidget(
            node,
            host,
            owner=owner,
            visual_registry=registry,
        )
        assert widget._body is not None
        assert widget._visual_widget is not None
        assert isinstance(widget._visual_widget, QLabel)
        assert widget._visual_widget.text() == "Demo 由宿主传入: sample"
        assert widget._body.isEnabled() is False
        assert widget.release_visual() is True
        assert destroyed == ["Demo 由宿主传入: sample"]
        assert widget.release_visual() is False
        widget.deleteLater()
        host.deleteLater()
        app.processEvents()

    def visibility_and_failure_fallback() -> None:
        owner = "visual-widget-fallback-owner"
        hidden_type = "visual_hidden_node"
        broken_type = "visual_broken_node"
        hidden_id = "visual-hidden.body"
        broken_id = "visual-broken.body"
        _register_type(hidden_type, hidden_id, owner)
        _register_type(broken_type, broken_id, owner)
        registry = GraphNodeVisualRegistry()
        registry.register(
            GraphNodeVisualContribution(
                hidden_id,
                hidden_type,
                "隐藏视觉",
                owner=owner,
                factory=lambda node, parent: QLabel("hidden", parent),
                visible_when=lambda node: False,
            )
        )

        def broken_factory(node, parent):
            raise RuntimeError("demo visual failure")

        registry.register(
            GraphNodeVisualContribution(
                broken_id,
                broken_type,
                "失败视觉",
                owner=owner,
                factory=broken_factory,
            )
        )
        hidden = NodeRegistry.instance().create(hidden_type, owner=owner)
        hidden.properties["value"] = "hidden fallback"
        broken = NodeRegistry.instance().create(broken_type, owner=owner)
        broken.properties["value"] = "broken fallback"
        host = QWidget()
        hidden_widget = NodeWidget(
            hidden, host, owner=owner, visual_registry=registry
        )
        # 只捕获预期的工厂异常，其他警告或回调异常仍须暴露。
        with TestCase().assertLogs(NodeWidget.__module__, level="WARNING") as captured:
            broken_widget = NodeWidget(
                broken, host, owner=owner, visual_registry=registry
            )
        assert len(captured.records) == 1
        warning = captured.records[0]
        assert broken_id in warning.getMessage() and warning.levelname == "WARNING"
        assert warning.exc_info and warning.exc_info[0] is RuntimeError
        assert str(warning.exc_info[1]) == "demo visual failure"
        assert hidden_widget._body is None
        assert broken_widget._body is None
        assert hidden_widget._visual_widget is None
        assert broken_widget._visual_widget is None
        hidden_widget.deleteLater()
        broken_widget.deleteLater()
        host.deleteLater()
        app.processEvents()

    def canvas_passes_registry() -> None:
        owner = "visual-canvas-owner"
        type_name = "visual_canvas_node"
        visual_id = "visual-canvas.body"
        _register_type(type_name, visual_id, owner)
        registry = GraphNodeVisualRegistry()
        destroyed = []
        registry.register(
            GraphNodeVisualContribution(
                visual_id,
                type_name,
                "画布视觉",
                owner=owner,
                factory=lambda node, parent: QLabel("canvas visual", parent),
                destroy=lambda visual: destroyed.append(visual.text()),
            )
        )
        graph = BlueprintGraph()
        canvas = BlueprintCanvas(
            graph, owner=owner, visual_registry=registry
        )
        canvas.resize(480, 320)
        canvas.show()
        node = NodeRegistry.instance().create(type_name, owner=owner)
        graph.add_node(node)
        app.processEvents()
        widget = canvas.node_widget(node.id)
        assert widget is not None
        assert isinstance(widget._visual_widget, QLabel)
        assert widget._visual_widget.text() == "canvas visual"
        snapshot = build_scene_snapshot(canvas, 1.0)
        assert snapshot.image.width() == canvas.width()
        assert snapshot.image.height() == canvas.height()
        assert not snapshot.image.isNull()
        canvas.close()
        assert destroyed == ["canvas visual"]
        canvas.deleteLater()
        app.processEvents()

    def lifetime() -> None:
        from PySide6.QtCore import QEvent
        from shiboken6 import isValid
        owner, type_name, visual_id = "life", "preview_test", "life.card"
        _register_type(type_name, visual_id, owner)
        destroyed = []
        registry = GraphNodeVisualRegistry()

        def register(name):
            registry.register(GraphNodeVisualContribution(
                visual_id, type_name, "预览", owner=owner,
                factory=lambda n, p: QLabel(name, p),
                destroy=lambda obj: destroyed.append((name, obj.text())),
                enabled_when=lambda n: n.status != "error",
                visible_when=lambda n: n.properties.get("visible", True)))

        host = QWidget()
        canvas = BlueprintCanvas(BlueprintGraph(), host, owner=owner, visual_registry=registry)
        node = NodeRegistry.instance().create(type_name, owner=owner)
        canvas.graph.add_node(node)
        widget = canvas.node_widget(node.id)
        assert widget._body is None
        host.show()
        app.processEvents()
        register("一")
        first = widget._visual_widget
        node.set_status("error")
        assert not widget._body.isEnabled() and widget._visual_widget is first
        node.set_properties({"visible": False})
        assert widget._body is None and destroyed == [("一", "一")]
        node.set_properties({"visible": True})
        assert widget._visual_widget is not first
        assert registry.clear_owner(owner) == (visual_id,)
        assert registry.clear_owner(owner) == ()
        assert destroyed == [("一", "一")] * 2 and widget._body is None
        register("二")
        assert widget._visual_widget.text() == "二"
        canvas.close()
        assert len(destroyed) == 3
        node.set_status("idle")
        assert widget._visual_widget is None
        canvas.show()
        app.processEvents()
        assert widget._visual_widget.text() == "二"
        canvas.graph.remove_node(node.id)
        assert len(destroyed) == 4
        assert canvas.graph.undo()
        restored = canvas.node_widget(node.id)
        assert restored._visual_widget.text() == "二"
        host.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert not isValid(restored) and not isValid(first)
        assert destroyed == [("一", "一")] * 2 + [("二", "二")] * 3, destroyed
        registry.clear_owner(owner)
        assert len(destroyed) == 5

    check("视觉 QWidget 工厂、启用状态和释放", factory_and_release)
    check("动态注册、条件变化、清理、重开、撤销及宿主销毁各释放一次", lifetime)
    check("隐藏、异常与 properties 回退", visibility_and_failure_fallback)
    check("BlueprintCanvas 传递视觉注册表", canvas_passes_registry)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
