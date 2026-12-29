# -*- coding: utf-8 -*-
"""逐图检查特性面板与代码、独立窗口及主从视口的同步。"""

from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QEvent, QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete, isValid

from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.details import DETAILS
from demo.chart_lab.atlas.features.registry import options
from demo.chart_lab.atlas.readouts import group_selection
from demo.chart_lab.atlas.variants import VARIANTS, variant
from demo.chart_lab.atlas.window import AtlasWindow
from tests.perf.qt_window_check import checked_callbacks
from tests.test_chart_atlas_hover import candidates


APP = QApplication.instance() or QApplication([])


def flush():
    APP.processEvents()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)
    APP.processEvents()


def close(window):
    if isValid(window):
        window.close()
        flush()
        if isValid(window):
            delete(window)


class FeatureControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ThemeManager.instance().apply(APP)

    def setUp(self):
        self.enterContext(checked_callbacks())
        self.a = self.preview()
        self.bar = self.a.features

    def preview(self):
        window = AtlasWindow("line")
        self.addCleanup(close, window)
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        window.resize(1140, 755)
        window.show()
        flush()
        return window

    def control(self, key):
        self.bar.focus_option(key)
        flush()
        cell = self.bar.cells[key]
        self.assertTrue(cell.control.isVisible())
        self.assertEqual(cell.control.accessibleName(), cell.field.title)
        return cell.control

    def test_browse_and_reset(self):
        b = self.bar
        self.assertGreater(len(b.pages), 1)
        QTest.mouseClick(b.next, Qt.LeftButton)
        self.assertEqual(b.selector.currentIndex(), 1)
        QTest.mouseClick(b.browse, Qt.LeftButton)
        QTest.qWait(230)
        pop = b.index
        self.assertEqual(pop.items.count(), len(b.fields))
        pop.search.setText("首尾")
        QTest.keyClick(pop.search, Qt.Key_Return)
        flush()
        self.assertIn("$points", b.cells)
        b.cells["$points"].control.setCurrentIndex(1)
        self.assertEqual([m["dataIndex"] for m in self.a.player.edits["series.1.markPoint.data"]], [0, 96])
        self.control("series.1.symbol").setCurrentIndex(1)
        self.assertEqual(b.values["$points"], 2)
        layer = self.a.player.widget.option()["series"][1]
        self.assertTrue(layer["showSymbol"])
        self.assertEqual(layer["symbol"], "diamond")
        self.assertNotIn("markPoint", layer)
        b.browse.click()
        QTest.qWait(220)
        pop.modified.click()
        self.assertEqual(pop.items.count(), 2)
        pop.search.setText("series.1.symbol")
        self.assertEqual(pop.items.count(), 1)
        pop.clear.click()
        self.assertEqual(b.values, {"$points": 2})
        pop.reset_all.click()
        self.assertFalse(self.a.player.edits)
        self.assertFalse(b.values)
        self.assertFalse(self.a.player.widget.option()["series"][1]["showSymbol"])
        pop.hide()

    def test_scope_theme_and_code(self):
        a = self.a
        a.step.click()
        a.rate.setCurrentIndex(1)
        self.control("series.1.smooth").setValue(.8)
        self.assertEqual(a.features.values["$series.1.curve"], 1)
        self.control("$series.1.curve").setCurrentIndex(3)
        self.control("$points").setCurrentIndex(1)
        self.control("@gradient").setCurrentIndex(2)
        self.assertEqual(a.features.values["$area"], 1)
        self.assertNotIn("series.1.smooth", a.player.edits)
        self.assertEqual(a.player.edits["series.1.step"], "middle")
        self.assertEqual(a.player.sequence, 1)
        original = a.player.widget
        self.addCleanup(ThemeManager.instance().set_mode, "light")
        for mode in ("dark", "light"):
            ThemeManager.instance().set_mode(mode)
            flush()
            self.assertIs(a.player.widget, original)
            for index in (1, 2):
                a.tab.set_current(index, False)
                self.assertNotIn("from demo", a._code)
                ns = {"__name__": "example"}
                exec(a._code, ns)
                try:
                    layer = ns["chart"].option()["series"][1]
                    self.assertEqual(layer["areaStyle"], original.option()["series"][1]["areaStyle"])
                    self.assertEqual(layer["step"], "middle")
                    self.assertEqual([m["dataIndex"] for m in layer["markPoint"]["data"]], [0, 96])
                finally:
                    close(ns["chart"])
            a.tab.set_current(0, False)
        a.patch.click()
        a.rejoin.click()
        self.assertEqual(a.player.generation, 2)
        self.assertEqual(original.option()["series"][1]["step"], "middle")
        a.select("surface3D")
        self.assertFalse(a.features.values)
        initial = a.player.widget.camera.snapshot()
        a.plane.setCurrentIndex(1)
        self.control("series.0.interval").setValue(7)
        self.assertEqual(a.plane.currentIndex(), 1)
        a.plane.setCurrentIndex(0)
        pose = a.player.widget.camera.pose
        self.assertEqual((pose.yaw, pose.tilt), (initial["yaw"], initial["tilt"]))


    def test_live_time_and_period(self):
        a = self.a
        a.select("timeline")
        def period(w):
            return next(c for c in w.components if c.option_key == "timeline")
        period(a.player.widget).goto(3)
        self.assertTrue(a.player.play(.37))
        a.tab.set_current(2, False)
        ns = {"__name__": "example"}
        exec(a._code, ns)
        chart = ns["chart"]
        try:
            self.assertEqual(period(chart).current, 3)
            self.assertEqual(ns["phase"], a.player.number)
            self.assertIs(type(ns["number"]), int)
            chart.setAttribute(Qt.WA_ShowWithoutActivating)
            chart.show()
            flush()
            self.assertTrue(ns["advance"]())
        finally:
            close(chart)
        a.tab.set_current(0, False)
        a.patch.click()
        a.tab.set_current(1, False)
        self.assertIn("不回放局部修订", a.explain.text())
        a.tab.set_current(0, False)
        a.step.click()
        a.tab.set_current(1, False)
        self.assertNotIn("局部修订", a.explain.text())

    def test_embedded_shortcuts(self):
        a = AtlasWindow("line", embedded=True)
        self.addCleanup(close, a)
        a.setAttribute(Qt.WA_ShowWithoutActivating)
        a.resize(770, 620)
        a.show()
        flush()
        self.assertTrue(a.variant.isVisible())
        self.assertGreaterEqual(a.variant.count(), 6)
        for i in (1, 2, 3, 4, 5, 0):
            with self.subTest(style=a.variant.itemText(i)):
                a.variant.setCurrentIndex(i)
                flush()
                layer = a.player.widget.option()["series"][1]
                self.assertEqual(bool(layer.get("smooth")), i == 3)
                self.assertEqual(bool(layer.get("step")), i == 4)
                self.assertEqual(bool(layer.get("showSymbol")), i == 1)
                self.assertEqual(bool(layer.get("endLabel", {}).get("show")), i == 5)
                self.assertEqual(bool(layer.get("markPoint", {}).get("data")), i == 2)
                self.assertEqual(a.features.values.get("$points", 0), {1: 2, 2: 1, 5: 4}.get(i, 0))
        self.assertFalse(a.features.values)

    def test_legend_and_checkboxes(self):
        a = self.a
        count = 0
        for e in ENTRIES:
            if e.mode != "2d" or not e.source(0).get("legend", {}).get("show"):
                continue
            a.select(e.key)
            flush()
            view = a.player.widget
            if e.key == "line":
                a.variant.setCurrentIndex(2)
            for i, (name, _) in enumerate(view.legend._items):
                with self.subTest(chart=e.key, series=name):
                    key = "!visible." + name
                    checkbox = self.control(key)
                    view._layout_all()
                    pos = view.legend._item_rects[i].center().toPoint()
                    QTest.mouseClick(view._viewport, Qt.LeftButton, pos=pos)
                    flush()
                    self.assertFalse(view.is_series_visible(name))
                    self.assertFalse(checkbox.isChecked())
                    self.assertFalse(a.player.edits[key])
                    a.tab.set_current(1, False)
                    ns = {}
                    exec(a._code, ns)
                    try:
                        peer = ns["chart"]
                        self.assertFalse(peer.is_series_visible(name))
                        if e.key == "line":
                            self.assertEqual(len(peer.option()["series"][1]["markPoint"]["data"]), 2)
                    finally:
                        close(ns["chart"])
                    a.tab.set_current(0, False)
                    checkbox.click()
                    flush()
                    self.assertTrue(view.is_series_visible(name))
                    self.assertNotIn(key, a.features.values)
                    count += 1
        self.assertGreaterEqual(count, 22)

    def test_zoom_and_reset(self):
        def viewport(widget):
            widget._layout_all()
            c = next(c for c in widget.components if c.option_key == "dataZoom")
            return c.start, c.end

        a, b = self.a, self.preview()
        for key in ("dataZoom", "toolbox"):
            with self.subTest(chart=key):
                a.select(key)
                b.select(key)
                flush()
                v = a.player.widget
                self.assertTrue(v.set_view_range(4, 12))
                seen = viewport(v)
                self.control("series.0.lineStyle.width").setValue(4.)
                a.preset.setCurrentIndex(2)
                a.display.boxes[0].click()
                flush()
                self.assertEqual(viewport(v), seen)
                b.copy_preview(a)
                self.assertEqual(viewport(b.player.widget), seen)
                a.tab.set_current(2, False)
                ns = {"__name__": "example"}
                exec(a._code, ns)
                try:
                    self.assertEqual(viewport(ns["chart"]), seen)
                finally:
                    close(ns["chart"])
                a.tab.set_current(0, False)
                if key == "dataZoom":
                    self.control("@start").setValue(20)
                    self.assertEqual(viewport(v)[0], 20.)
                else:
                    self.control("$zoom").setCurrentIndex(2)
                    self.assertEqual(viewport(v)[0], 50.)

    def test_axis_gestures(self):
        a, b = self.a, self.preview()
        a.select("parallel")
        b.select("parallel")
        flush()
        v = a.player.widget
        v._layout_all()
        layer = v.series_renderers[0]

        def drag(src, dest):
            QTest.mousePress(v._viewport, Qt.LeftButton, pos=src.toPoint())
            QTest.mouseMove(v._viewport, dest.toPoint())
            QTest.mouseRelease(v._viewport, Qt.LeftButton, pos=dest.toPoint())
            flush()
            v._layout_all()

        heads = [d["head"].center() for d in layer._axes]
        drag(heads[0], heads[3])
        for i in range(3):
            x = layer._axes[0]["x"]
            drag(QPointF(x, layer._area.top()+16*(i+1)), QPointF(x, layer._area.bottom()-14))
        state = v.parallel_axes()
        self.assertEqual(state["order"], (1, 2, 3, 0, 4))
        self.assertEqual(list(state["filters"]), [1])
        self.assertEqual(self.control("series.0.axisFilters").count(), 5)
        self.assertEqual(self.control("series.0.axisOrder").currentText(), "手动")
        self.control("series.0.inactiveOpacity").setValue(.27)
        self.assertEqual(v.parallel_axes(), state)
        b.copy_preview(a)
        self.assertEqual(b.player.widget.parallel_axes(), state)
        a.tab.set_current(1, False)
        ns = {}
        exec(a._code, ns)
        try:
            self.assertEqual(ns["chart"].parallel_axes(), state)
        finally:
            close(ns["chart"])
        a.tab.set_current(0, False)
        a.features.restore_all()
        self.assertFalse(v.parallel_axes()["filters"])
        self.assertEqual(v.parallel_axes()["order"], tuple(range(5)))


    def test_zero_goal_and_resolution(self):
        a = self.a
        a.select("progressRing")
        self.control("@no_target").click()
        view = a.player.widget
        view._layout_all()
        pos, info = next((pt, hit) for pt, hit in candidates(view)
                         if hit.get("target") == 0 and view.item_at(pt.toPoint()).get("target") == 0)
        self.assertIsNone(info["percent"])
        QTest.mouseClick(view._viewport, Qt.LeftButton, pos=pos.toPoint())
        flush()
        self.assertIn("完成率未定义", a.result.text())
        a.select("ecdf")
        for i in range(4):
            self.control("@resolution").setCurrentIndex(i)
            for _ in range(3):
                a.step.click()
                a.patch.click()
                values = a.player.widget.series_renderers[0].opt["data"]
                self.assertEqual(values[-1]["details"]["cumulativeCount"], 467)
                self.assertEqual(sum(v["details"]["count"] for v in values[1:]), 467)

    def test_copy_shortcuts(self):
        a, b = self.a, self.preview()
        for key, items in VARIANTS.items():
            a.select(key)
            b.select(key)
            for index in range(1, len(items)):
                with self.subTest(key=key, index=index):
                    a.variant.setCurrentIndex(index)
                    a.step.click()
                    b.copy_preview(a)
                    flush()
                    self.assertEqual(b.variant.currentIndex(), index)
                    self.assertEqual(a.features.values, b.features.values)
                    self.assertEqual(a.player.number, b.player.number)
                    target, patch = variant(key, index)
                    first = a.player.widget.option()["series"][target]
                    second = b.player.widget.option()["series"][target]
                    for name in patch:
                        self.assertEqual(first[name], second[name])
                    b.features.restore_all()
                    self.assertTrue(a.features.values)

    def test_pages(self):
        a, b = self.a, self.bar
        for entry in ENTRIES:
            with self.subTest(key=entry.key):
                a.select(entry.key)
                flush()
                self.assertTrue(b.isVisible())
                self.assertFalse(b.values)
                self.assertGreater(b.y(), a.surface.y()+a.surface.height()-1)
                ordered = [k for group in b.groups.values() for k in group]
                self.assertCountEqual(ordered, options(entry))
                self.assertEqual([k for page in b.pages for k in page], ordered)
                for i, group in enumerate(b.pages):
                    b.selector.setCurrentIndex(i)
                    flush()
                    self.assertEqual(tuple(group), tuple(b.cells))
                    rects = []
                    for cell in (b.browse, b.selector, *b.cells.values(), b.next):
                        if cell.isVisible():
                            rect = cell.geometry()
                            self.assertTrue(b.rect().contains(rect), (i, rect, b.rect()))
                            self.assertFalse(any(r.intersects(rect) for r in rects), (i, rect, rects))
                            rects.append(rect)
                self.assertFalse(b.values)

    def test_linked(self):
        a, b = self.a, self.preview()
        for key in DETAILS:
            with self.subTest(key=key):
                a.select(key)
                b.select(key)
                flush()
                self.assertTrue(a.linked.isVisible())
                self.assertIsNone(a.comparison)
                main = a.player.widget
                if a.entry.spatial:
                    main._layout_children()
                    target = main
                else:
                    main._layout_all()
                    target = main._viewport
                pos = next(pt for pt, _ in candidates(main) if main.item_at(pt.toPoint()))
                QTest.mouseClick(target, Qt.LeftButton, pos=pos.toPoint())
                flush()
                detail = a.comparison
                self.assertTrue(detail.isVisible())
                self.assertFalse(main.geometry().intersects(detail.geometry()))
                for button in (a.patch, a.step, a.rejoin):
                    button.click()
                    flush()
                    self.assertIs(detail, a.comparison)
                    self.check_data(a)
                self.assertEqual(a.snapshot().text("comparison"), detail.title.text)
                b.copy_preview(a)
                self.assertEqual(b.comparison.title.text, detail.title.text)
                self.assertIsNot(b.comparison, detail)
                a.tab.set_current(2, False)
                ns = {"__name__": "example"}
                self.assertNotIn("from demo", a._code)
                exec(a._code, ns)
                try:
                    ns["pair"].resize(960, 600)
                    ns["pair"].show()
                    flush()
                    self.assertEqual(ns["detail"].title.text, detail.title.text)
                    self.assertTrue(ns["advance"]())
                    ns["pair"].hide()
                    self.assertFalse(ns["advance"]())
                finally:
                    close(ns["pair"])
                a.tab.set_current(0, False)
                a.linked.click()
                flush()
                self.assertIsNone(a.comparison)
                self.assertFalse(isValid(detail))
                a.linked.click()
                flush()
                self.check_data(a)
        a.select("line")
        flush()
        self.assertFalse(a.linked.isVisible())
        self.assertIsNone(a.comparison)

    def check_data(self, a):
        primary = a.player.widget.option()["series"][0]["data"]
        details = a.comparison.option()["series"][0]["data"]
        values = np.asarray(getattr(details, "raw", details))
        index = a._selected
        if a.entry.key == "correlation":
            coefficient = next(z for x, y, z in primary if (x, y) == index)
            self.assertEqual(values.shape, (140, 2))
            self.assertAlmostEqual(np.corrcoef(values.T)[0, 1], coefficient)
        elif a.entry.key == "bar3D":
            np.testing.assert_allclose(values, primary[:, [0, 1, 3]])
        elif a.entry.key == "waterfall3D":
            np.testing.assert_allclose(values[:, 1], primary[index, 1:])
        elif a.entry.key == "heatmap":
            self.assertEqual(values.tolist(), [z for x, y, z in primary if x == index])
        elif a.entry.key == "surface3D":
            row = np.argmin(np.abs(primary["y"]-index))
            np.testing.assert_allclose(values[:, 1], primary["values"][row])

    def test_hourly_missing_label(self):
        a = self.a
        for key in ("visualMap", "heatmap"):
            with self.subTest(key=key):
                a.select(key)
                a._features(a.features.shortcut({"series.0.valueFormat.missingText": "待补录"}))
                view = a.player.widget
                for index, label in ((17, "周一 待补录"), (18, "周一 0")):
                    flush()
                    view._layout_all()
                    layer = view.series_renderers[0]
                    pos = next(cell["rect"].center() for cell in layer._cells if cell["index"] == index)
                    QTest.mouseClick(view._viewport, Qt.LeftButton, pos=pos.toPoint())
                    flush()
                    self.assertIn(label, a.result.text())
                    if a.comparison:
                        a._close_pair()

    def test_group_readout(self):
        a = self.a
        for key, expected in (("raincloud", "已选 190 点"), ("eventRaster", "368 个事件")):
            a.select(key)
            flush()
            v = a.player.widget
            v.update_option({"brush": {"show": True}})
            v._layout_all()
            events = []
            v.selection_changed.connect(events.append)
            coord = v.primary_coord()
            brush = next(c for c in v.components if c.option_key == "brush")
            brush._rect = coord.plot
            brush._panel = coord
            brush._collect()
            brush._announce()
            summary = group_selection(key, events[-1]["items"])
            self.assertIn(expected, summary)
            self.assertIn(expected, a.result.text())
            if key == "raincloud":
                self.assertEqual(summary.count("95 点"), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
