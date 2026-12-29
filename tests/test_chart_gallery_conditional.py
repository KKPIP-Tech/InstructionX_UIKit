# -*- coding: utf-8 -*-
"""图下选项的触发条件。用下钻、拖动、框选和命中结果验证静态画面不能说明的变化。"""

from contextlib import contextmanager
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtTest import QTest

from demo.chart_lab.atlas.player import Player
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive
from tests.test_chart_atlas_hover import candidates, leave, move
from tests.test_chart_gallery_data_features import edits
from tests.test_chart_gallery_features import controls, flush


@contextmanager
def preview(key, width=710, height=402):
    with checked_callbacks():
        player = Player(key)
        view = player.widget
        try:
            passive(view)
            view.resize(width, height)
            view.show()
            flush()
            yield player
        finally:
            dispose(view)


def configure(player, values):
    player.configure(edits(player.entry, values))
    flush()
    view = player.widget
    if player.entry.spatial:
        view._layout_children()
        return view
    view.anim.set_progress(1.)
    view._layout_all()
    return view.series_renderers[0]


def click_parent(view):
    # 命中按真实点击的整像素位置复查，防止拿子节点或边界做下钻断言。
    for point, _ in candidates(view):
        pos = point.toPoint()
        hit = view.item_at(pos)
        if hit and len(hit.get("path", [])) == 1 and hit.get("hasChildren", True):
            QTest.mouseClick(view._viewport, Qt.LeftButton, pos=pos)
            flush()
            view._layout_all()
            return
    raise AssertionError("没有可下钻的父节点")


class Gestures(unittest.TestCase):
    def test_drill_and_breadcrumb(self):
        for key in ("treemap", "sunburst", "icicle", "flame"):
            with self.subTest(chart=key), preview(key) as player:
                for allowed in (False, True):
                    settings = {"series.0.drillDown": allowed}
                    if key == "icicle":
                        settings["series.0.breadcrumb.rootLabel"] = "顶部"
                    layer = configure(player, settings)
                    click_parent(player.widget)
                    self.assertEqual(bool(layer.current_path), allowed)
                if key == "icicle":
                    self.assertEqual(layer._hits[0][1]["label"], "顶部")
                if key == "treemap":
                    self.assertEqual(layer._hits[0][1]["kind"], "breadcrumb")
                    layer = configure(player, {"series.0.breadcrumb.show": False})
                    if not layer.current_path:
                        click_parent(player.widget)
                    self.assertTrue(layer.current_path)
                    self.assertFalse(any(hit["kind"] == "breadcrumb" for _, hit in layer._hits))

    def test_drag_handles(self):
        for key, field in (("graph", "draggable"), ("parallel", "reorder"),
                           ("parallel", "filterable"), ("dendrogram", "draggable")):
            with self.subTest(chart=key, field=field), preview(key) as player:
                for allowed in (False, True):
                    layer = configure(player, {"series.0."+field: allowed})
                    if key == "graph":
                        pos = next(p for p, h in candidates(player.widget) if h.get("kind") == "node")
                    elif key == "parallel":
                        axis = layer._axes[0]
                        pos = (axis["head"].center() if field == "reorder"
                               else QPointF(axis["x"], layer._area.center().y()))
                    else:
                        pos = QPointF(layer._cut_x, layer._plot.center().y())
                    self.assertEqual(layer.begin_drag(pos), allowed)
                if key == "dendrogram":
                    previous = layer.threshold
                    layer.drag_item(pos+QPointF(39., 0.))
                    self.assertNotEqual(layer.threshold, previous)
                elif key == "parallel":
                    previous = layer.order, dict(layer.filters)
                    layer.end_drag(pos+QPointF(310., 60.))
                    self.assertNotEqual((layer.order, layer.filters), previous)
                else:
                    previous = dict(layer._positions)
                    end = pos+QPointF(32., 13.)
                    layer.drag_item(end)
                    layer.end_drag(end)
                    self.assertNotEqual(layer._positions, previous)

    def test_brush_through(self):
        for key in ("scatter3D", "bubble3D"):
            with self.subTest(chart=key), preview(key) as player:
                events = []
                player.widget.selection_changed.connect(events.append)
                for enabled, through in ((False, False), (True, False), (True, True)):
                    view = configure(player, {"brush3D.through": True} if through else {"brush3D.enabled": enabled})
                    view.camera.align("+Z", flip=False)
                    flush()
                    rect = view.projection().plot.adjusted(3, 3, -3, -3)
                    start = rect.topLeft().toPoint()
                    end = rect.bottomRight().toPoint()
                    events.clear()
                    QTest.mousePress(view, Qt.LeftButton, Qt.AltModifier, start)
                    self.assertEqual(bool(view._marquee), enabled)
                    QTest.mouseRelease(view, Qt.LeftButton, Qt.AltModifier, end)
                    if enabled:
                        self.assertEqual(events[-1]["through"], through)
                        picked = view.points_in_rect(QRectF(QPointF(start), QPointF(end)), through=through)
                        self.assertTrue(picked)
                        self.assertEqual([s["id"] for s in events[-1]["items"]], [s["id"] for s in picked])
                    else:
                        self.assertFalse(any(event.get("kind") == "brush3D" for event in events))

    def test_adjacent(self):
        for key in ("graph", "sankey"):
            with self.subTest(chart=key), preview(key) as player:
                k = "series.0.inactiveOpacity"
                opacity = []
                for alpha in controls(player.entry)[k].bounds[:2]:
                    layer = configure(player, {k: alpha})
                    view = player.widget
                    pos = next(p for p, h in candidates(view) if h.get("kind") == "node")
                    move(view, pos)
                    focus, _ = layer._focus()
                    self.assertTrue(focus)
                    other = next(i for i in range(len(layer.nodes)) if i not in focus)
                    opacity.append(layer._tone(other, focus).alpha())
                    leave(view)
                self.assertLess(*opacity)
        with preview("network3D") as player:
            for enabled in (False, True):
                view = configure(player, {"series.0.highlightAdjacent": enabled})
                point = next(p.toPoint() for p, hit in candidates(view) if hit.get("role") == "node"
                             and (view.item_at(p.toPoint()) or {}).get("role") == "node")
                QTest.mouseClick(view, Qt.LeftButton, pos=point)
                flush()
                self.assertEqual(view.selected_item()["role"], "node")
                obj = view._objects[0]
                changed = any(np.any(b.colors[:, 3] != base[:, 3])
                              for b, base in zip(obj.batches, obj.meta["baseColors"], strict=True))
                self.assertEqual(changed, enabled)


if __name__ == "__main__":
    unittest.main(verbosity=2)
