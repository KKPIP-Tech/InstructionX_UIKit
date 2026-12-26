# -*- coding: utf-8 -*-
"""比对公开计划、控件工厂、信号、格式测试入口和动态场景，无需本地交接包。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from collections import Counter
import re

from PySide6.QtCore import Signal
from InstructionX_UIKit import medical
from tools.medical_factories import ENTRIES
from tests.medical_scope import COMPONENT_TESTS, FORMAT_TESTS, profile_tests
from tests.perf.medical_event_scenes import scenarios
from tests.perf.medical_scenes import builders


def unique(rows, count):
    index = {key: rest for key, *rest in rows}
    assert len(index) == len(rows) == count, (count, len(rows), Counter(row[0] for row in rows))
    return index


plan = (ROOT/"docs/superpowers/plans/2026-12-25-medical.md").read_text("utf-8")
components = unique(re.findall(
    r"^\| ([A-Z]\d\d) [^|\n]+? `(\w+)` \| (T\d+) [^|\n]+\|[^|\n]+\|[^|\n]+`(\w+)`", plan, re.M), 39)
families = unique(re.findall(r"^\| (F\d\d) [^|\n]+\| ([^|\n]+) \|", plan, re.M), 30)
profiles = unique(re.findall(r"\b(F\d\d\.\d+) (T\d+) ", plan), 129)
tasks = unique(re.findall(
    r"^\| (T\d+) [^|\n]+\| [^|\n]+\| ([^|\n]+) \| (\d+) \|", plan, re.M), 28)
assert set(components) == set(COMPONENT_TESTS) == set(ENTRIES)
assert set(families) == set(FORMAT_TESTS)
assert set(profiles) == set(profile_tests())
assert set(tasks) == {f"T{i:02d}" for i in range(28)}
for key, (api, task, signal) in components.items():
    assert ENTRIES[key][0] == api and api in medical.__all__, (key, api)
    assert isinstance(getattr(getattr(medical, api), signal), Signal), (api, signal)
    assert task in tasks
for task, (members, count) in tasks.items():
    expected = set() if members == "—" else set(members.split("、"))
    assert expected == {k for k, (_, t, _) in components.items() if t == task}, task
    assert int(count) == sum(t == task for t, in profiles.values()), task

for task, ui, formats in (("T15", 17, 28), ("T23", 36, 99), ("T27", 39, 129)):
    assert sum(t <= task for _, t, _ in components.values()) == ui
    assert sum(t <= task for t, in profiles.values()) == formats
    print(task, "计划累计", ui, "个组件、", formats, "个格式子项")

links = set()
for family, (targets, groups) in FORMAT_TESTS.items():
    names = targets.split()
    assert names and len(names) == len(set(names)) and set(names) <= components.keys(), family
    assert re.findall(r"F\d+\.\d+", families[family][0]) == [
        f"{family}.{i:02d}" for i in range(1, len(groups)+1)], family
    links.update((family, name) for name in names)
assert len(links) == 97 and ("F15", "X01") in links
for target, tests in (COMPONENT_TESTS | profile_tests()).items():
    assert tests.strip(), target
    for name in tests.split():
        assert re.fullmatch(r"[a-z0-9_]+", name)
        assert (ROOT/"tests"/f"test_medical_{name}.py").is_file(), (target, name)
# 连续波形单独记录首次可见样本时间，不计入普通帧场景。
assert set(builders) == components.keys() - {"W01", "W02"}
assert set(scenarios) == set("I01 I04 A03 D02 D03 W04 W05 H03 H05 H06".split())
assert all(callable(builder) for builder in (*builders.values(), *scenarios.values()))
print("通过 公开入口、信号、格式编号、97 处消费关系及脚本定位。未由此判定格式、设备或性能通过。")
