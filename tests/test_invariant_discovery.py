# -*- coding: utf-8 -*-
"""Lean 主动发现与原生诊断后建模的场景。日常回放直接断言使用契约，严格模式另验真实定时器。"""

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
from tests.discovery import callbacks, handles, notification, publishing

STRICT = __name__ == "__main__" and "--strict" in sys.argv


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

        with self.assertRaisesRegex(AssertionError, "首次分歧.*第七条"):
            check(dict(base, exit=1, differences=[dict(name="第七条", step=2)]), actions)

    def test_standalone_engine(self):
        bundled = Path(__file__).resolve().parent / "discovery" / "engine"
        self.assertEqual(run_discovery.engine(), bundled / "find_invariant.py")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            scripts = root / "scripts"
            scripts.mkdir()
            for name in ("find_invariant.py", "InvariantSearch.lean", "Alternatives.lean"):
                with self.assertRaisesRegex(ValueError, name):
                    run_discovery.engine(root)
                (scripts/name).write_bytes((bundled/name).read_bytes())
            self.assertEqual(run_discovery.engine(root), scripts.resolve() / "find_invariant.py")

    def test_discovery_inputs(self):
        folder = Path(__file__).resolve().parent / "discovery"
        self.assertCountEqual(run_discovery.SOURCES, [p.stem for p in folder.glob("*.lean")])
        self.assertEqual(run_discovery.SOURCES.keys(), run_discovery.LAWS.keys())
        self.assertEqual(run_discovery.SOURCES.keys(), run_discovery.ORIGINS.keys())
        self.assertEqual(run_discovery.ORIGINS["Handles"], "native")
        self.assertEqual({name for name, origin in run_discovery.ORIGINS.items() if origin == "search"},
                         {"Callbacks", "Publishing", "Notification"})
        for model, laws in run_discovery.LAWS.items():
            body = (folder/(model+".lean")).read_text(encoding="utf-8")
            printed = ["Subject."+line.split()[-1] for line in body.splitlines()
                       if line.startswith("#print axioms ")]
            self.assertCountEqual(laws, printed)
        self.assertEqual(run_discovery.REPAIRS.keys(), run_discovery.SOURCES.keys())
        repairs = folder / "repaired"
        self.assertCountEqual(run_discovery.REPAIRS, [p.stem for p in repairs.glob("*.lean")])
        for model, laws in run_discovery.REPAIRS.items():
            body = (repairs/(model+".lean")).read_text(encoding="utf-8")
            self.assertIn("theorem safe : Safe model", body)
            self.assertCountEqual(laws, ["Subject."+line.split()[-1] for line in body.splitlines()
                                         if line.startswith("#print axioms ")])
        for adapter in (callbacks, handles, notification, publishing):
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


class ResourceRetirement(unittest.TestCase):
    def test_handle_does_not_return_on_next_allocation(self):
        from shiboken6 import delete, isValid
        from PySide6.QtGui import QRhi, QRhiBuffer, QRhiNullInitParams
        from InstructionX_UIKit.spatial.device import Resources

        device = QRhi.create(QRhi.Implementation.Null, QRhiNullInitParams())
        self.assertIsNotNone(device)
        self.addCleanup(delete, device)
        owner, other = Resources(), Resources()
        self.addCleanup(other.release)
        self.addCleanup(owner.release)
        usage = QRhiBuffer.UsageFlag.StorageBuffer
        live = other.buffer(device, usage, 128)
        retired = []
        for i in range(64):
            with self.subTest(generation=i):
                resource = owner.buffer(device, usage, 128)
                self.assertTrue(isValid(resource))
                self.assertEqual(owner.nbytes, 128)
                self.assertTrue(all(resource is not old for old in retired))
                retired.append(resource)
                owner.release()
                self.assertFalse(isValid(resource))
                owner.release()
                self.assertFalse(any(map(isValid, retired)))
                self.assertEqual(owner.nbytes, 0)
                self.assertFalse(owner.items)
                self.assertTrue(isValid(live))
                self.assertEqual(other.nbytes, 128)
        other.release()
        self.assertFalse(isValid(live))

    def test_dropping_source_invalidates_all_aliases(self):
        for key, events in handles.samples().items():
            with self.subTest(case=key):
                result = handles.observe(events)
                self.assertEqual(len(result["states"]), len(events) + 1)
                self.assertFalse(any(map(handles.violates, result["states"])))
        for x in ("A", "B"):
            with self.subTest(block=x):
                result = handles.observe(["upload"+x, "drop"+x])
                self.assertEqual(result["retired"], 2)
                self.assertEqual(result["states"][-1], [0, 0, 0, 0, 0])

    def test_resizing_drops_binding_only(self):
        result = handles.observe(["uploadA", "uploadB", "bindB", "bindA", "resize", "bindB",
                                  "dropA", "resize", "release", "release"])
        self.assertEqual(result["states"][4:], [
            [1, 1, 1, 1, 0], [1, 1, 0, 0, 0], [1, 1, 0, 1, 0], [0, 1, 0, 1, 0],
            [0, 1, 0, 0, 0], [0, 0, 0, 0, 0], [0, 0, 0, 0, 0],
        ])
        self.assertEqual(result["retired"], 7)
        with self.assertRaisesRegex(ValueError, "没有驻留块"):
            handles.observe(["uploadA", "bindB"])
        with self.assertRaisesRegex(ValueError, "未知资源事件"):
            handles.observe(["uploadA", "detach"])


