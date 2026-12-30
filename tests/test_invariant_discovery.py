# -*- coding: utf-8 -*-
"""首次由 Lean 搜索提出的场景。日常回放无需 Lean，严格模式直接断言使用契约。"""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import run_discovery
from tests.discovery import callbacks, notification, publishing

STRICT = __name__ == "__main__" and "--strict" in sys.argv


def outstanding(test):
    # 采样和已知形态验证均在 setUp。这里只包住最后一条契约断言。
    return test if STRICT else unittest.expectedFailure(test)


class DiscoveryProtocol(unittest.TestCase):
    def test_witness(self):
        actions = ("add", "reset")
        base = dict(exit=1, search=dict(labels=list(actions), trace=[1, 0], status="counterexample"),
                    proofs=["violationFound", "smallerSafe"], proven_depth=1,
                    candidate=dict(events=["reset", "add"], states=[[1], [1], [2]]))
        check = run_discovery.validate_witness
        self.assertEqual(check(base, actions, prove=True), base["candidate"])
        self.assertEqual(check(dict(base, proofs=["violationFound"]), actions, prove=False),
                         base["candidate"])
        for changed in [
            dict(exit=True), dict(exit=2), dict(proofs=[]), dict(proofs=["violationFound"]),
            dict(proven_depth=0), dict(proven_depth=True),
            dict(search=dict(base["search"], status="inconclusive")),
            dict(search=dict(base["search"], labels=["reset", "add"])),
            dict(search=dict(base["search"], trace=[True, 0])),
            dict(search=dict(base["search"], trace=[-1, 0])),
            dict(search=dict(base["search"], trace=[0, 1])),
            dict(candidate=dict(base["candidate"], states=[[1], [2]])),
            dict(candidate=dict(base["candidate"], states=[[1], [True], [2]])),
        ]:
            with self.subTest(change=changed), self.assertRaises(ValueError):
                check(dict(base, **changed), actions, prove=True)

    def test_repair_rejects_unproved_result(self):
        actions = ("add", "reset")
        base = dict(exit=0, search=dict(labels=list(actions), trace=[], status="bounded_clear"),
                    differences=[], additional_audits=["Subject.safe"])
        check = run_discovery.validate_repaired
        check(base, actions)
        for changed in [
            dict(exit=False), dict(exit=1), dict(exit=2), dict(additional_audits=[]),
            dict(differences=[dict(step=2)]),
            dict(search=dict(base["search"], status="inconclusive")),
            dict(search=dict(base["search"], labels=["reset", "add"])),
            dict(search=dict(base["search"], trace=[1])),
        ]:
            with self.subTest(change=changed), self.assertRaises(ValueError):
                check(dict(base, **changed), actions)

    def test_discovery_inputs(self):
        folder = Path(__file__).resolve().parent / "discovery"
        self.assertCountEqual(run_discovery.SOURCES, [p.stem for p in folder.glob("*.lean")])
        self.assertEqual(run_discovery.SOURCES.keys(), run_discovery.LAWS.keys())
        for model, laws in run_discovery.LAWS.items():
            body = (folder/(model+".lean")).read_text(encoding="utf-8")
            printed = ["Subject."+line.split()[-1] for line in body.splitlines()
                       if line.startswith("#print axioms ")]
            self.assertCountEqual(laws, printed)
        repairs = folder / "repaired"
        self.assertCountEqual(run_discovery.REPAIRS, [p.stem for p in repairs.glob("*.lean")])
        for model, laws in run_discovery.REPAIRS.items():
            body = (repairs/(model+".lean")).read_text(encoding="utf-8")
            self.assertIn("theorem safe : Safe model", body)
            self.assertCountEqual(laws, ["Subject."+line.split()[-1] for line in body.splitlines()
                                         if line.startswith("#print axioms ")])
        for adapter in (callbacks, notification, publishing):
            self.assertEqual(len(set(adapter.ACTIONS)), len(adapter.ACTIONS))
            self.assertTrue(adapter.samples())
        self.assertEqual(len(publishing.samples()), 20)
        for events in publishing.samples().values():
            self.assertEqual([events.count(step) for step in publishing.ACTIONS], [3, 3])

    def test_missing_tool_is_a_configuration_error(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)
            with (patch.object(run_discovery, "ROOT", out),
                  redirect_stderr(StringIO()), redirect_stdout(StringIO())):
                self.assertEqual(run_discovery.main(["--skill", str(out/"missing")]), 2)
            summary, = out.rglob("summary.json")
            info = json.loads(summary.read_bytes())
            self.assertIn("environment", info["errors"])
            self.assertEqual(info["models"], {})


