# -*- coding: utf-8 -*-
"""组合工作台的跨面板实操。仅使用示例工厂提供的本地绘图。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from _media_wait import until
from demo.manual.catalog import topics
from demo.manual.examples import lessons
from demo.pages.media import _workbench
from InstructionX_UIKit.components import Button


class Workbench(unittest.TestCase):
    def setUp(self):
        self.errors = []
        self.hook = sys.excepthook
        sys.excepthook = self.record

    def record(self, kind, value, tb):
        import traceback
        self.errors.append("".join(traceback.format_exception(kind, value, tb)))

    def tearDown(self):
        try:
            if hasattr(self, "v"):
                self.v.close()
                self.v.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
        finally:
            sys.excepthook = self.hook
        self.assertEqual(self.errors, [])

    def prepare(self):
        v = self.v = lessons()["media_workbench"].window()
        v.resize(1340, 810)
        v.show()
        until(lambda: v.video.map_from_source((10, 10)) is not None and bool(v.bin.viewport().hits), 10)
        return v

    def test_end_to_end(self):
        v = self.prepare()
        p = v.project
        self.assertEqual(p.state.frame, 480)
        self.assertEqual(v.video.displayed_frame.source_size, (3840, 2160))
        self.assertEqual(v.bin.selection(), ("C2",))
        # 视频和统计独立提交。等到首个真实结果，再核对凭证，避免把第一帧当作已完成回读。
        until(lambda: v.scopes.scope_frame() is not None, 10)
        self.assertEqual(v.scopes.scope_frame().key.identity, v.video.displayed_frame.identity)
        self.assertEqual(v.scopes.scope_frame().count, 240*135)
        self.assertTrue(any(c.id == "C2" for rect, c in v.timeline.viewport().lanes.hits))
        v.tools.setCurrentIndex(0)
        hit = []
        v.video.pointer_clicked.connect(hit.append)
        viewport = v.video.viewport()
        QTest.mouseClick(viewport, Qt.LeftButton, Qt.NoModifier, viewport.rect().center())
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0].frame_id, 480)
        self.assertAlmostEqual(hit[0].uv[0], .5, delta=.01)
        v.tools.setCurrentIndex(1)
        before, = v.video.masks()
        old = before.nodes[9]
        xy = QPoint(*map(round, v.video.map_from_source(old.point)))
        QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, xy)
        QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, xy+QPoint(6, -4))
        self.assertEqual(len(p.past), 1)
        self.assertNotEqual(v.video.masks()[0].nodes[9].point, old.point)
        until(lambda: v.video.map_from_source((10, 10)) is not None)
        v.add_node.click()
        self.assertEqual(len(v.video.masks()[0].nodes), 20)
        v.cut.click()
        selected = p.state.selection
        self.assertNotEqual(selected, "C2")
        self.assertEqual(p.state.shots[selected], p.state.shots["C2"])
        v.later.click()
        self.assertEqual(p.state.frame, 660)
        self.assertEqual(v.timeline.position(), 660)
        self.assertEqual(v.transport.position(), 660)
        self.assertEqual(p.state.active.audio[0].samples(60)[0], 288000)
        v.audible.click()
        self.assertEqual(p.state.active.track_id, "sync")
        v.audible.click()
        self.assertEqual(p.state.selection, selected)
        v.side.set_current(1)
        v.inspector.request_parameter("title", "海岸线")
        self.assertEqual(p.state.active.title, "海岸线")
        v.inspector.request_parameter("rotation", 15)
        self.assertEqual(p.state.shots[selected].transform.rotation_deg, 15)
        v.inspector.request_parameter("gain_db", -3)
        self.assertEqual(p.state.active.audio[0].gain_db, -3)
        v.undo.click()
        self.assertEqual(p.state.active.audio[0].gain_db, 0)
        v.redo.click()
        self.assertEqual(p.state.active.audio[0].gain_db, -3)
        v.mode.set_current(2)
        v.export.submit()
        job = v.export.jobs()[1]
        self.assertEqual(job.spec.revision, p.state.sequence.revision)
        self.assertFalse(job.terminal)
        v.reset.click()
        self.assertNotEqual(job.spec.revision, p.state.sequence.revision)
        self.assertEqual(job.spec, v.export.jobs()[1].spec)
        v.export.cancel_job(1)
        self.assertEqual(v.export.jobs()[1].state, "cancelled")
        self.assertEqual(v.video.masks(), p.state.shots["C2"].masks)

    def test_captions_selection_and_clock(self):
        v = self.prepare()
        v.mode.set_current(1)
        self.assertEqual(v.captions.selected().id, "1")
        old = v.captions.selected().text
        v.captions._body.setPlainText("风穿过灯塔。")
        v.captions._save()
        self.assertEqual(v.project.state.sequence.clip_map["1"].title, "风穿过灯塔。")
        v.mode.set_current(0)
        v.undo.click()
        self.assertEqual(v.captions.track().by_id["1"].text, old)
        v.side.set_current(1)
        v.side.set_current(0)
        v.tools.setCurrentIndex(6)
        v.tools.setCurrentIndex(7)
        until(lambda: v.video.comparison() is not None)
        v.tools.setCurrentIndex(0)
        self.assertEqual(v.height(), 810)
        v.transport.request("step", 1)
        self.assertEqual(v.timeline.position(), 481)
        v.timeline.request_seek(612)
        self.assertEqual(v.caption_clock.position(), 612)
        self.assertEqual(v.video.masks(), ())
        v.timeline.request_loop((612, 632))
        v.transport.request("play")
        until(lambda: v.timeline.position() != 612)
        v.transport.request("pause")
        self.assertLess(v.project.state.frame, 632)
        v.timeline.request_loop(None)
        v.activate("C2")
        self.assertEqual(v.project.state.frame, 240)
        self.assertEqual(len(v.video.masks()[0].nodes), 19)
        v.follow.click()
        v.snap.click()
        v.links.click()
        self.assertTrue(v.timeline.edit_policy().magnetic)
        self.assertFalse(v.timeline.edit_policy().follow or v.timeline.edit_policy().snap)
        v.track.click()
        self.assertEqual(len(v.timeline.sequence().tracks), 10)
        v.undo.click()
        self.assertEqual(len(v.timeline.sequence().tracks), 9)
        v.transport.request("play")
        v.hide()
        self.assertFalse(v._alarm.isActive())
        self.assertFalse(v.transport.is_playing())

    def test_launcher_and_standalone(self):
        key = "media_workbench"
        self.assertEqual(topics()[key].group, "advanced_media")
        page = self.v = _workbench()
        button = page.findChild(Button, "open-media-workbench")
        self.assertIsNotNone(button)
        button.click()
        runner = page._example_runner
        preview = runner.preview
        self.assertTrue(preview.isVisible())
        button.click()
        self.assertIs(runner.preview, preview)
        runner.close()
        source = lessons()[key].source(runnable=True)
        self.assertNotIn("from demo", source)
        self.assertNotIn("IXMediaHandoff", source)
        ns = {"__name__": "demo_test"}
        exec(compile(source, "<standalone>", "exec"), ns)
        another = ns[key]()
        self.assertEqual(len(another.project.state.sequence.tracks), 9)
        another.close()
        another.deleteLater()


if __name__ == "__main__":
    unittest.main(verbosity=2)
