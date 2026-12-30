# -*- coding: utf-8 -*-
"""逐图声明、父子联动、宿主数据、示例脚本和回放。离线执行，不使用交接包。"""

from inspect import signature
import numpy as np
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QEvent
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from shiboken6 import delete

from InstructionX_UIKit.theme import T, ThemeManager
from demo.chart_lab.atlas.browse import search, matching_field
from demo.chart_lab.atlas.catalog import ENTRIES, resolve
from demo.chart_lab.atlas.features.registry import options
from demo.chart_lab.atlas.features.panel import FeatureBar
from demo.chart_lab.atlas.features.fields import activate, changes, paths
from demo.chart_lab.atlas.features import program
from demo.chart_lab.atlas.player import Player
from demo.chart_lab.atlas.sources import source
from demo.chart_lab.atlas.window import AtlasWindow

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def flush():
    APP.processEvents()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)
    APP.processEvents()


def alternative(f):
    if f.limit:
        return "示例"[:f.limit]
    if f.token:
        return T("color.success" if T(f.token) == T("color.danger") else "color.danger")
    if f.choices:
        return len(f.choices)-1
    if f.bounds:
        return f.bounds[0] if f.bounds[1] == f.initial() else f.bounds[1]
    return not f.default


def controls(e):
    return {k: f for k, (_, f) in options(e).items()}


