# -*- coding: utf-8 -*-
"""逐次显示证据和逐块首次显示的反例。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from tempfile import TemporaryDirectory
from tests.perf.medical_display import NS, first_display, match, metrics, timeline


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("应当拒绝无效关联")


def project_rows(rows, frames):
    with TemporaryDirectory() as directory:
        return match(rows, frames, NS, 100, 250, Path(directory) / "display.csv")


def present(t, dropped=False):
    return (1, t, .000006, 10., dropped, 8, 1, 0)


rows = [dict(begin=t, end=t+15, targets=dict(A=dict(version=v)))
        for t, v in [(30, 9), (60, 19), (100, 29), (130, 39), (160, 39), (190, 49)]]
frames = [present(t, dropped=t == 110) for t in [40, 70, 110, 140, 170, 200]]
events, issues = project_rows(rows, frames)
assert not issues and events == [(46, 0), (76, 1), (146, 3), (176, 4), (206, 5)]
# 预热和窗口清理阶段的空更新没有目标，也可能没有对应的系统帧。
empty = [*rows, dict(begin=218, end=222, targets={}), dict(begin=258, end=262, targets={})]
assert project_rows(empty, frames) == (events, [])
assert project_rows(empty, frames[:-1])[1]
first, visible = timeline(rows, events, "A", 100, 250)
assert first == [-24, 19] and visible == [[46, 39], [106, 49]]
stats = metrics(first, visible, 150)
assert stats["updates"] == 2 and stats["p95_ns"] == 60
assert stats["fps"] == 2*NS/150
assert project_rows(rows, frames[:3] + [present(129)] + frames[3:])[1]
assert project_rows(rows, frames[:2] + frames[3:])[1]
assert project_rows(rows, frames[:3] + [present(139)] + frames[3:])[1]
assert project_rows(rows, [*frames[:-1], (2, *frames[-1][1:])])[1]
assert project_rows(rows, [*frames[:-1], (*frames[-1][:-1], 5)])[1]
rejected(lambda: timeline(rows, events, "B", 100, 250))
rejected(lambda: project_rows([*rows, rows[-1]], frames))
print("通过 唯一交换链、严格区间、丢帧、重复版本、区域隔离与起止间隔")

discarded = [present(t, dropped=t in (110, 140)) for t in (40, 70, 140, 110, 170, 200)]
assert project_rows(rows, discarded) == ([(46, 0), (76, 1), (176, 4), (206, 5)], [])
assert project_rows(rows, discarded + [present(110, dropped=True)])[1]
assert project_rows(rows, [present(t) for t in (40, 70, 140, 110, 170, 200)])[1]
print("通过 异步回收的丢弃帧仅保留唯一关联，重复或已显示帧倒序仍拒收")

arrivals = [(19, 62, 67), (29, 98, 101), (39, 116, 133), (49, 160, 177)]
actual = first_display(first, visible, arrivals, 100, 250)
assert actual == [[19, -38, -33, -24], [29, -2, 1, 46], [39, 16, 33, 46], [49, 60, 77, 106]]
rejected(lambda: first_display(first, [[46, 10029]], arrivals, 100, 250))
rejected(lambda: first_display(first, visible, [*arrivals[:-1], (49, 160, 210)], 100, 250))
rejected(lambda: first_display(first, visible, arrivals, 100, NS))
print("通过 逐块首显、同帧合并、窗外覆盖拒收及尾部排空")
