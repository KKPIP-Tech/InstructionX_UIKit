# -*- coding: utf-8 -*-
"""连续采集期间保留读数与导出，窗口淘汰、更换来源及异常必须可追溯。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import T
import numpy as np

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def line(self, data=None):
        w = self.view({"animation":False, "series":[dict(name="A", type="line",
                       data=[1.,2.,3.] if data is None else data)]})
        w.on_ui_activated()
        return w

    def test_stale_callback_resumes_append_or_closes(self):
        from time import monotonic_ns
        from unittest.mock import patch
        from InstructionX_UIKit.charts import channel
        from tests.perf.qt_window_check import checked_callbacks

        for close in (False, True):
            with self.subTest(close=close), checked_callbacks():
                w = self.line()
                q = w.data_channel("A", mode="append", capacity=4, first_sequence=1, stale_ms=5000)
                calls, changes = [], []
                def respond(stale):
                    changes.append(stale)
                    if close and not stale:
                        q.close()
                    else:
                        q.set_paused(stale)
                q.stale_changed.connect(respond)
                q.applied.connect(lambda s: calls.append((s["commits"], s["visible_sequence"])))
                now = monotonic_ns()
                with (patch.object(channel, "monotonic_ns", lambda: now),
                      patch.object(q._inbox, "_clock", lambda: now)):
                    self.assertTrue(q.post(np.array([4.]), sequence=1))
                    APP.processEvents()
                    now += 6_000_000_000
                    q._timeout()
                    self.assertTrue(q.post(np.array([5.]), sequence=2))
                    self.assertTrue(q.post(np.array([6.]), sequence=3))
                    APP.processEvents()
                    self.assertEqual(changes, [True, False])
                    self.assertEqual(q.status()["closed"], close)
                    self.assertEqual(calls, [(1, 1)] if close else [(1, 1), (2, 3)])
                    if not close:
                        self.assertEqual(q.status()["commits"], 2)
                        np.testing.assert_array_equal(w.series_renderers[0].data(), [3., 4., 5., 6.])
                        self.assertTrue(q.post(np.array([7.]), sequence=4))
                        APP.processEvents()
                        self.assertEqual(calls, [(1, 1), (2, 3), (3, 4)])

    def test_follow_and_freeze(self):
        w = self.line()
        q = w.data_channel("A", mode="append", capacity=4, first_sequence=1, max_batches=3)
        commits, released = [], []
        q.applied.connect(commits.append)
        q.post(np.array([4.]), sequence=1, timestamp_ns=800)
        APP.processEvents()
        q.set_paused(True)
        before = w.export_data()
        for i in range(2,101):
            buf = np.array([i+3.])
            buf.setflags(write=False)
            self.assertTrue(q.post(buf, sequence=i, timestamp_ns=800+i, release=released.append))
            APP.processEvents()
            buf.setflags(write=True)
            buf[:] = -1234.
        s = q.status()
        self.assertEqual(released, list(range(2,101)))
        self.assertEqual(s["commits"], 1)
        self.assertEqual(s["visible_sequence"], 1)
        self.assertEqual(s["visible_sample_ns"], 800)
        self.assertEqual(s["buffered_sequence"], 100)
        self.assertEqual(s["buffered_rows"], 4)
        self.assertEqual(s["pending_retired_rows"], 99)
        self.assertTrue(0 < s["buffered_bytes"] < 1024)
        self.assertGreater(s["frozen_bytes"], 0)
        self.assertGreater(s["visible_age_ns"], s["age_ns"])
        self.assertTrue(s["history_expired"])
        np.testing.assert_equal(w.export_data(), before)
        q.post(np.array([104.]), sequence=101, timestamp_ns=901)
        q.set_paused(False)
        APP.processEvents()
        self.assertEqual(q.status()["retired_rows"], 100)
        self.assertEqual(q.status()["buffered_bytes"], 0)
        self.assertEqual(w.data_status()["offsets"], {0:100})
        self.assertEqual(w.data_status()["revisions"], {0:101})
        self.assertEqual(w.series_renderers[0].data(), [101.,102.,103.,104.])
        self.assertEqual([x["visible_sequence"] for x in commits], [1,101])

    def test_partial_waterfall(self):
        w = self.view({"animation":False, "series":[dict(name="test", type="waterfall",
            data=[dict(kind="start",value=40), dict(kind="delta",value=5)])]})
        w.on_ui_activated()
        q = w.data_channel(0,mode="append",capacity=2)
        q.set_paused(True)
        for i in range(1,6):
            q.post([dict(kind="delta",value=i)],sequence=i)
            APP.processEvents()
            self.assertEqual(q.status()["history_expired"], i>=2)
        w.on_ui_deactivated()
        q.set_paused(False)
        self.assertNotIn("opening", w.option()["series"][0])
        w.on_ui_activated()
        self.assertEqual(w.option()["series"][0]["opening"], 51)
        self.assertEqual(w.data_status()["offsets"], {0:5})

    def test_source_and_conflict(self):
        w = self.line()
        q = w.data_channel(0, mode="append",capacity=3)
        q.set_paused(True)
        q.post([4.],sequence=1)
        APP.processEvents()
        w.set_series_data(0,[99.,98.],revision=12)
        q.set_paused(False)
        self.assertEqual(q.status()["problem"],"history-replaced")
        self.assertEqual(w.option()["series"][0]["data"],[99.,98.])
        w.reset_data_source()
        q = w.data_channel(0, mode="append",capacity=4)
        q.set_paused(True)
        for i in range(1,4):
            q.post([float(i)],sequence=i)
            APP.processEvents()
        self.assertTrue(q.status()["history_expired"])
        q.set_paused(False)
        self.assertEqual(w.option()["series"][0]["data"],[1.,2.,3.])
        self.assertEqual(w.data_status()["offsets"],{0:0})
        q.set_paused(True)
        q.post([4.],sequence=4)
        APP.processEvents()
        w.reset_data_source()
        q.set_paused(False)
        self.assertEqual(q.status()["buffered_bytes"],0)
        self.assertFalse(q.status()["paused"])
        self.assertEqual(w.option()["series"][0]["data"],[1.,2.,3.])

    def test_snapshot_groups(self):
        w = self.view(dict(animation=False, series=[dict(type="line",name=k,
                      frameGroup="ab",data=[1.,2.]) for k in ("a","b")]))
        w.on_ui_activated()
        q = w.data_channel()
        q.set_paused(True)
        for i in range(3,22):
            q.post(dict(a=[i,i+1],b=[10,i]),sequence=i,timestamp_ns=i*50)
            APP.processEvents()
        self.assertIsNone(w.data_status()["lastFrame"])
        q.set_paused(False)
        self.assertEqual(w.data_status()["lastFrame"],(21,1050,(0,1)))
        self.assertEqual(q.status()["commits"],1)
        self.assertEqual(w.option()["series"][0]["data"],[21,22])
        self.assertEqual(w.option()["series"][1]["data"],[10,21])

    def test_patches_and_budget(self):
        w = self.line()
        q = w.data_channel(0,mode="patch",first_sequence=1)
        q.set_paused(True)
        for i in [1,3,2]:
            q.post(dict(base_revision=i-1,revision=i,
                        patch=dict(start=i-1,end=i,rows=[i+20.])),sequence=i)
            APP.processEvents()
        self.assertEqual(w.option()["series"][0]["data"],[1.,2.,3.])
        q.set_paused(False)
        self.assertEqual(w.option()["series"][0]["data"],[21.,22.,23.])
        self.assertEqual(w.data_status()["revisions"],{0:3})
        w = self.line(list(range(100)))
        q = w.data_channel(0,mode="append",capacity=100,max_bytes=256)
        q.set_paused(True)
        self.assertTrue(q.post([101],sequence=1))
        APP.processEvents()
        self.assertEqual(q.status()["problem"],"history-over-budget")
        self.assertEqual(q.status()["buffered_bytes"],0)
        self.assertTrue(q.status()["resync"])
        q.set_paused(False)
        self.assertEqual(w.option()["series"][0]["data"],list(range(100)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
