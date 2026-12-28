# -*- coding: utf-8 -*-
"""实窗及离屏验证演示时钟丢弃过期唤醒、停止和销毁。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import time
from PySide6.QtCore import QEvent,QThread
from PySide6.QtWidgets import QWidget
from PySide6.QtTest import QTest
from demo.chart_lab.cadence import PlaybackClock
from tests.perf.qt_window_check import wait_for_worker
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Deadline(unittest.TestCase):
    def test_stopped_pending(self):
        p = PlaybackClock._Pacer(None)
        p.pending = object()
        epoch = p.pending
        p.end()
        self.assertFalse(p.take(epoch))
        self.assertIsNone(p.pending)
        p.epoch = p.pending = epoch
        self.assertTrue(p.take(epoch))
        self.assertFalse(p.take(epoch))

    def test_restart_pause(self):
        root = QWidget()
        clock = PlaybackClock(root)
        seen = []
        clock.tick.connect(lambda dt:seen.append((dt,QThread.isMainThread())))
        for _ in range(30):
            clock.start()
            clock.stop()
        QTest.qWait(60)
        self.assertFalse(seen)
        clock.start()
        wait_for_worker(lambda:len(seen)>3,"播放")
        clock.set_rate(30)
        time.sleep(.12)
        before = len(seen)
        APP.processEvents()
        self.assertLessEqual(len(seen)-before,1)
        self.assertTrue(all(main and dt>0 for dt,main in seen))
        clock.stop()
        before = list(seen)
        QTest.qWait(80)
        self.assertEqual(before,seen)
        clock.start()
        pacer = clock._pacer
        root.deleteLater()
        APP.sendPostedEvents(None,QEvent.DeferredDelete)
        if pacer is not None:
            time.sleep(.08)
            self.assertIsNone(pacer.thread)
        APP.processEvents()
        self.assertEqual(before,seen)

    def test_callback_stops(self):
        root = QWidget()
        self.addCleanup(root.close)
        clock = PlaybackClock(root,30)
        seen = []
        def callback(dt):
            seen.append(dt)
            clock.stop()
            APP.processEvents()
        clock.tick.connect(callback)
        clock.start()
        wait_for_worker(lambda:len(seen)>0,"单次停止")
        QTest.qWait(110)
        self.assertEqual(len(seen),1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
