# -*- coding: utf-8 -*-
"""图下选项通过视口事件验证。调节前后采集同一位置的读数与框选。"""

from itertools import islice
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.features.fields import activate, changes
from demo.chart_lab.atlas.player import Player
from demo.chart_lab.atlas.window import AtlasWindow
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive
from tests.test_chart_atlas_hover import candidates, leave, move
from tests.test_chart_gallery_features import APP, controls, flush


def _tip(player, fields, key, value, positions=None):
    raw = {}
    activate(fields, raw, key, value)
    player.configure(changes(fields, raw))
    flush()
    view = player.views[int(key.startswith("1."))]
    if player.entry.spatial:
        view._layout_children()
    else:
        view.anim.set_progress(1.)
        view._layout_all()
    if positions is None:
        positions = [pos for pos, _ in islice(candidates(view), 5)]
    results = []
    for pos in positions:
        move(view, pos)
        tip = view.tooltip
        results.append([(k, str(v)) for _, k, v in tip._lines] if tip.active else [])
        leave(view)
    return positions, results


def drag(view):
    view._layout_all()
    plot = view.primary_coord().plot
    a = (plot.topLeft() + QPointF(6., 3.)).toPoint()
    b = (plot.center() + QPointF(75., 72.)).toPoint()
    QTest.mousePress(view._viewport, Qt.LeftButton, pos=a)
    QTest.mouseMove(view._viewport, b)
    QTest.mouseRelease(view._viewport, Qt.LeftButton, pos=b)
    flush()


def pixels(view):
    QTest.qWait(55)
    image = view.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(image.constBits(), np.uint8).astype(np.int16)


def domain(view):
    return next((i._domain for i in view.components if i.option_key == "brush"), None)


def change(atlas, key, value):
    bar = atlas.features
    bar.focus_option(key, focus=False)
    widget = bar.cells[key].control
    if bar.fields[key].choices:
        widget.setCurrentIndex(value)
    else:
        widget.setValue(value)
    flush()


class Interactions(unittest.TestCase):
    def test_tooltip_format(self):
        count = 0
        with checked_callbacks():
            for entry in ENTRIES:
                fields = controls(entry)
                keys = [k for k in fields if k.endswith(("precision", "separator"))]
                if not keys:
                    continue
                player = Player(entry)
                view = player.widget
                try:
                    passive(view)
                    view.resize(686, 441)
                    view.show()
                    flush()
                    for key in keys:
                        with self.subTest(key=entry.key, field=key):
                            field = fields[key]
                            lo, hi = (1, len(field.choices)-1) if field.choices else field.bounds[:2]
                            positions, a = _tip(player, fields, key, lo)
                            _, b = _tip(player, fields, key, hi, positions)
                            self.assertTrue(any(x and y and x != y for x, y in zip(a, b)), (a, b))
                            count += 1
                finally:
                    dispose(view)
        self.assertGreaterEqual(count, 120)

    def test_restyle_selection(self):
        count = 0
        with checked_callbacks():
            for entry in ENTRIES:
                if not {"brush", "!brush"}.intersection(controls(entry)):
                    continue
                with self.subTest(chart=entry.key):
                    atlas = AtlasWindow(entry.key, embedded=True)
                    try:
                        passive(atlas)
                        atlas.resize(850, 620)
                        atlas.show()
                        flush()
                        self._reselect(atlas)
                        count += 1
                    finally:
                        dispose(atlas)
        self.assertGreaterEqual(count, 19)

    def _reselect(self, atlas):
        fields = atlas.features.fields
        view = atlas.player.widget
        samples = []
        view.selection_changed.connect(samples.append)
        if "!brush" in fields:
            change(atlas, "!brush", 1)
            self.assertIsNotNone(domain(view))
        opacity = "brush.outOfBrush.opacity"
        key, lo, hi = (opacity, 0., 1.) if opacity in fields else ("brush.outOfBrush", 2, 1)
        change(atlas, key, lo)
        drag(view)
        self.assertTrue(samples[-1]["items"])
        initial = samples[-1]["domain"]
        self.assertIsNotNone(initial)
        self.assertNotIn("!brush", atlas.player.edits)
        before = pixels(view)
        change(atlas, key, hi)
        self.assertEqual(initial, domain(view))
        self.assertGreater(np.count_nonzero(np.abs(before-pixels(view)) > 4), 30)
        atlas.preset.setCurrentIndex(2)
        atlas._display_changed({"tooltip": {"show": False}})
        self.assertEqual(initial, domain(view))
        peer = AtlasWindow(atlas.entry.key, embedded=True)
        try:
            passive(peer)
            peer.resize(810, 600)
            peer.show()
            flush()
            peer.copy_preview(atlas)
            self.assertEqual(initial, domain(peer.player.widget))
        finally:
            dispose(peer)
        if "brush" in fields:
            change(atlas, "brush", 0)
            change(atlas, "brush", 1)
        else:
            change(atlas, "!brush", 2)
            self.assertNotIn(domain(view), (None, initial))
            QTest.mouseClick(view._viewport, Qt.LeftButton, pos=view.primary_coord().plot.center().toPoint())
            change(atlas, key, lo)
        self.assertIsNone(domain(view))
        self.assertIsNone(atlas._brush_domain)


if __name__ == "__main__":
    unittest.main(verbosity=2)
