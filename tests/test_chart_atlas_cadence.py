# -*- coding: utf-8 -*-
"""核验演示节拍、隐藏停播与慢帧合并。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from unittest.mock import patch
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from tests.perf.qt_window_check import wait_for_worker
from demo.chart_lab.atlas.window import AtlasWindow
from demo.chart_lab.cadence import PlaybackClock
from demo.chart_lab.atlas.sources import source
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Playback(unittest.TestCase):
    def test_time(self):
        w = AtlasWindow("line")
        self.addCleanup(w.close)
        t = PlaybackClock(w)
        # 单测用虚拟时间直接驱动 Qt 计时路径，不向实时时钟注入模拟的单调时刻。
        t._pacer = None
        start = 26000000000
        elapsed=[]
        t.tick.connect(elapsed.append)
        with patch("demo.chart_lab.cadence.monotonic_ns") as now:
            now.return_value = start
            t.start()
            self.assertEqual(t.rate,60)
            for i in range(1,61):
                now.return_value = start+round(i*1.e9/60)
                t._fire()
            self.assertAlmostEqual(sum(elapsed),1.)
            now.return_value += 735000000
            t._fire()
            self.assertEqual(len(elapsed),61)
            self.assertAlmostEqual(elapsed[-1],.735)
            self.assertGreaterEqual(t._timer.interval(),1)
            self.assertLessEqual(t._timer.interval(),17)
            t.stop()
            now.return_value += 10000000000
            t.set_rate(30)
            t.start()
            now.return_value += 34000000
            t._fire()
            self.assertAlmostEqual(elapsed[-1],.034)
            t.stop()
            with self.assertRaises(ValueError):
                t.set_rate(1)

    def test_live(self):
        w = AtlasWindow("line")
        w.resize(920,684)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        self.addCleanup(w.close)
        QTest.qWait(50)
        w.play.click()
        wait_for_worker(lambda:w.player.sequence>1,"播放两次")
        self.assertGreater(w.player.sequence,1)
        w.rate.setCurrentIndex(1)
        self.assertEqual(w.clock.rate,30)
        self.assertTrue(w.clock.isActive())
        w.tab.set_current(2,False)
        self.assertIn("rate=30",w._code)
        self.assertNotIn("import demo",w._code)
        self.assertNotIn("from demo",w._code)
        self.assertFalse(w.clock.isActive())
        old = w.player.sequence
        QTest.qWait(80)
        self.assertEqual(w.player.sequence,old)
        w.tab.set_current(0,False)
        wait_for_worker(lambda:w.player.sequence>old,'恢复播放')
        self.assertGreater(w.player.sequence,old)
        w.hide()
        self.assertFalse(w.clock.isActive())
        w.show()
        w.step.click()
        self.assertFalse(w.clock.isActive())
        for width in (1050,960,704,536,1200):
            w.resize(width,650)
            APP.processEvents()
            for control in (w.rate,w.play,w.patch,w.rejoin,w.export):
                self.assertGreaterEqual(control.width(),control.minimumSizeHint().width())
                self.assertTrue(w.preview.rect().contains(control.geometry()))

    def test_copy(self):
        for rate in (30,60):
            for key in ("line3D","deformation3D","effectScatter","bode","fieldSlice","tree","lines"):
                g={"__name__":"probe"}
                exec(compile(source(key,runnable=True,rate=rate),key,"exec"),g)
                w=g["chart"]
                try:
                    w.show()
                    self.assertTrue(g["advance"]())
                    self.assertAlmostEqual(g["phase"],4./rate)
                    self.assertTrue(g["advance"](.25))
                    self.assertAlmostEqual(g["phase"],1.+4./rate)
                    w.hide()
                    self.assertFalse(g["advance"]())
                finally:
                    w.close()
                    w.deleteLater()


if __name__ == "__main__":
    unittest.main(verbosity=2)