class Controls(unittest.TestCase):
    def test_single_binding_and_shutdown(self):
        for events in (["refresh"], ["AA", "cancel", "refresh"], ["BA", "refresh"],
                       ["BB", "refresh"], ["toggleA", "refresh", "toggleA"]):
            with self.subTest(events=events):
                result = callbacks.observe(events)
                self.assertFalse(any(map(callbacks.violates, result["states"])))
                enabled = result["states"][-1][1]
                self.assertEqual(result["before"], dict(calls=["B"] if enabled else [], ambiguous=0))
                self.assertEqual(result["closed"][2:6], [0, 0, 0, 0])
                self.assertEqual(result["after"], dict(calls=[], ambiguous=0))

    def test_invalid_action_is_not_a_no_op(self):
        with self.assertRaisesRegex(ValueError, "无法回放"):
            callbacks.observe(["refresh", "unknown"])


class Reentrant(unittest.TestCase):
    def setUp(self):
        other = self._testMethodName == "test_disabled_during_install"
        listener = "AB" if other else "AA"
        result = callbacks.observe([listener, "refresh"])
        initial, armed, final = result["states"]
        self.assertEqual(initial, [1, 1, 1, 1, 1, 1, 0])
        self.assertEqual(armed, initial[:6] + [2 if other else 1])
        self.assertEqual(final[:2], [1, 0] if other else [0, 1])
        self.assertEqual(final[6], 0)
        self.assertEqual(result["closed"][:4], final[:2] + [0, 0])
        self.assertEqual(result["closed"][6], 0)
        self.values = {
            "test_unique_binding": (final[2:6], [0, 1, 0, 2], [0, 1, 0, 1]),
            "test_keyboard": (result["before"], dict(calls=[], ambiguous=1),
                              dict(calls=["B"], ambiguous=0)),
            "test_shutdown": ((result["closed"][4:6], result["after"]),
                              ([0, 1], dict(calls=["B"], ambiguous=0)),
                              ([0, 0], dict(calls=[], ambiguous=0))),
            "test_disabled_during_install": (final[2:6], [1, 1, 1, 1], [1, 0, 1, 0]),
        }
        if other:
            self.assertEqual(result["before"], dict(calls=[], ambiguous=0))
            self.assertEqual(result["closed"][4:6], [0, 0])
            self.assertEqual(result["after"], dict(calls=[], ambiguous=0))
        self.actual, observed, self.expected = self.values[self._testMethodName]
        self.assertIn(self.actual, (observed, self.expected), "实测已发生变化，请复查")

    @outstanding
    def test_unique_binding(self):
        self.assertEqual(self.actual, self.expected, "独立键只能有一份有效绑定")

    @outstanding
    def test_keyboard(self):
        self.assertEqual(self.actual, self.expected, "按一次 Ctrl+M 应当执行一次 B")

    @outstanding
    def test_shutdown(self):
        self.assertEqual(self.actual, self.expected, "关闭后应解除绑定且不能执行 B")

    @outstanding
    def test_disabled_during_install(self):
        self.assertEqual(self.actual, self.expected, "通知中已停用的 B 无需再绑定")


