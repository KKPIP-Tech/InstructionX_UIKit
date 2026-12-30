# -*- coding: utf-8 -*-
"""不依赖本机 Lean 的协议与真实操作回归。正式定理及双向回放由 run_lean.py 单独检验。"""

from contextlib import redirect_stderr, redirect_stdout
import importlib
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
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager
from tests import run_lean, run_lean_controls
from tests.formal.obligations import KNOWN, check_known, check_laws
from tests.formal.protocol import HEADER, Scenario, audit, audit_laws, compare, source, validate
from tests.perf.qt_window_check import checked_callbacks

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Protocol(unittest.TestCase):
    def test_audit(self):
        prefix = "'N.one' depends on axioms: [propext, Quot.sound]\n'N.two' does not depend on any axioms\n"
        output = HEADER + "[[1],[2],[3]]"
        names = ["N.one", "N.two"]
        theorems, _ = audit(names, prefix + output)
        self.assertEqual(theorems, {"N.one": ["propext", "Quot.sound"], "N.two": []})
        self.assertEqual(audit_laws(names, prefix), theorems)
        with self.assertRaises(ValueError):
            audit_laws(names, prefix + output)
        for bad in ("", output, prefix, prefix + prefix + output, prefix + output + "\n" + output,
                    prefix + "warning: xxx\n" + output, prefix.replace("N.two", "N.other") + output,
                    prefix.replace("propext", "sorryAx") + output,
                    prefix.replace("Quot.sound", "untrusted") + output):
            with self.subTest(line=bad), self.assertRaises(ValueError):
                audit(names, bad)

    def test_rejection_and_first_divergence(self):
        # 真实操作不能因模型不允许而消失。新旧状态最后相同也不能漏掉中间一次错误提交。
        real = [[1], [3], [2]]
        events = [[0], [2], [4]]
        compare("正常", events, real, real)
        with self.assertRaisesRegex(AssertionError, "未接纳"):
            compare("前提过严", events, real, None)
        with self.assertRaisesRegex(AssertionError, "第 2 步"):
            compare("已恢复", events, real, [[1], [1], [2]])
        with self.assertRaisesRegex(AssertionError, "长度"):
            compare("丢步骤", events, real, real[:-1])
        for invalid in ([], [[]], [[-1]], [[True]], [[1.0]], [["2"]], [1], None):
            with self.subTest(input=invalid), self.assertRaises(ValueError):
                validate(invalid)

    def test_declared_coverage(self):
        root = ROOT / "tests/formal"
        self.assertCountEqual(run_lean.MODELS, [p.stem for p in root.glob("*.lean")])
        for model in run_lean.MODELS:
            with self.subTest(model=model):
                data = (root / (model + ".lean")).read_bytes().decode("utf8")
                names, code = source(model, data)
                targets = ["IX"+model+"."+line.split()[-1] for line in data.splitlines()
                           if line.startswith("#print axioms ")]
                self.assertCountEqual(names, targets)
                check_laws(model, names)
                with self.assertRaisesRegex(ValueError, "定理清单"):
                    check_laws(model, names[:-1] + [names[0]])
                self.assertNotIn("\r\r\n", code)
                with self.assertRaises(ValueError):
                    source(model, data+"\ntheorem fake : False := by sorry\n")

    def test_controls_hit_the_intended_obligation(self):
        self.assertCountEqual(run_lean_controls.CONTROLS, run_lean.MODELS)
        for name, (before, after, key, _, _) in run_lean_controls.CONTROLS.items():
            body = (ROOT/"tests/formal"/(name + ".lean")).read_text(encoding="utf8")
            self.assertEqual(body.count(before), 1, name)
            self.assertNotEqual(before, after)
            self.assertIn(key, run_lean_controls.LAWS[name].split())
        text = "theorem first : True := by trivial\n\ntheorem goal : False := by decide"
        record = "Mutant.lean:3:5: error: unsolved goals\n'IX.goal' depends on axioms: [sorryAx]"
        verify = run_lean_controls.must_fail
        verify(text, "IX.goal", record, 1)
        for code, log in ((0, record), (1, record.replace(":3:", ":1:")),
                          (1, record.replace("sorryAx", "propext")),
                          (1, record + " unknown identifier"), (2, record)):
            with self.subTest(code=code, log=log), self.assertRaises(AssertionError):
                verify(text, "IX.goal", log, code)

    def test_known_limits(self):
        self.assertLessEqual(KNOWN.keys(), set(run_lean.MODELS))
        for name in run_lean.MODELS:
            module = importlib.import_module(f"tests.formal.{name.lower()}")
            cases = list(module.samples()) + list(getattr(module, "extended_samples", list)())
            check_known(name, cases)
            known = [c for c in cases if c.defect]
            with self.subTest(model=name), self.assertRaisesRegex(ValueError, "输入变化"):
                check_known(name, [*cases, Scenario("新问题", [[1]], "unreviewed")])
            for _, events in KNOWN.get(name, []):
                with self.subTest(model=name, events=events), self.assertRaisesRegex(ValueError, "输入变化"):
                    check_known(name, [c for c in cases if c.events != events])
            if known:
                changed = Scenario("名称相同但操作不同", [[999]], known[0].defect)
                for rows in (known[1:], [*known, known[0]], [changed, *known[1:]]):
                    with self.subTest(model=name), self.assertRaisesRegex(ValueError, "输入变化"):
                        check_known(name, rows)

    def test_no_false_success(self):
        # 缺少工具时仅原生脚本能继续。证明入口必须明确拒绝，不能降级为未经核实的通过。
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            with patch.object(run_lean, "ROOT", out), redirect_stderr(StringIO()), redirect_stdout(StringIO()):
                status = run_lean.main(["--lean", str(out/"missing"), "--allow-known"])
            self.assertEqual(status, 2)
            summary, = out.rglob("summary.json")
            report = json.loads(summary.read_bytes())
            self.assertEqual(report["exit"], 2)
            self.assertEqual(report["models"], {})
            self.assertIn("environment", report["errors"])


class Native(unittest.TestCase):
    def test_independent_scenarios(self):
        # 列出独立输入并直接跑真实组件。程序状态、真实效果和已知问题单独判断。
        with checked_callbacks():
            for name in run_lean.MODELS:
                adapter = importlib.import_module(f"tests.formal.{name.lower()}")
                scenarios = list(adapter.samples())
                self.assertTrue(scenarios)
                self.assertEqual(len(scenarios), len({s.name for s in scenarios}))
                for case in scenarios:
                    with self.subTest(model=name, action=case.name):
                        validate(case.events)
                        actual = adapter.observe(case.events)
                        validate(actual)
                        self.assertEqual(len(actual), len(case.events))
                        self.assertEqual(adapter.violation(actual), case.defect)


if __name__ == "__main__":
    unittest.main(verbosity=2)
