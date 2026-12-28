# -*- coding: utf-8 -*-
"""逐图按虚拟采样时间回放整帧通道及双图宿主。这里仅验证数据语义，不计实显。"""

from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_worker

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def samples(p, ms):
    config = p.source(ms * .004)
    if p.entry.key == "timeline":
        config = config["options"][0]
    return {i: s for i, s in enumerate(config["series"]) if "data" in s}


def payload(p, ms):
    return {s["name"]: s["data"] for s in samples(p, ms).values()}


class Transport(unittest.TestCase):
    def check_frame(self, p, ms, seq, generation):
        expected = samples(p, ms)
        raw = p.widget.export_data()
        self.assertEqual(raw["lastFrame"], (seq, ms * 1_000_000, tuple(sorted(expected))))
        self.assertEqual(raw["generation"], generation)
        seen = set()
        for row in raw["series"]:
            i = row["sourceSeriesIndex"]
            self.assertIn(i, expected)
            self.assertEqual(row["sourceGeneration"], generation)
            np.testing.assert_equal(row["data"], expected[i]["data"])
            seen.add(i)
        self.assertEqual(seen, set(expected))

    def wait(self, q, seq, buffered=False):
        key = "buffered_sequence" if buffered else "visible_sequence"
        wait_for_worker(lambda: q.status()[key] == seq or q.status()["problem"], "逐图通道")
        state = q.status()
        self.assertFalse(state["problem"], state)
        self.assertEqual(state[key], seq)
        self.assertEqual((state["pending"], state["bytes"]), (0, 0))
        return state

    def channel(self, p):
        view = p.widget
        q = view.data_channel(max_batches=2)
        generation = q.status()["source_generation"]

        def post(seq, ms):
            return q.post(payload(p, ms), sequence=seq, timestamp_ns=ms * 1_000_000)

        self.assertTrue(post(1, 16))
        self.wait(q, 1)
        self.check_frame(p, 16, 1, generation)
        view.on_ui_deactivated()
        for n, accepted in ((2, True), (4, True), (3, False), (4, False), (5, True)):
            self.assertEqual(post(n, n * 16), accepted)
        APP.processEvents()
        state = q.status()
        self.assertEqual((state["pending"], state["merged"], state["rejected"]), (1, 2, 2))
        self.check_frame(p, 16, 1, generation)
        view.on_ui_activated()
        self.assertEqual(self.wait(q, 5)["commits"], 2)
        self.check_frame(p, 80, 5, generation)

        q.set_paused(True)
        for seq in (6, 7):
            self.assertTrue(post(seq, 80 + (seq - 5) * 200))
            state = self.wait(q, seq, buffered=True)
            self.assertGreater(state["buffered_bytes"], 0)
            self.assertEqual(state["visible_sequence"], 5)
            self.check_frame(p, 80, 5, generation)
        q.set_paused(False)
        after = self.wait(q, 7)
        self.assertEqual(after["commits"], 3)
        self.assertEqual((after["buffered_bytes"], after["frozen_bytes"]), (0, 0))
        self.check_frame(p, 480, 7, generation)
        self.assertTrue(post(8, 680))
        self.assertEqual(view.reset_data_source(), generation + 1)
        self.assertTrue(q.status()["closed"])
        self.assertFalse(post(9, 880))
        APP.processEvents()
        self.check_frame(p, 480, 7, generation)
        new = view.data_channel(max_batches=2)
        self.assertTrue(new.post(payload(p, 12), sequence=1, timestamp_ns=12_000_000))
        self.wait(new, 1)
        self.check_frame(p, 12, 1, generation + 1)
        view.close()
        self.assertTrue(new.status()["closed"])
        return dict(merged=after["merged"], rejected=after["rejected"], commits=after["commits"],
                    discarded=q.status()["discarded"], old=generation, new=generation + 1,
                    held=5, resumed=7, first=1)

    def pair(self, p):
        # 联动组合的版本和暂停由宿主持有，通过公开的 set_data 原子切换两张图。
        old = tuple(v.data_status()["generation"] for v in p.views)

        def check(ms, seq, generations):
            cfg = p.source(ms * .004)
            rows = [v.export_data()["series"][0] for v in p.views]
            self.assertEqual(tuple(r["sourceGeneration"] for r in rows), generations)
            self.assertEqual(rows[0]["revision"], seq)
            if p.entry.mode == "linked":
                self.assertEqual(rows[1]["revision"], seq)
                for row, opt in zip(rows, cfg):
                    np.testing.assert_equal(row["data"], opt["series"][0]["data"])
            else:
                section = p.widget.section()
                self.assertEqual((section["revision"], section["sourceGeneration"]), (seq, generations[0]))
                np.testing.assert_equal(rows[0]["data"], cfg["data"])
                values = np.asarray(rows[1]["data"], dtype=float)
                np.testing.assert_equal(values[:, 0], section["distance"])
                np.testing.assert_equal(values[:, 1], section["values"])

        for n, ok in ((1, True), (2, True), (4, True), (3, False), (4, False), (5, True)):
            ms = n * 16 if ok else 88
            self.assertEqual(p._submit(p.source(ms * .004), n, False), ok)
            check(ms if ok else 64, n if ok else 4, old)
        p.widget.on_ui_deactivated()
        latest = [p.source(t * .004) for t in (280, 480)][-1]
        check(80, 5, old)
        p.widget.on_ui_activated()
        self.assertTrue(p._submit(latest, 7, False))
        check(480, 7, old)
        new = p.widget.reset_data_source()
        self.assertEqual(new, tuple(i + 1 for i in old))
        check(480, 7, old)
        self.assertTrue(p._submit(p.source(.048), 1, False))
        check(12, 1, new)
        return dict(old=old, new=new, rejected=2, held=5, resumed=7, first=1)

    def test_entries(self):
        dest = os.environ.get("IX_CHART_EVIDENCE")
        if dest:
            Path(dest).mkdir(parents=True, exist_ok=True)
        log = (Path(dest) / "transport.jsonl").open("w", encoding="utf8") if dest else nullcontext()
        with checked_callbacks(), log as out:
            for entry in ENTRIES:
                with self.subTest(number=entry.number, key=entry.key):
                    p = Player(entry)
                    try:
                        result = self.channel(p) if len(p.views) == 1 else self.pair(p)
                        if out is not None:
                            row = dict(key=entry.key, number=entry.number, mode=entry.mode, **result)
                            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                    finally:
                        delete(p.widget)
                        APP.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