class ChannelControls(unittest.TestCase):
    def test_silence_and_manual_recovery(self):
        for events, expected in [
            (["sample", "silence", "sample"], [[1, 1], [2, 2]]),
            (["sample", "pause", "silence", "sample", "resume"], [[1, 1], [2, 2]]),
            (["auto", "sample", "silence", "manual", "sample", "sample", "resume"],
             [[1, 1], [2, 3]]),
        ]:
            with self.subTest(events=events):
                result = notification.observe(events)
                self.assertEqual(result["stale"], [True, False])
                self.assertEqual(result["applied"], expected)
                self.assertFalse(any(map(notification.violates, result["states"])))


class RecoverySignal(unittest.TestCase):
    def setUp(self):
        result = notification.observe(["sample", "auto", "silence", "sample"])
        self.assertEqual(result["stale"], [True, False])
        self.assertFalse(any(map(notification.violates, result["states"][:-1])))
        last = result["states"][-1]
        self.assertEqual(last[:8], [2, 0, 2, 0, 0, 1, 1, 2])
        self.assertEqual(last[9], 2)
        self.actual = result["applied"]
        self.expected = [[1, 1], [2, 2]]
        self.assertIn(self.actual, (self.expected, [*self.expected, [2, 2]]))

    @outstanding
    def test_callback_count(self):
        # 以按序号结算的宿主为判据。手册未单独承诺通知恰好一次，需和数据重复区分。
        self.assertEqual(self.actual, self.expected, "同一应用状态在自动恢复时通知两次")


class SaveControls(unittest.TestCase):
    def test_independent_publications(self):
        for order, final_owner in [("AAABBB", 2), ("BBBAAA", 1), ("AABBAB", 2), ("BBAABA", 1)]:
            with self.subTest(order=order):
                result = publishing.observe(["next"+who for who in order])
                self.assertEqual(result["drain"], [])
                self.assertEqual(result["final"], [3, 3, 0, final_owner, 1, 1, 0])
                self.assertFalse(any(map(publishing.violates, result["states"])))

    def test_all_interleavings(self):
        for label, events in publishing.samples().items():
            with self.subTest(label=label):
                states = publishing.observe(events)["states"]
                target, counts = 3, [0, 0]
                for event, row in zip(events, states[1:], strict=True):
                    idx = publishing.ACTIONS.index(event)
                    counts[idx] += 1
                    if counts[idx] == 2:
                        target = idx+1
                    staged = sum(i+1 for i, n in enumerate(counts) if n == 1)
                    self.assertEqual(row, [*counts, staged, target, *(int(n >= 2) for n in counts), 0])

    def test_infeasible_schedule(self):
        with self.assertRaisesRegex(ValueError, "三个阶段"):
            publishing.observe(["nextA"] * 4)


class SaveCleanup(unittest.TestCase):
    def setUp(self):
        results, wanted = [], []
        for first, second in [(1, 2), (2, 1)]:
            a, b = (publishing.ACTIONS[i-1] for i in (first, second))
            result = publishing.observe([a, a, b, a])
            initial, staged, replaced, pending, cleaned = result["states"]
            self.assertEqual(initial, [0, 0, 0, 3, 0, 0, 0])
            self.assertEqual(staged[2:4], [first, 3])
            self.assertEqual(replaced[2:4], [0, first])
            self.assertEqual(pending[2:4], [second, first])
            self.assertEqual(cleaned[3], first)
            self.assertEqual(result["drain"], [b, b])
            self.assertEqual(len(result["tail"]), 2)
            outcome = result["final"]
            self.assertEqual(outcome[:3], [3, 3, 0])
            results.append((cleaned[2], cleaned[-1], outcome[3], outcome[first+3], outcome[second+3]))
            wanted.append((second, 0, second, 1, 1))
        self.actual, self.expected = results, wanted

    def test_pending_write_survives(self):
        self.assertEqual(self.actual, self.expected, "已发布的一方不应在清理时删掉另一方的暂存内容")


if __name__ == "__main__":
    unittest.main(argv=[v for v in sys.argv if v != "--strict"], verbosity=2)
