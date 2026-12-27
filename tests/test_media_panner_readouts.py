# -*- coding: utf-8 -*-
"""空间点位连续回填的原生数值、实窗像素和无障碍编辑恢复。"""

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
from PySide6.QtGui import QAccessible, QFocusEvent, QEnterEvent
from PySide6.QtCore import QPointF
from _media_wait import until
from InstructionX_UIKit.components import SpatialAudioPanner
from InstructionX_UIKit.media import SoundObject


class PannerReadouts(unittest.TestCase):
    def setUp(self):
        v = self.v = SpatialAudioPanner()
        self.addCleanup(v.close)
        self.addCleanup(ThemeManager.instance().set_mode, ThemeManager.instance().mode)
        self.mode = APP.platformName() not in ("offscreen", "minimal")
        self.n = 0
        self.move(0)
        v.select(("a",))
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(1010, 488)
        v.show()
        until(lambda: v.viewport().render_stats()["draws"] > 0, 10)
        APP.processEvents()
        self.f = v._fields[0]

    def move(self, x):
        self.n += 1
        self.assertTrue(self.v.set_objects((SoundObject("a", (x, .7*x, .5+x*.2), version=self.n),), self.n))

    def stream(self):
        for x in (.14, .21, -.34, .72, -.86):
            self.move(x)
        self.assertAlmostEqual(self.f.value(), -.86)
        if self.mode:
            self.assertIsNotNone(self.v.viewport()._canvas, self.v.viewport().render_stats())
            layer = self.v._readouts.layers[self.f]
            self.assertTrue(layer.active)
            self.assertTrue(layer.testAttribute(Qt.WA_TransparentForMouseEvents))
            self.assertTrue(self.f.isVisible())
            self.assertTrue(self.f.isEnabled())
            return layer
        self.assertTrue(self.f.updatesEnabled())
        self.assertEqual(self.v._readouts.layers, {})

    def test_text_and_focus(self):
        changes = []
        self.v.position_requested.connect(changes.append)
        layer = self.stream()
        info = QAccessible.queryAccessibleInterface(self.f)
        self.assertTrue(info.isValid())
        self.assertIn("X", info.text(QAccessible.Name))
        self.assertEqual(info.valueInterface().currentValue(), self.f.value())
        self.assertFalse(changes)
        if layer:
            APP.sendEvent(self.f, QFocusEvent(QEvent.FocusIn))
            self.assertFalse(layer.active)
        self.assertTrue(self.f.updatesEnabled())
        self.f.setValue(.25)
        request, = changes
        self.assertAlmostEqual(request.after[0].xyz[0], .25)
        self.assertTrue(self.v.reject_edit(request.operation_id, "撤回"))
        self.assertAlmostEqual(self.f.value(), -.86)

    def test_release(self):
        layer = self.stream()
        until(lambda: self.f.updatesEnabled(), 5)
        if layer:
            self.assertFalse(layer.active)
        for op in (self.v.hide, self.v.on_ui_deactivated, ThemeManager.instance().toggle,
                   lambda: self.v.resize(520, 784)):
            self.stream()
            op()
            APP.processEvents()
            until(lambda: all(f.updatesEnabled() for f in self.v._fields))
            self.v.show()
            APP.processEvents()
        self.stream()
        self.v.set_objects((), self.n+1)
        self.assertTrue(self.f.updatesEnabled())
        self.assertFalse(self.f.isEnabled())

    def test_pointer_and_text(self):
        changes = []
        self.v.position_requested.connect(changes.append)
        layer = self.stream()
        target = self.f.lineEdit()
        pos = target.rect().center()
        # 从实际窗口命中，覆盖层不能拦截原控件的事件。
        hit = self.v.childAt(target.mapTo(self.v, pos))
        self.assertIs(hit, target)
        local = QPointF(pos)
        APP.sendEvent(hit, QEnterEvent(local, hit.mapTo(self.v, local), hit.mapToGlobal(local)))
        if layer:
            self.assertFalse(layer.active)
        self.assertTrue(self.f.updatesEnabled())
        QTest.mouseClick(hit, Qt.LeftButton, pos=pos)
        self.f.selectAll()
        QTest.keyClicks(self.f, "0.16")
        QTest.keyClick(self.f, Qt.Key_Return)
        self.assertEqual(len(changes), 1)
        self.assertAlmostEqual(changes[0].after[0].xyz[0], .16)

    def test_dpr(self):
        self.stream()
        # 单屏也覆盖比率改变时的清理。桌面多屏时再核对两个物理目标。
        APP.sendEvent(self.f, QEvent(QEvent.DevicePixelRatioChange))
        self.assertTrue(self.f.updatesEnabled())
        if not self.mode or len({screen.devicePixelRatio() for screen in APP.screens()}) < 2:
            return
        home = self.v.screen()
        other = next(s for s in APP.screens() if s.devicePixelRatio() != home.devicePixelRatio())
        for screen in (other, home):
            self.v.setScreen(screen)
            self.v.move(screen.availableGeometry().center()-self.v.rect().center())
            until(lambda: self.v.screen() is screen and self.v.devicePixelRatioF() == screen.devicePixelRatio(), 10)
            APP.processEvents()
            layer = self.stream()
            self.v._readouts._idle.stop()
            until(lambda: layer._image is not None, 8)
            self.assertEqual(layer._image.size(), self.f.size()*self.f.devicePixelRatioF())
            self.assertEqual(layer._canvas.grabFramebuffer().size(), layer._image.size())
            self.assertEqual(layer._image.devicePixelRatioF(), self.f.devicePixelRatioF())
            self.assertIn("86", self.f.text())
            editor = self.f.lineEdit()
            pos = editor.rect().center()
            self.assertIs(self.v.childAt(editor.mapTo(self.v, pos)), editor)
            print("声场坐标框跨屏", screen.devicePixelRatio(), layer._image.size().toTuple())
            QTest.mouseClick(editor, Qt.LeftButton, pos=pos)
            self.assertTrue(self.f.updatesEnabled())
            self.f.clearFocus()

    def test_layer(self):
        before = self.stream()
        if not self.mode:
            self.assertIn("86", self.f.text())
            return
        def rgba(img):
            image = img.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).copy()
        for x in (.16, -.36, .88, -.92):
            if x == .88:
                ThemeManager.instance().toggle()
                APP.processEvents()
            for _ in range(4):
                self.move(x-.04)
                self.move(x)
            layer = self.v._readouts.layers[self.f]
            self.assertIs(layer, before)
            self.v._readouts._idle.stop()
            until(lambda: layer._image is not None, 8)
            self.assertTrue(layer.active)
            actual = layer._canvas.grabFramebuffer()
            self.assertEqual(actual.size(), self.f.size()*self.f.devicePixelRatioF())
            self.assertEqual(len(layer._canvas._textures), 1)
            self.v._readouts.stop()
            dpr = self.f.devicePixelRatioF()
            ref = QImage(self.f.size()*dpr, QImage.Format_RGBA8888_Premultiplied)
            ref.setDevicePixelRatio(dpr)
            ref.fill(self.f.palette().window().color())
            self.f.render(ref)
            raw, expected = rgba(actual), rgba(ref)
            self.assertTrue(raw[:,:int(42*dpr),:3].std() > 8.)
            delta = abs(raw.astype(float)-expected.astype(float))
            self.assertLess(delta.mean(), 2, (x, delta.mean(), delta.max()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
