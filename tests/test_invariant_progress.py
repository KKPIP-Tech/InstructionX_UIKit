# -*- coding: utf-8 -*-
"""独立核算交叠区间的回放统计，验证按批追加、宿主重入和任务重试。"""

from itertools import permutations, product
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import DotFlow, TraceSpan, TraceStats, TraceWaterfall
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ProgressContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())

    def test_trace_permutations(self):
        # 两层容器都故意声明极高费用与词元数。出现子项后不再计入自身。
        root = TraceSpan("root", "构建", 0, 8, kind="agent", cost=800, tokens_in=800)
        branch = TraceSpan("branch", "转换", 1, 7, "root", kind="agent", cost=600, tokens_in=600)
        a = TraceSpan("a", "首轮", 1, 5, "branch", kind="model", cost=8, tokens_in=8, tokens_out=4,
                      status="failed")
        b = TraceSpan("b", "并行", 3, 6, "root", kind="tool", cost=3, tokens_out=6)
        event = TraceSpan("event", "瞬时", 4, 4, "branch", cost=7, tokens_in=100)
        w = TraceWaterfall(reduced_motion=True)
        self.addCleanup(dispose, w)
        # 手算每个边界。4 秒结算瞬时项，5 秒才记失败。最后一项同时验证回退。
        cases = (
            TraceStats(0, 0, 0, 0, 0, 0, ""),
            TraceStats(1, 0, 0, 1, 0, 0, ""),
            TraceStats(3, 4, 6, 1, 1, 0, ""),
            TraceStats(4, 14, 111, 1, 1, 0, "event"),
            TraceStats(5, 17, 116, 1, 1, 1, "a"),
            TraceStats(6, 18, 118, 1, 1, 1, "a"),
            TraceStats(8, 18, 118, 1, 1, 1, "a"),
            TraceStats(2, 2, 3, 1, 0, 0, ""),
        )
        for order in permutations((branch, a, b, event)):
            keys = [s.span_id for s in order]
            with self.subTest(order=keys):
                w.set_spans([root])
                self.assertEqual(w.stats().cost, 800)
                w.append_spans(iter(order))
                self.assertEqual(w.stats(), cases[-2])
                # 同级保留输入顺序，父级先于自身全部后代。
                expected = ["root"]
                for key in keys:
                    if key in ("branch", "b"):
                        expected.append(key)
                    if key == "branch":
                        expected.extend(k for k in keys if k in ("a", "event"))
                self.assertEqual([s.span_id for s in w.spans()], expected)
                w.set_collapsed("branch", True)
                w.set_query("并行")
                for item in cases:
                    w.seek(item.duration)
                    self.assertEqual(w.stats(), item)
                w.clear_highlights()
                self.assertTrue(w.is_collapsed("branch"))
                self.assertEqual(w.stats(), cases[-1])

    def test_rejected_batch_then_retry(self):
        w = TraceWaterfall([TraceSpan("a", "首项", 0, 2)], reduced_motion=True)
        self.addCleanup(dispose, w)
        w.set_query("首")
        w.seek(1)
        updates = QSignalSpy(w.position_changed)
        second = TraceSpan("b", "新增", 2, 4, cost=10)
        original = w.spans(), w.stats(), w.duration(), w.position(), w.query()

        def broken():
            yield second
            raise RuntimeError("数据源中断")

        with self.assertRaisesRegex(RuntimeError, "数据源中断"):
            w.append_spans(broken(), follow=True)
        self.assertEqual((w.spans(), w.stats(), w.duration(), w.position(), w.query()), original)
        self.assertIsNone(w.span("b"))
        self.assertEqual(updates.count(), 0)
        w.append_span(second)
        self.assertEqual((w.duration(), w.position(), w.stats().cost), (4, 1, 0))
        self.assertEqual(updates.count(), 0)
        w.seek(4)
        self.assertEqual((w.stats().cost, w.query()), (10, "首"))
        self.assertEqual(updates.count(), 1)

    def test_progress_and_retry(self):
        flow = DotFlow(["甲", "乙", "丙", "丁", "戊", "己"], reduced_motion=True)
        self.addCleanup(dispose, flow)
        for layout, pause, restart in product(("stack", "timeline"), (False, True), range(5)):
            with self.subTest(layout=layout, pause=pause, restart=restart):
                flow.reset()
                flow.set_presentation(layout)
                flow.set_step(0)
                for index in range(4):
                    flow.set_paused(pause)
                    flow.set_progress(1., elapsed=index+1)
                    self.assertEqual((flow.status(), flow.current_step()), ("running", index))
                    flow.advance()
                flow.set_history_expanded(True)
                flow.set_progress(.5, elapsed=9)
                flow.fail("重试")
                flow.set_presentation("timeline" if layout == "stack" else "stack")
                self.assertTrue(flow.history_expanded())
                self.assertEqual((flow.current_step(), flow.progress(), flow.elapsed()), (4, .5, 9))
                self.assertEqual(flow.step_durations(), (1, 2, 3, 4, None, None))
                flow.set_step(restart, elapsed=7)
                self.assertEqual(flow.history_expanded(), restart > 3)
                for index in range(restart, 6):
                    flow.advance(elapsed=10 + index)
                expected = tuple(i+1 if i < restart else 10+i for i in range(6))
                self.assertEqual(flow.step_durations(), expected)
                self.assertEqual((flow.elapsed(), flow.status()), (sum(expected), "done"))
                with self.assertRaises(RuntimeError):
                    flow.advance()
                self.assertEqual(flow.step_durations(), expected)

    def test_reentrant_reset(self):
        flow = DotFlow(["甲", "乙"], reduced_motion=True)
        self.addCleanup(dispose, flow)
        states, progress = [], []
        flow.status_changed.connect(states.append)
        flow.progress_changed.connect(progress.append)
        flow.step_changed.connect(lambda i: flow.reset() if i == 1 else None)
        flow.set_step(1, progress=.75, elapsed=4)
        self.assertEqual((flow.current_step(), flow.status(), flow.progress()), (-1, "idle", 0))
        self.assertEqual(flow.step_durations(), (None, None))
        self.assertNotIn("running", states)
        self.assertNotIn(.75, progress)
        flow.set_step(0, progress=.5)
        self.assertEqual((states[-1], progress[-1]), ("running", .5))


if __name__ == "__main__":
    unittest.main(verbosity=2)
