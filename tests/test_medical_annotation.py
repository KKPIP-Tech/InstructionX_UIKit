# -*- coding: utf-8 -*-
"""用合成像素核对标注编辑、异步统计、读写权限和销毁。"""

from dataclasses import replace
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.medical import (
    AnnotationLayer, DocumentRef, FrameRef, Geometry, ImageViewport, MedicalError, SourceToken,
)
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene, wait_for_worker
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
THEME = ThemeManager.instance()
THEME.apply(APP)
NATIVE = APP.platformName() not in ("minimal", "offscreen", "minimalegl")
SHAPE = [(22, 23), (32, 23), (32, 34), (22, 34)]


class AnnotationContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        THEME.set_mode("light")
        ref = DocumentRef(SourceToken("target", 1), "a")
        geo = Geometry(np.diag([.5, .8, 2, 1]), "LPS", "mm", "affine")
        pixels = np.arange(-2048, 2048, dtype=np.int16).reshape(64, 64)
        self.original = pixels.copy()
        self.frame = FrameRef(ref, pixels, geo, window=(-100, 8192), slope=2, intercept=-100,
                              photometric="MONOCHROME1", unit="u")
        w = self.view = ImageViewport()
        self.addCleanup(self.finish)
        passive(w)
        w.resize(920, 512)
        self.layer = AnnotationLayer(w)
        w.set_document([self.frame, replace(self.frame, ref=replace(ref, key="b"), pixels=pixels[::-1])])
        w.show()
        wait_for_scene(lambda: w.isVisible() and not w.image_rect().isEmpty() and
                       (not NATIVE or w.render_info()["device"]), "显示标注原图")
        if NATIVE:
            self.assertEqual(w.backend, "rhi", w.render_info())

    def finish(self):
        dispose(self.view)
        self.assertTrue(QThreadPool.globalInstance().waitForDone(8000), "统计线程未收尾")
        APP.processEvents()
        np.testing.assert_array_equal(self.frame.pixels, self.original)

    def test_revision_and_source_pixels(self):
        w, layer = self.view, self.layer
        stats, rejected = [], []
        layer.statistics_ready.connect(stats.append)
        layer.edit_rejected.connect(rejected.append)
        roi = layer.add("polygon", SHAPE)
        # 两次操作中间不处理 Qt 事件，旧计算即使已经结束，也只能在编辑之后回送。
        layer.edit(roi, points=[(x+1, y+1) for x, y in SHAPE])
        wait_for_worker(lambda: stats and layer._job is None and not layer._waiting, "新版统计完成")
        self.assertEqual(rejected, [])
        self.assertEqual([(s["key"], s["revision"]) for s in stats], [(roi, 1)])
        result = stats[0]["statistics"]
        # 平移前后像素数相同。独立切出新区域，检查原值和边界，防止返回旧统计。
        values = self.original[24:36, 23:34].astype(float)*2 - 100
        self.assertEqual(result["count"], 132)
        expected = dict(mean=values.mean(), std=values.std(), minimum=values.min(), maximum=values.max())
        for field, value in expected.items():
            self.assertAlmostEqual(result[field], value, msg=field)
        self.assertEqual((result["domain"], result["unit"], result["ddof"]), ("rescaled", "u", 0))
        self.assertEqual(layer.measurement(roi), stats[0])
        result["count"] = -1
        w.set_view(zoom=1.15, rotation=32, flip=(True, False))
        w.set_window(0, 10)
        self.assertEqual(layer.hit_test(w.image_to_view(26, 30))[0], roi)
        self.assertEqual(layer.measurement(roi)["statistics"]["count"], 132)
        self.assertAlmostEqual(layer.measurement(roi)["statistics"]["mean"], values.mean())

    def test_handles_export_and_teardown(self):
        w, layer = self.view, self.layer
        events = []
        layer.annotations_changed.connect(events.append)

        def point(x, y):
            return w.image_to_view(x, y).toPoint()

        QTest.mousePress(w, Qt.LeftButton, pos=point(4, 5))
        QTest.mouseRelease(w, Qt.LeftButton, pos=point(24, 5))
        key = layer.selection()
        self.assertTrue(key)
        self.assertAlmostEqual(layer.measurement(key)["value"], 10., delta=.2)
        self.assertEqual(layer.hit_test(w.image_to_view(4, 5)), (key, 0))
        layer.set_tool("select")
        QTest.mousePress(w, Qt.LeftButton, pos=point(24, 5))
        QTest.mouseMove(w, point(34, 5))
        QTest.mouseRelease(w, Qt.LeftButton, pos=point(34, 5))
        self.assertAlmostEqual(layer.measurement(key)["value"], 15., delta=.2)
        for action, size in ((layer.undo, 10), (layer.redo, 15), (layer.undo, 10)):
            self.assertTrue(action())
            self.assertAlmostEqual(layer.measurement(key)["value"], size, delta=.2)
        self.assertEqual([item["operation"] for item in events[-3:]], ["undo", "redo", "undo"])
        layer.edit(key, locked=True)
        with self.assertRaises(MedicalError) as rejected:
            layer.remove(key)
        self.assertEqual(rejected.exception.code, "annotation.locked")
        layer.edit(key, locked=False)
        layer.remove(key)
        self.assertTrue(layer.undo())
        roi = layer.add("polygon", SHAPE)
        layer.edit(roi, points=[(x+1, y+1) for x, y in SHAPE])
        w.set_view(zoom=1.15, rotation=32, flip=(True, False))
        w.set_window(0, 10)
        data = layer.export_json()
        layer.set_annotations([])
        layer.import_json(data)
        self.assertEqual(layer.export_json(), data)
        self.assertAlmostEqual(layer.measurement(roi)["value"], 44.)
        w.set_frame_index(1)
        self.assertFalse(layer.items())
        self.assertEqual(len(layer.unresolved()), 2)
        self.assertIsNone(layer.measurement(roi))
        with self.assertRaises(MedicalError) as rejected:
            layer.export_json()
        self.assertEqual(rejected.exception.code, "annotation.unresolved")
        self.assertEqual(layer.export_json(include_unresolved=True), data)
        w.set_frame_index(0)
        self.assertEqual(len(layer.items()), 2)
        layer.set_read_only()
        with self.assertRaises(MedicalError) as rejected:
            layer.add("point", [(4, 6)])
        self.assertEqual(rejected.exception.code, "annotation.readonly")
        self.assertEqual(layer.export_json(), data)
        layer.set_read_only(False)
        layer.add("text", [(23, 20)], text="X")
        layer.set_tool("angle")
        for pt in ((22, 12), (22, 24), (10, 24)):
            QTest.mouseClick(w, Qt.LeftButton, pos=point(*pt))
        self.assertEqual(len(layer.items()), 4)
        for kind in ("point", "polyline", "arrow", "rectangle", "ellipse"):
            layer.add(kind, [(10, 10)] if kind == "point" else [(4, 6), (28, 27)])
        self.assertEqual(len(layer.items()), 9)
        APP.processEvents()
        self.assertFalse(w.grab().isNull())
        layer.detach()
        self.assertFalse(w._layers)
        self.assertIsNone(w._markup)
        w.add_layer(layer)
        w.resize(434, 270)
        THEME.set_mode("dark")
        wait_for_scene(lambda: "mark:menu" in w._buttons, "窄屏标注菜单出现")
        layer.add("ellipse", [(2, 1), (61, 63)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