class Controls(unittest.TestCase):
    def test_replay_without_listener_identity(self):
        rows = []
        for name in (callbacks.FIRST, callbacks.SECOND):
            events = callbacks.samples()[name]
            report = callbacks.observe(events)
            rows.append(dict(name=name, events=events, states=report["states"]))
        observed = callbacks.visible_traces(rows)
        a, b = observed
        self.assertEqual(a["events"], ["listen", "toggleA", "listen", "toggleA", "toggleB"])
        self.assertEqual(a["events"], b["events"])
        self.assertEqual(a["states"][-2], b["states"][-2])
        self.assertNotEqual(rows[0]["states"][-2], rows[1]["states"][-2])
        self.assertEqual(a["states"][-1], [1, 1, 1, 1, 1, 1])
        self.assertEqual(b["states"][-1], [0, 1, 0, 1, 0, 1])
        control = callbacks.splice_control(observed)
        self.assertEqual(control["states"][:-1], a["states"][:-1])
        self.assertEqual(control["states"][-1], b["states"][-1])
        self.assertNotEqual(control["states"], a["states"])
        self.assertNotEqual(control["states"], b["states"])
        with self.assertRaises(AssertionError):
            callbacks.splice_control([a, dict(b, states=a["states"])])
        with self.assertRaises(ValueError):
            callbacks.visible_traces(observed)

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
    def test_unique_binding(self):
        result = callbacks.observe(["AA", "refresh"])
        self.assertEqual(result["states"], [
            [1, 1, 1, 1, 1, 1, 0], [1, 1, 1, 1, 1, 1, 1], [0, 1, 0, 1, 0, 1, 0],
        ])

    def test_keyboard(self):
        result = callbacks.observe(["AA", "refresh"])
        self.assertEqual(result["before"], dict(calls=["B"], ambiguous=0))

    def test_shutdown(self):
        result = callbacks.observe(["AA", "refresh"])
        self.assertEqual(result["closed"], [0, 1, 0, 0, 0, 0, 0])
        self.assertEqual(result["after"], dict(calls=[], ambiguous=0))

    def test_disabled_during_install(self):
        result = callbacks.observe(["AB", "refresh"])
        self.assertEqual(result["states"][-1], [1, 0, 1, 0, 1, 0, 0])
        self.assertEqual(result["before"], dict(calls=[], ambiguous=0))
        self.assertEqual(result["closed"][4:6], [0, 0])
        self.assertEqual(result["after"], dict(calls=[], ambiguous=0))

    def test_host_sequence(self):
        for name, events in callbacks.samples().items():
            with self.subTest(sequence=name):
                result = callbacks.observe(events)
                self.assertFalse(any(map(callbacks.violates, result["states"])))
                calls = ["B"] if result["states"][-1][1] else []
                self.assertEqual(result["before"], dict(calls=calls, ambiguous=0))
                self.assertEqual(result["closed"][2:6], [0] * 4)
                self.assertEqual(result["after"], dict(calls=[], ambiguous=0))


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
    def test_callback_count(self):
        result = notification.observe(["sample", "auto", "silence", "sample"])
        self.assertEqual(result["stale"], [True, False])
        self.assertFalse(any(map(notification.violates, result["states"])))
        self.assertEqual(result["states"][-1], [2, 0, 2, 0, 0, 1, 1, 2, 2, 2])
        self.assertEqual(result["applied"], [[1, 1], [2, 2]])

    def test_each_applied_matches_export(self):
        for name, events in notification.samples().items():
            with self.subTest(sequence=name):
                result = notification.observe(events)
                self.assertFalse(any(map(notification.violates, result["states"])))
                expected = [[row[7], row[2]] for prev, row in zip(result["states"], result["states"][1:])
                            if prev[7] != row[7]]
                self.assertEqual(result["applied"], expected)

    if STRICT:
        def test_real_timer(self):
            result = notification.observe(["sample", "auto", "silence", "sample"], live=True)
            self.assertEqual(result["stale"], [True, False])
            self.assertEqual(result["applied"], [[1, 1], [2, 2]])
            self.assertFalse(any(map(notification.violates, result["states"])))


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
