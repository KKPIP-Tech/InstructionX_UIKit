# -*- coding: utf-8 -*-
"""真实生产线程与图表窗口间的消息合并、停用、重连和修订回放。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_workspace import dispose
from threading import Thread
from PySide6.QtTest import QTest
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Channels(unittest.TestCase):
    def setUp(self):
        self.v = ch.ChartWidget()
        self.addCleanup(dispose, self.v)
        self.v.set_option({"animation": False, "series": [
            {"type": "line", "name": "a", "data": [[1, 2]]},
            {"type": "rangeArea", "name": "b", "data": [[1, 0, 3]]}]})

    def test_latest_and_reconnect(self):
        q = self.v.data_channel()
        self.v.on_ui_deactivated()
        def producer():
            for i in range(60):
                q.post({"a": [[i, i]], "b": [[i, i-2, i+5]]}, sequence=i)
        worker = Thread(target=producer)
        worker.start()
        worker.join()
        APP.processEvents()
        self.assertEqual(q.status()["commits"], 0)
        self.assertEqual(q.status()["merged"], 59)
        self.v.on_ui_activated()
        self.assertEqual(self.v.data_status()["lastFrame"][0], 59)
        self.assertTrue(q.post({"a": [[70, 80]]}, sequence=70))
        self.v.reset_data_source()
        APP.processEvents()
        self.assertTrue(q.status()["closed"])
        self.assertFalse(q.post({"a": [[71, 91]]}, sequence=71))
        self.assertEqual(self.v.series_renderers[0].data(), [[59, 59]])

    def test_contiguous(self):
        q = self.v.data_channel("a", mode="append", capacity=4, first_sequence=2)
        for i in [2, 4, 3, 6, 5]:
            self.assertTrue(q.post([[i, i]], sequence=i))
        APP.processEvents()
        self.assertEqual(q.status()["commits"], 1)
        self.assertEqual(self.v.series_renderers[0].data(), [[i, i] for i in range(3, 7)])
        self.assertEqual(self.v.data_status()["offsets"], {0: 2})
        self.v.update_series(0, {"showSymbol": False})
        self.assertFalse(q.status()["closed"])
        self.v.update_series(0, {"data": [[1, 2]]})
        self.assertTrue(q.status()["closed"])

    def test_bad_patch(self):
        q = self.v.data_channel("b", mode="patch")
        errors = []
        q.resync_requested.connect(errors.append)
        for i in [1, 2]:
            q.post({"base_revision": i-1, "revision": i,
                    "patch": {"start": 0, "end": 1, "rows": [[0, i, 1]]}}, sequence=i)
        APP.processEvents()
        self.assertTrue(errors[0]["resync"])
        self.assertEqual(self.v.series_renderers[1].data(), [[1, 0, 3]])

    def test_stale_and_close(self):
        q = self.v.data_channel(0, stale_ms=10)
        states = []
        q.stale_changed.connect(states.append)
        q.post([[1, 2]], sequence=1)
        # 并行运行时第一次调度可能晚于 60ms，等待断流信号本身。
        from time import monotonic
        deadline = monotonic() + 5
        while True not in states and monotonic() < deadline:
            QTest.qWait(10)
        self.assertIn(True, states)
        q.post([[2, 3]], sequence=2)
        APP.processEvents()
        self.assertIn(False, states)
        self.v.close()
        self.assertTrue(q.status()["closed"])
        self.assertFalse(q.post([[1, 3]], sequence=3))


if __name__ == "__main__":
    unittest.main(verbosity=2)
