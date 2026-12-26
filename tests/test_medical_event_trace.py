# -*- coding: utf-8 -*-
"""独立于桌面和样本的事件首显证据关联回归。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from tests.perf.medical_event_trace import EventTrace

def trace():
    return EventTrace("H05", "event", ("A", "B"), 1000, "generated", 1, 3000)

def row(slot, serial):
    return dict(targets={"H05": dict(slot=slot, version=serial)})

def run(visible):
    t = trace()
    for i in range(3):
        t.delivery(i, t.keys, 1000*i+15)
    updates = [row(None, 0), row(0, 1), row(1, 2), row(2, 3)]
    shown = t.presentations(updates, [(ts+10000, n) for ts, n in visible], 10000)
    assert len(t.inputs) == 6 and t.inputs[-1] == [2000, "B", 3, 2015, 2015]
    return t, shown

t, rows = run([(1, 0), (150, 1), (255, 1), (1105, 2), (3234, 3)])
assert not t.problems and [r[0] for r in rows] == [150, 1105, 3234]
assert rows[2] == [3234, 3, "H05", "H05-main", "generated", 1, "event", [["A", 3], ["B", 3]]]
t, rows = run([(150, 1), (2111, 3)])
assert t.problems and len(rows) == 2 and rows[1][-1][0] == ["A", 3]
t, rows = run([(150, 1), (2111, 3), (2301, 2)])
assert len(t.problems) == 2 and len(rows) == 2
t = EventTrace("D02", "patch", ("a", "b"), 100, "generated", 1, 300)
for i in range(3):
    t.delivery(i, (t.keys[i % 2],), i*100, i*100+7)
assert t.inputs[-1] == [200, "a", 2, 200, 207]
for bad in (lambda: t.delivery(2, ("b",), 215), lambda: trace().delivery(1, ("C",), 20),
            lambda: trace().delivery(0, ("A", "A"), 90), lambda: trace().delivery(0, ("B",), 90, 91)):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError("必须拒绝无效事件")
print("通过 逐键交付与首显、末帧排空、重复显示、掉帧、逆序与分区就绪计时")
