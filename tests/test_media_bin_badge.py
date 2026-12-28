# -*- coding: utf-8 -*-
"""离线素材的角标重连与代理预览交互。"""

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


from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import MediaBin
from InstructionX_UIKit.media import MediaAsset
from demo.manual.examples import media
from _media_wait import until


class SourceBadge(unittest.TestCase):
    def show(self, widget):
        widget.setAttribute(Qt.WA_ShowWithoutActivating)
        widget.resize(1000, 560)
        widget.show()
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)

    def setUp(self):
        self.b = b = MediaBin()
        self.v = b.viewport()
        self.requests = []
        self.previews = []
        self.relinked = []
        b.thumbnail_requested.connect(lambda req: self.requests.append(req.source_id))
        b.preview_requested.connect(self.previews.append)
        b.relink_requested.connect(self.relinked.append)
        b.set_assets([MediaAsset("a", "原片", 60, 30, online=False),
                      MediaAsset("b", "代理", 60, 30, online=False, proxy="p", proxy_mapped=True),
                      MediaAsset("c", "联机", 60, 30, proxy="p")], revision=1)
        b.set_selection(["c"])
        self.show(b)
        until(lambda: len(self.v._offline) == 2)

    def test_only_offline_badges_request_relink_on_release(self):
        v = self.v
        self.assertEqual(set(v._offline), {"a", "b"})
        for key in ("a", "b"):
            QTest.mouseClick(v, Qt.LeftButton, pos=v._offline[key].center().toPoint())
        self.assertEqual(self.relinked, ["a", "b"])
        self.assertEqual(self.b.selection(), ("c",))
        self.assertNotIn("a", self.requests)
        self.assertTrue(self.b._assets["b"].editable)
        self.assertFalse(self.b._assets["a"].editable)

    def test_cancel_release_and_source_change(self):
        v = self.v
        point = v._offline["a"].center().toPoint()
        QTest.mousePress(v, Qt.LeftButton, pos=point)
        QTest.mouseRelease(v, Qt.LeftButton, pos=point+QPoint(0, 34))
        QTest.mousePress(v, Qt.LeftButton, pos=point)
        self.b.set_proxy_state("a", "", online=False, revision=1)
        until(lambda: "a" in v._offline)
        QTest.mouseRelease(v, Qt.LeftButton, pos=point)
        QTest.mousePress(v, Qt.LeftButton, pos=point)
        self.b._query.setText("代理")
        until(lambda: "b" in v._offline)
        QTest.mouseRelease(v, Qt.LeftButton, pos=point)
        self.assertEqual(self.relinked, [])

    def test_preview_only_when_available(self):
        for key in ("a", "b"):
            pos = next(r.center() for _, r, k in self.v.hits if k == key)
            APP.sendEvent(self.v, QMouseEvent(QEvent.MouseMove, pos, self.v.mapToGlobal(pos),
                                              Qt.NoButton, Qt.NoButton, Qt.NoModifier))
            if key == "a":
                self.assertIsNone(self.v._last)
            else:
                until(lambda: self.previews)
                self.assertEqual(self.previews[-1][0], "b")
        pos = self.v._offline["b"].center()
        APP.sendEvent(self.v, QMouseEvent(QEvent.MouseMove, pos, self.v.mapToGlobal(pos),
                                          Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        self.assertIsNone(self.previews[-1])
        self.assertEqual(self.v.cursor().shape(), Qt.PointingHandCursor)

    def test_demo_uses_generated_content_for_both_relinks(self):
        lib = media.media_bin()
        self.show(lib)
        b = lib.panel
        v = b.viewport()
        until(lambda: len(v._offline) == 2)
        b.set_asset_range("0", 44, 99)
        for key in ("0", "3"):
            until(lambda: key in v._offline)
            QTest.mouseClick(v, Qt.LeftButton, pos=v._offline[key].center().toPoint())
            self.assertTrue(b._assets[key].online)
            self.assertEqual(b.asset_range(key).revision, 1)
        self.assertEqual(b.selection(), ("1",))
        self.assertEqual((b.asset_range("0").start, b.asset_range("0").end), (44, 100))



if __name__ == "__main__":
    unittest.main(verbosity=2)