class FeatureContracts(unittest.TestCase):
    def test_entry_options(self):
        self.assertEqual(len(ENTRIES), 120)
        for entry in ENTRIES:
            with self.subTest(entry=entry.key):
                fields = controls(entry)
                self.assertGreaterEqual(len(fields), 4)
                self.assertEqual(len(fields), len(set((g, f.title) for g, f in options(entry).values())))
                self.assertEqual(changes(fields, {}), {})
                self.assertTrue(all(len(f.title) > 0 for f in fields.values()))
                for key, f in fields.items():
                    self.assertTrue(paths(f), key)
                    self.assertTrue(f.accepts(f.initial()), key)
                    if f.token:
                        self.assertTrue(QColor(T(f.token)).isValid(), key)
                    if f.bounds:
                        self.assertGreater(f.bounds[2], 0)
                    for parent, *allowed in f.requires:
                        self.assertIn(parent, fields)
                        self.assertTrue(allowed and all(fields[parent].accepts(raw) for raw in allowed))
                    for raw in range(1, len(f.choices)) if f.choices else (alternative(f),):
                        self.assertNotEqual(raw, f.initial())
                        values = {}
                        activate(fields, values, key, raw)
                        self.assertTrue(f.active(values, fields))
                        edits = changes(fields, values)
                        self.assertTrue(edits, (entry.key, key))
                        args = program.inputs(entry, edits)
                        signature(entry.source).bind(0, **args)
                        self.assertTrue(f.describe(raw))
                with self.assertRaises(ValueError):
                    changes(fields, {"非法路径": 1})

    def test_all_control_signals(self):
        # 只挂载特性栏。实际图表与独立代码另测，避免为每一项重复绘制整个视口。
        parent = QWidget()
        self.addCleanup(delete, parent)
        parent.setAttribute(Qt.WA_ShowWithoutActivating)
        parent.resize(820, 86)
        bar = FeatureBar(parent)
        bar.resize(parent.width(), bar.sizeHint().height())
        parent.show()
        emitted = []
        bar.changed.connect(emitted.append)
        for entry in ENTRIES:
            bar.bind(options(entry))
            fields = controls(entry)
            for key, field in fields.items():
                with self.subTest(key=entry.key, path=key):
                    bar.focus_option(key, focus=False)
                    flush()
                    editor = bar.cells[key].control
                    self.assertTrue(editor.isVisible() and editor.isEnabled())
                    raw = alternative(field)
                    if field.token:
                        raw = QColor(raw).name()
                    expected = {}
                    activate(fields, expected, key, raw)
                    emitted.clear()
                    if field.choices:
                        editor.setCurrentIndex(raw)
                    elif field.bounds:
                        editor.setValue(raw)
                    elif field.token:
                        editor.set_color(raw)
                    elif field.limit:
                        editor.setText(raw)
                        editor.editingFinished.emit()
                    else:
                        editor.click()
                    self.assertEqual(bar.values, expected)
                    self.assertEqual(emitted, [changes(fields, expected)])
                    bar.restore_all()
                    self.assertFalse(bar.values)
                    self.assertEqual(emitted[-1], {})
                    if field.token:
                        self.assertEqual(editor.color(), QColor(T(field.token)))
                    elif field.choices:
                        self.assertEqual(editor.currentIndex(), field.initial())
                    elif field.bounds:
                        self.assertEqual(editor.value(), field.initial())
                    elif field.limit:
                        self.assertEqual(editor.text(), field.initial())
                    else:
                        self.assertEqual(editor.isChecked(), field.initial())

    def test_assembled_options(self):
        # 每图覆盖一个多项组合。让脚本独立重建数据，避免同一可变对象让比较失去意义。
        for entry in ENTRIES:
            with self.subTest(entry=entry.key):
                fields = controls(entry)
                values = {}
                for k, f in fields.items():
                    activate(fields, values, k, alternative(f))
                edits = changes(fields, values)
                self.assertTrue(edits)
                p = Player(entry)
                ns = {}
                try:
                    p.configure(edits)
                    snippet = source(entry, edits=edits)
                    self.assertNotIn("demo.", snippet)
                    exec(compile(snippet, entry.key, "exec"), ns)
                    self.match(p.config, ns["option"])
                    self.assertTrue(p.advance(local=True))
                    self.assertTrue(p.advance())
                    self.assertTrue(p.play(1 / 60))
                    self.assertTrue(p.reconnect())
                    p.configure({})
                    self.assertFalse(p.edits)
                    self.assertTrue(p.advance())
                finally:
                    delete(p.widget)
                    if "chart" in ns:
                        delete(ns["chart"])
                    flush()

    def match(self, a, b):
        if isinstance(a, dict):
            for k, v in a.items():
                if k not in ("camera", "viewNavigator"):
                    self.assertIn(k, b)
                    self.match(v, b[k])
        elif isinstance(a, (tuple, list)):
            self.assertEqual(len(a), len(b))
            for x, y in zip(a, b, strict=True):
                self.match(x, y)
        elif isinstance(a, np.ndarray):
            np.testing.assert_equal(a, b)
        elif isinstance(a, float) and np.isnan(a):
            self.assertTrue(np.isnan(b))
        else:
            self.assertEqual(a, b)

    def test_invalid_values(self):
        fields = controls(resolve("line"))
        for key, raw in (("$points", -1), ("$points", True), ("$points", 100),
                         ("series.1.lineStyle.width", -1), ("series.1.lineStyle.width", float("nan")),
                         ("series.1.color", "不可用颜色"), ("series.0.smooth", 1)):
            with self.assertRaises(ValueError):
                changes(fields, {key: raw})

    def test_search(self):
        for query, name, path in (("折线图 端点", "line", "$points"), ("showSymbol", "line", "$points"),
                                  ("3D symbolSize 2", "scatter3D", "series.*.symbolSize"),
                                  ("line 仅首尾", "line", "$points"),
                                  ("pie labelLine.length", "pie", "series.0.labelLine.length"),
                                  ("bar stack", "bar", "@layout"), ("terrain3D exaggeration", "terrain3D", "@factor"),
                                  ("smith frequencyUnit", "smith", "@unit"), ("nyquist arrowInterval", "nyquist", "@interval"),
                                  ("histogram binMode", "histogram", "@mode"), ("line show_symbol", "line", "$points")):
            result = search(query)
            self.assertEqual(result[0].key, name)
            self.assertEqual(matching_field(result[0], query), path)

    def test_single_path_and_optional_samples(self):
        for name, edits in (("streamline3D", {"@count": 1}), ("streamtube3D", {"@count": 1}),
                            ("uncertainty3D", {"@samples": False})):
            p = Player(name)
            try:
                p.configure(edits)
                self.assertTrue(p.advance(local=True))
                self.assertTrue(p.reconnect())
                self.assertTrue(p.advance(local=True))
            finally:
                delete(p.widget)


if __name__ == "__main__":
    unittest.main(verbosity=2)
