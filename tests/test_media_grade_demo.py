# -*- coding: utf-8 -*-
"""调色示例后台统计保留最新请求，整幅统计不掺入原片一侧。"""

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

import numpy as np
from dataclasses import replace

from _media_wait import until
from demo.manual.examples import lessons
from demo.manual.examples.media import color_inspector, _scope_values
from PySide6.QtCore import QEventLoop, QTimer


def wait_analysis(e, ready):
    # 在实际事件循环内等待工作线程返回，让后台数组计算能够持续运行。
    loop = QEventLoop()
    limit = QTimer(loop)
    limit.setSingleShot(True)
    limit.timeout.connect(loop.quit)
    def check():
        if ready():
            loop.quit()
    connection = e.mail.ready.connect(check, Qt.QueuedConnection)
    try:
        limit.start(20000)
        if not ready():
            loop.exec()
        if not ready():
            raise AssertionError("未收到最新分析版本")
    finally:
        e.mail.ready.disconnect(connection)


class GradedScopes(unittest.TestCase):
    def setUp(self):
        self.example = e = color_inspector()
        self.addCleanup(e.close)
        e.resize(980, 790)
        e.show()

    def current(self):
        e = self.example
        wait_analysis(e, lambda: not e.busy and e.scopes.scope_frame() and
                      e.scopes.scope_frame().key == e.scope_target())
        return e.scopes.scope_frame()

    def test_m23_4_late_analysis(self):
        e = self.example
        early = self.current()
        self.assertEqual(early.key.grade_version, 16)
        self.assertEqual(early.count, 1280*720)
        s = e._sliders["exposure_ev"]
        s.setSliderDown(True)
        for value in (20, 60, 90, 130):
            s.setValue(value)
        self.assertEqual(e.pending, e.scope_target())
        s.setSliderDown(False)
        self.assertEqual(e.scope_target().grade_version, 17)
        self.assertFalse(e.set_scope_data(early))
        self.assertFalse(e.scopes.set_scope_frame(early))
        latest = self.current()
        self.assertEqual(latest.key.identity, e.viewer().displayed_frame.identity)
        self.assertEqual(latest.key.grade_version, e.grade_preview().stack.version)
        preview = e.grade_preview()
        self.assertEqual(preview.split, .5)
        correct = replace(preview, split=0).raster(e.image)
        expected = _scope_values(correct, latest.key)
        np.testing.assert_array_equal(latest.histogram, expected.histogram)
        self.assertFalse(np.array_equal(latest.histogram, early.histogram))

    def test_hold_and_reopen(self):
        e = self.example
        first = self.current()
        e.scopes.set_hold(True)
        e.set_view_mode("source")
        self.assertIs(e.scopes.scope_frame(), first)
        e.scopes.set_hold(False)
        self.assertTrue(self.current().key.bypass)
        e.set_view_mode("graded")
        e._sliders["contrast"].setValue(81)
        e.hide()
        e._sliders["contrast"].setValue(72)
        e.show()
        self.assertEqual(self.current().key.grade_version, 18)

    def test_standalone(self):
        self.current()
        for key in ("color_inspector", "video_scopes"):
            ns = {"__name__": "copy_check"}
            code = lessons()[key].source(runnable=True)
            self.assertNotIn("from demo.", code)
            exec(compile(code, "copy.py", "exec"), ns)
            win = ns[key]()
            win.show()
            if key == "color_inspector":
                wait_analysis(win, lambda: win.scopes.scope_frame() is not None)
            else:
                until(lambda: win.scopes.scope_frame() is not None, 10)
                self.assertEqual(win.scopes.scope_frame().count, win.image.width()*win.image.height())
                self.assertEqual(win.scopes.scope_frame().key.size, (win.image.width(), win.image.height()))
            self.assertEqual(win.scopes.scope_frame().key.frame_id, 756)
            win.close()
            win.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
