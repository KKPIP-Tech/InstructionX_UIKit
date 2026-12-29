# -*- coding: utf-8 -*-
"""图表收件箱的全排列、临界时刻、跨代竞争与借用释放。"""

from itertools import permutations
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from InstructionX_UIKit.charts.inbox import Inbox
from tests._worker import in_worker


class InboxContracts(unittest.TestCase):
    def test_every_arrival_order(self):
        """每步取出最长连续前缀，重复包永远不能替换原内容或交出所有权。"""
        for mode in ("append", "patch"):
            for order in permutations(range(10, 15)):
                with self.subTest(mode=mode, order=order):
                    box = Inbox(mode=mode, first_sequence=10, clock=lambda: 0)
                    seen, packets, released, refused = set(), [], [], []
                    for seq in order:
                        self.assertTrue(box.post([seq], sequence=seq, release=released.append))
                        self.assertFalse(box.post([-1], sequence=seq, release=refused.append))
                        seen.add(seq)
                        ready = box.drain()
                        packets.extend((p.sequence, p.payload[0]) for p in ready)
                        box.release(ready)
                        # 首个未到的序号划定前缀，独立于收件箱内部的 next 指针。
                        stop = min(set(range(10, 16)) - seen)
                        self.assertEqual(packets, [(i, i) for i in range(10, stop)])
                        self.assertEqual(released, list(range(10, stop)))
                        self.assertEqual(box.status()["pending"], len(seen) - len(packets))
                    self.assertFalse(box.post([0], sequence=10, release=refused.append))
                    self.assertEqual(refused, [])
                    state = box.status()
                    self.assertEqual((state["accepted"], state["rejected"], state["bytes"]), (5, 6, 0))
                    self.assertEqual(box.drain(), [])

    def test_gap_cutoff_and_recovery(self):
        """同一时刻先补号或先取包应有可重复的不同结果，过期只结算一次。"""
        for offset, fill_first in ((-1, False), (0, False), (1, False), (0, True)):
            with self.subTest(offset=offset, fill_first=fill_first):
                now = 123
                box = Inbox(mode="append", first_sequence=10, max_gap_ms=2, clock=lambda: now)
                released = []
                generation = box.status()["generation"]
                for seq in (15, 11, 13):
                    self.assertTrue(box.post([seq], sequence=seq, release=released.append))
                now += 2_000_000 + offset
                if fill_first:
                    self.fill(box, released)
                ready = box.drain()
                expired = offset >= 0 and not fill_first
                self.assertEqual(box.status()["resync"], expired)
                if expired:
                    self.assertEqual(ready, [])
                    self.assertEqual(box.status()["missing_ranges"], ((10, 11), (12, 13), (14, 15)))
                    self.assertFalse(box.post([10], sequence=10, release=released.append))
                    self.assertEqual(box.drain(), [])
                    self.assertEqual(box.status()["missing"], 3)
                    self.assertCountEqual(released, [11, 13, 15])
                    self.assertNotEqual(box.reset(10), generation)
                    self.assertFalse(box.post([10], sequence=10, generation=generation))
                    self.assertEqual(box.status()["missing_ranges"], ())
                    self.assertTrue(box.post([10], sequence=10))
                    self.assertEqual([p.sequence for p in box.drain()], [10])
                else:
                    if not fill_first:
                        self.assertEqual(ready, [])
                        self.fill(box, released)
                        ready = box.drain()
                    self.assertEqual([p.sequence for p in ready], list(range(10, 16)))
                    self.assertEqual(released, [])
                    box.release(ready)
                    self.assertEqual(released, list(range(10, 16)))
                self.assertEqual(box.status()["bytes"], 0)

    def fill(self, box, released):
        for seq in (10, 12, 14):
            self.assertTrue(box.post([seq], sequence=seq, release=released.append))

    def test_reset_during_post(self):
        """在生产者已取得代号、尚未完成入队时换源。被拒绝的包不能签收或释放。"""
        for close in (False, True):
            with self.subTest(close=close):
                released, generations = [], []

                def clock():
                    # 第一次读接收时间时，在另一线程完成换源后才让原投递继续。
                    if not generations:
                        generations.append(in_worker(lambda: box.reset(1, close=close), timeout=5))
                    return 999

                box = Inbox(clock=clock)
                initial = box.status()["generation"]
                self.assertFalse(box.post([9], sequence=9, release=released.append))
                self.assertEqual(len(generations), 1)
                self.assertNotEqual(initial, generations[0])
                self.assertEqual(released, [])
                self.assertEqual(box.status()["pending"], 0)
                self.assertEqual(box.post([1], sequence=1), not close)
                self.assertEqual([p.sequence for p in box.drain()], [] if close else [1])

    def test_release_can_post_new_snapshot(self):
        """覆盖时宿主从释放回调中立即再投递，不能持锁回调或覆盖最新快照。"""
        box = Inbox(clock=lambda: 0)
        released = []

        def replace():
            def accept(seq):
                released.append(seq)
                if seq == 1:
                    self.assertTrue(box.post([3], sequence=3, release=accept))
            self.assertTrue(box.post([1], sequence=1, release=accept))
            self.assertTrue(box.post([2], sequence=2, release=accept))
            ready = box.drain()
            self.assertEqual([p.sequence for p in ready], [3])
            box.release(ready)
            box.reset(close=True)

        in_worker(replace)
        self.assertEqual(released, [1, 2, 3])
        self.assertEqual(box.status()["pending"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
