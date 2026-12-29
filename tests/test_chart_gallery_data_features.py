# -*- coding: utf-8 -*-
"""图下的数据开关与真实系列、局部换数和独立程序保持一致。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.theme import T, ThemeManager
from demo.chart_lab.atlas.catalog import resolve
from demo.chart_lab.atlas.features.fields import activate, changes
from demo.chart_lab.atlas.features.registry import options
from demo.chart_lab.atlas.player import Player
from demo.chart_lab.atlas.readouts import compare_item
from demo.chart_lab.atlas.sources import source

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def edits(entry, values):
    fields = {k: field for k, (_, field) in options(entry).items()}
    out = {}
    for name, value in values.items():
        activate(fields, out, name, value)
        assert fields[name].active(out, fields)
    return changes(fields, out)


def draw(player):
    APP.processEvents()
    assert not player.widget.grab().isNull()
    return player.widget.series_renderers[0]


class Samples(unittest.TestCase):
    def example(self, name, values):
        player = Player(resolve(name))
        view = player.widget
        self.addCleanup(delete, view)
        view.resize(720, 396)
        view.show()
        player.configure(edits(player.entry, values))
        return player, draw(player)

    def replay(self, player):
        self.assertTrue(player.advance(local=True))
        self.assertTrue(player.advance())
        self.assertTrue(player.play(.124))
        self.assertTrue(player.reconnect())
        code = source(player.entry, edits=player.edits, frame=player.number, runnable=True)
        self.assertNotIn("demo.", code)
        scope = {"__name__": "example"}
        exec(code, scope)
        clone = scope["chart"]
        self.addCleanup(delete, clone)
        self.assertFalse(scope["advance"]())
        clone.resize(660, 364)
        clone.show()
        APP.processEvents()
        self.assertTrue(scope["advance"]())
        return clone.option()["series"][0]

    def test_series_inputs(self):
        p, layer = self.example("pie", {"series.0.emptyText": "暂停生产"})
        self.assertEqual(len(layer._hits), 0)
        self.assertTrue(all(item["value"] == 0 for item in self.replay(p)["data"]))
        p.configure({})
        self.assertTrue(draw(p)._hits)
        tint = T("color.danger")
        p, _ = self.example("funnel", {"@color_1": tint})
        self.assertEqual(self.replay(p)["data"][1]["color"], tint)
        self.assertEqual(p.widget.option()["series"][0]["data"][1]["color"], tint)

    def test_opening_and_subtotal(self):
        p, layer = self.example("waterfall", {"@subtotal": True, "@carry": True, "@balance": 86})
        self.assertEqual(layer._state[0], ("delta", 86., 70.))
        self.assertEqual(layer._state[3], ("subtotal", 58., 58.))
        self.assertEqual(layer._state[-1], ("total", 48., 48.))
        self.assertTrue(p.advance(local=True))
        self.assertNotEqual(draw(p)._state[-1][-1], 48.)
        self.assertEqual(self.replay(p)["opening"], 86)

    def test_spectrum_units(self):
        p, _ = self.example("spectrogram", {"@millis": True, "@kilo": True})
        s = p.widget.option()["series"][0]
        self.assertEqual((s["timeUnit"], s["frequencyUnit"]), ("ms", "kHz"))
        original = p.entry.source(0)["series"][0]["data"]
        np.testing.assert_allclose(s["data"]["t"], original["t"] * 1000)
        np.testing.assert_allclose(s["data"]["f"], original["f"] * .001)
        np.testing.assert_array_equal(s["data"]["values"], original["values"])
        self.assertEqual(self.replay(p)["data"]["t"][-1], 8000)

    def test_stations_and_timestamps(self):
        p, layer = self.example("windBarb", {"@unit": 2, "series.0.maxAge": 7})
        stations = [s for _, s in layer._hits]
        self.assertEqual(len(stations), 45)
        self.assertEqual(sum(int(s["stale"]) for s in stations), 21)
        self.assertEqual(compare_item(p, stations[11])[-2:], ["11 分钟前", "过期"])
        self.assertEqual(compare_item(p, stations[7])[-1], "有效")
        self.assertEqual(self.replay(p)["unit"], "km/h")

    def test_particle_lateness(self):
        p, layer = self.example("particleTrace", {"@delayed": True})
        self.assertEqual(len(layer.dropped), 52 * 5)
        p.configure(edits(p.entry, {"@split": True, "series.0.lateness": .24}))
        layer = draw(p)
        self.assertFalse(layer.dropped)
        self.assertEqual(len(layer.paths), 52)
        self.assertEqual({tuple(map(len, parts)) for parts in layer.paths.values()}, {(9, 12)})
        self.assertEqual(self.replay(p)["lateness"], .24)

    def test_computed_streamlines(self):
        p, layer = self.example("streamline", {"@seeds": 2, "series.0.maxSteps": 45})
        self.assertEqual([len(t[3]) for t in layer.paths], [46] * 8)
        stream = self.replay(p)
        self.assertEqual(stream["fieldRef"], p.widget.option()["series"][1]["name"])
        self.assertEqual(len(stream["seeds"]), 8)
        self.assertNotIn("data", stream)
        p.configure({})
        self.assertEqual(len(draw(p).paths), 12)

    def test_vector_and_tensor_probes(self):
        p, _ = self.example("vectorField", {"series.0.hitRadius": 1.})
        self.assertIsNone(p.widget.probe(.06, .03, series="流速"))
        p.configure(edits(p.entry, {"series.0.hitRadius": 45.}))
        draw(p)
        self.assertIsNotNone(p.widget.probe(.06, .03, series="流速"))
        p, _ = self.example("tensorField", {"@grid": True})
        a = p.widget.probe(.24, .1, series="主应力")
        p.configure(edits(p.entry, {"series.0.interpolation": 1}))
        draw(p)
        b = p.widget.probe(.24, .1, series="主应力")
        self.assertFalse(np.allclose(a["value"], b["value"]))
        self.assertEqual(self.replay(p)["interpolation"], "nearest")

    def test_node_focus(self):
        p, layer = self.example("tree", {"series.0.rootPath": 2, "series.0.selectedPath": 2})
        self.assertEqual(layer.current_path, ("root", "计算"))
        self.assertEqual(layer.active, ("root", "计算", "队列"))
        self.assertEqual(self.replay(p)["rootPath"], ["root", "计算"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
