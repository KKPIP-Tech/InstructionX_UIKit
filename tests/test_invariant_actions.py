# -*- coding: utf-8 -*-
"""通过真实 Qt 输入检查长按边界、中文预编辑和宿主重入的操作次数。"""

import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QAccessible, QInputMethodEvent, QKeyEvent, QTouchEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QPushButton

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components.attachment_composer import Attachment, AttachmentComposer
from InstructionX_UIKit.components.hold_to_button import HoldToButton
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Elapsed:
    """仅控制本次按压的单调计时，保留控件原有的事件、释放和确认路径。"""

    elapsed_ms = None

    def isValid(self):
        return self.elapsed_ms is not None

    def start(self):
        self.elapsed_ms = 0

    def elapsed(self):
        return self.elapsed_ms

    def restart(self):
        previous = self.elapsed_ms
        self.start()
        return previous


class ActionContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())

    def host(self, widget):
        self.addCleanup(dispose, widget)
        passive(widget)
        widget.resize(580, widget.sizeHint().height())
        widget.show()
        wait_for_scene(widget.isVisible, "交互控件可见")
        APP.processEvents()
        return widget

    def test_hold_threshold(self):
        """不要求中间绘制帧，松手时必须按实际时长判断，重复松手不能二次确认。"""
        w = self.host(HoldToButton(text="确认归档", duration=800, reduced_motion=True))
        button = w.button()
        clock = button._clock = Elapsed()
        accessible = QAccessible.queryAccessibleInterface(button)
        self.assertEqual(accessible.text(QAccessible.Name), "确认归档")
        self.assertIn(button.focusPolicy(), (Qt.StrongFocus, Qt.TabFocus, Qt.WheelFocus))
        for source in ("鼠标", Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            for ms in (0, 799, 800, 801):
                with self.subTest(source=source, ms=ms):
                    w.reset()
                    done, canceled = QSignalSpy(w.confirmed), QSignalSpy(w.canceled)
                    if source == "鼠标":
                        QTest.mousePress(button, Qt.LeftButton)
                    else:
                        QTest.keyPress(button, source)
                    self.assertEqual(w.phase(), "holding")
                    self.assertEqual(clock.elapsed_ms, 0)
                    clock.elapsed_ms = ms
                    for _ in range(2):
                        if source == "鼠标":
                            QTest.mouseRelease(button, Qt.LeftButton)
                        else:
                            QTest.keyRelease(button, source)
                    expected = ms >= 800
                    self.assertEqual((done.count(), canceled.count()), (int(expected), int(not expected)))
                    self.assertEqual(w.progress(), float(expected))
                    self.assertEqual(w.phase(), "done" if expected else "idle")
                    self.assertFalse(button.isDown())

    def test_cancel_wins_over_late_release(self):
        """取消在释放之前生效，后续按压从零开始，旧设备的释放不得结束新手势。"""
        w = self.host(HoldToButton(duration=800))
        button = w.button()
        clock = button._clock = Elapsed()
        for event in (QEvent.WindowDeactivate, QEvent.UngrabMouse, QEvent.TouchCancel):
            with self.subTest(event=event):
                w.reset()
                done, canceled = QSignalSpy(w.confirmed), QSignalSpy(w.canceled)
                QTest.mousePress(button, Qt.LeftButton)
                clock.elapsed_ms = 799
                cancel = QTouchEvent(event) if event == QEvent.TouchCancel else QEvent(event)
                APP.sendEvent(button, cancel)
                self.assertEqual((w.phase(), w.progress(), canceled.count()), ("idle", 0, 1))
                QTest.keyPress(button, Qt.Key_Space)
                self.assertEqual(clock.elapsed_ms, 0)
                clock.elapsed_ms = 801
                QTest.mouseRelease(button, Qt.LeftButton)
                self.assertEqual((w.phase(), done.count()), ("holding", 0))
                QTest.keyRelease(button, Qt.Key_Space)
                self.assertEqual((done.count(), canceled.count()), (1, 1))

    def test_preedit_repeat_and_commit(self):
        """只在候选字已提交后响应一次真实组合键，预编辑和长按重复均不提交。"""
        w = self.host(AttachmentComposer(text="正在输入"))
        editor = w.editor()
        received = []
        w.submitted.connect(received.append)
        APP.sendEvent(editor, QInputMethodEvent("pin", []))
        QTest.keyClick(editor, Qt.Key_Return, Qt.ControlModifier)
        self.assertEqual(received, [])
        commit = QInputMethodEvent()
        commit.setCommitString("拼")
        APP.sendEvent(editor, commit)
        self.assertIn("拼", w.text())
        self.assertNotIn("pin", w.text())
        for key in (Qt.Key_Return, Qt.Key_Enter):
            APP.sendEvent(editor, QKeyEvent(QEvent.KeyPress, key, Qt.ControlModifier, "", True))
        self.assertEqual(received, [])
        before = w.draft()
        QTest.keyClick(editor, Qt.Key_Return, Qt.ControlModifier)
        self.assertEqual(received, [before])

    def test_replacing_submit_during_dispatch(self):
        """提交回调内同步改稿和替换按钮，解除旧绑定时不能误删宿主自己的连接。"""
        w = self.host(AttachmentComposer(text="第一稿"))
        w.add_attachment(Attachment("one", "说明.txt"))
        old, new = QPushButton("发送", w), QPushButton("提交", w)
        w.set_tool_widget("submit", old)
        clicked = QSignalSpy(old.clicked)
        first = w.draft()
        received, refused, returned = [], [], []

        def receive(draft):
            received.append(draft)
            if len(received) == 1:
                w.clear()
                w.set_text("第二稿")
                refused.append(w.submit())
                w.set_submitting(True)
                returned.append(w.set_tool_widget("submit", new))

        w.submitted.connect(receive)
        QTest.mouseClick(old, Qt.LeftButton)
        self.assertEqual(received, [first])
        self.assertEqual(refused, [False])
        self.assertEqual(returned, [old])
        self.assertIsNone(old.parentWidget())
        self.addCleanup(dispose, old)
        self.assertTrue(old.isHidden())
        self.assertFalse(new.isEnabled())
        QTest.keyClick(w.editor(), Qt.Key_Enter, Qt.ControlModifier)
        self.assertEqual(received, [first])
        w.set_submitting(False)
        self.assertTrue(new.isEnabled())
        # 旧按钮在等待状态下被交还，宿主重新启用后仍应收到自己的点击信号。
        old.setEnabled(True)
        old.click()
        self.assertEqual(clicked.count(), 2)
        self.assertEqual(received, [first])
        QTest.mouseClick(new, Qt.LeftButton)
        self.assertEqual(received, [first, w.draft()])
        self.assertEqual([draft.text for draft in received], ["第一稿", "第二稿"])
        self.assertEqual([len(draft.attachments) for draft in received], [1, 0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
