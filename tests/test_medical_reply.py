# -*- coding: utf-8 -*-
"""验证读图和测量结果只回送给仍存活的界面接收者。"""

from concurrent.futures import Future
from contextlib import contextmanager
from threading import Event
from weakref import ref
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from PySide6.QtCore import QObject, QRunnable, QThread, QThreadPool
from PySide6.QtWidgets import QApplication
from shiboken6 import delete, isValid

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.medical import AnnotationLayer, SeriesStrip
from InstructionX_UIKit.medical._reply import ui_reply
from InstructionX_UIKit.medical._surface_tasks import SurfaceTasks
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Owner(QObject):
    def __init__(self, received):
        super().__init__()
        self.received = received

    def receive(self, key):
        self.received.append((key, QThread.isMainThread()))


class Publish(QRunnable):
    def __init__(self, reply, key, gate=None):
        super().__init__()
        self.reply, self.key, self.gate = reply, key, gate
        self.started = Event()
        self.finished = Future()

    def run(self):
        try:
            self.started.set()
            if self.gate is not None and not self.gate.wait(8):
                raise AssertionError("接收者销毁前，等待放行超时")
            self.reply(self.key)
        except BaseException as exc:
            self.finished.set_exception(exc)
        else:
            self.finished.set_result(QThread.isMainThread())


class ReplyContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(4)
        self.addCleanup(self.finish)
        self.received = []
        self.pending = []

    def post(self, reply, key, gate=None):
        task = Publish(reply, key, gate)
        self.pending.append(task.finished)
        started = task.started
        self.pool.start(task)
        return started

    def finish(self):
        self.assertTrue(self.pool.waitForDone(8000), "发送线程未退出")
        completed, self.pending = self.pending, []
        for future in completed:
            self.assertFalse(future.result(timeout=0), "应在后台发布")

    def drain(self):
        # 从仍存活的接收者发送尾标记。负向断言要在界面确实处理过回送之后才成立。
        live = Owner(self.received)
        self.post(ui_reply(live.receive), "尾标记")
        self.finish()
        wait_for_scene(lambda: ("尾标记", True) in self.received, "界面线程收到尾标记")
        APP.processEvents()
        self.assertEqual(self.received, [("尾标记", True)])

    @contextmanager
    def held(self, reply, key):
        gate = Event()
        started = self.post(reply, key, gate)
        try:
            self.assertTrue(started.wait(5), "工作单没有进入等待区间")
            yield
        finally:
            gate.set()
            self.finish()

    def test_failed_publication_cannot_look_like_a_safe_discard(self):
        def failed(_):
            raise RuntimeError("生产者发送失败")

        self.post(failed, 34)
        with self.assertRaisesRegex(RuntimeError, "生产者发送失败"):
            self.finish()
        self.assertEqual(self.received, [])

    def test_all_deliveries_reach_ui_once(self):
        alive = Owner(self.received)
        reply = ui_reply(alive.receive)
        for index in range(32):
            self.post(reply, index)
        self.finish()
        self.assertEqual(self.received, [])
        wait_for_scene(lambda: len(self.received) >= 32, "处理全部回送")
        APP.processEvents()
        self.assertCountEqual(self.received, [(i, True) for i in range(32)])

    def test_deleted_after_post_before_delivery(self):
        retired = Owner(self.received)
        self.post(ui_reply(retired.receive), 32)
        self.finish()
        delete(retired)
        self.assertFalse(isValid(retired))
        self.drain()

    def test_last_reference_dropped_during_job(self):
        holder = Owner(self.received)
        weak = ref(holder)
        with self.held(ui_reply(holder.receive), 33):
            del holder
            self.assertIsNone(weak())
        self.drain()

    def test_owned_mailboxes_do_not_survive_owner(self):
        host = QObject()
        for owner, attribute in ((SeriesStrip(), "_queue"), (AnnotationLayer(), "_results"),
                                 (SurfaceTasks(host, 1 << 20), "_channel")):
            with self.subTest(owner=type(owner).__name__):
                mailbox = getattr(owner, attribute)
                self.assertIs(mailbox.parent(), owner)
                with self.held(mailbox.reply, None):
                    delete(owner)
                    self.assertFalse(isValid(mailbox))
                self.drain()
                self.received.clear()


if __name__ == "__main__":
    unittest.main(verbosity=2)
