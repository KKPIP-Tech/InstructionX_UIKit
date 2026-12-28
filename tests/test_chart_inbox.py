# -*- coding: utf-8 -*-
"""有界队列、采集线程、原始顺序及重连释放。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from InstructionX_UIKit.charts.inbox import Inbox
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Intake(unittest.TestCase):
    def test_reorder(self):
        queue = Inbox(mode="append", first_sequence=100)
        levels, delivered = [], []
        for seq in [100, 102, 101, 102, 105, 103, 104]:
            queue.post([[seq]], sequence=seq)
            delivered.extend(packet.sequence for packet in queue.drain())
            levels.append(queue.status()["last"])
        self.assertEqual(levels, [100, 100, 102, 102, 102, 103, 105])
        self.assertEqual(delivered, list(range(100, 106)))
        self.assertEqual(queue.status()["duplicate"], 1)

    def test_pressure(self):
        now = [50]
        q = Inbox(mode="patch", max_batches=2, max_bytes=2048, first_sequence=1,
                  max_gap_ms=8, clock=lambda: now[0])
        self.assertTrue(q.post([1], sequence=2))
        self.assertTrue(q.post([2], sequence=3))
        self.assertFalse(q.post([3], sequence=4))
        self.assertEqual(q.drain(), [])
        self.assertFalse(q.status()["resync"])
        now[0] += 9_000_000
        self.assertEqual(q.drain(), [])
        s = q.status()
        self.assertTrue(s["resync"])
        self.assertEqual((s["missing"], s["bytes"], s["pending"]), (1, 0, 0))
        self.assertFalse(q.post([3], sequence=1))
        q.reset(1)
        self.assertFalse(q.post([2], sequence=1, generation=s["generation"]))
        self.assertFalse(q.post(np.zeros(3000), sequence=1))
        self.assertTrue(q.post([1], sequence=1))

    def test_release(self):
        q = Inbox()
        a = np.asarray([[1, 2]])
        done = []
        def release(seq):
            done.append((seq, q.status()["pending"]))
        with self.assertRaises(ValueError):
            q.post(a, sequence=1, release=release)
        a.flags.writeable = False
        self.assertTrue(q.post(a, sequence=1, release=release))
        self.assertTrue(q.post(a, sequence=2, release=release))
        self.assertEqual(done, [(1, 1)])
        q.reset(close=True)
        self.assertEqual(done, [(1, 1), (2, 0)])
        self.assertFalse(q.post(a, sequence=3))

    def test_concurrent(self):
        q = Inbox()
        def producer(i):
            source = np.asarray([[i, i + 1]])
            q.post(source, sequence=i, timestamp_ns=i)
            source[:] = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(producer, range(200)))
        snapshot, = q.drain()
        self.assertEqual(snapshot.payload.tolist(), [[199, 200]])
        self.assertLessEqual(q.status()["pending"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
