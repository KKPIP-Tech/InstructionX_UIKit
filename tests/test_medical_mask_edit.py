# -*- coding: utf-8 -*-
"""编辑工作集、擦除限定、稀疏差异、分数权重和只读语义。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import numpy as np
from InstructionX_UIKit.medical import (
    FrameRef, Volume, DocumentRef, SourceToken, Geometry, MedicalError, Segment, Segmentation, MaskEdits,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


ref = DocumentRef(SourceToken("seg", 1), "mask", revision=3)
a = np.zeros((7, 9, 11), np.int16)
a[1, 3, 5] = 7
grid = Volume(ref, a, Geometry(np.diag((2., .5, 3., 1.)), "LPS", "mm", "test"))
seg = Segment(7, "test")
mask = Segmentation(grid, (seg, Segment(500, "other")))
e = MaskEdits(mask, history=3, history_bytes=128)
assert e.state()["working_bytes"] == a.size*2
points = [(5, 3, 1), (2, 2, 2), (5, 3, 1)]
first = e.paint(points, 500, expected=3)
assert first.bounds == ((2, 6), (2, 4), (1, 3)) and first.revision == 4
assert tuple(first.before) == (7, 0) and tuple(first.after) == (500, 500)
assert not first.after.flags.writeable and not first.indices.flags.writeable
assert not e.paint(points, 7, expected=4, erase=True)
assert e.statistics(500)["count"] == 2 and np.isclose(e.statistics(500)["volume_mm3"], 6.)
snapshot = e.snapshot()
assert snapshot.grid.ref.revision == 4 and snapshot.samples[1, 3, 5] == 500 and grid.voxels[1, 3, 5] == 7
assert e.undo().action == "undo" and e.value((5, 3, 1)) == 7
assert e.redo().action == "redo" and e.value((5, 3, 1)) == 500
assert e.paint(points, 500, expected=6, erase=True).after.sum() == 0
rejects(lambda: e.paint(points, 7, expected=6), "mask.stale")
rejects(lambda: e.paint([(999, 0, 1)], 7, expected=7), "mask.bounds")
rejects(lambda: e.paint(points, 1, expected=7), "mask.segment")
rejects(lambda: e.paint(np.argwhere(a == 0)[:100, ::-1], 7, expected=7), "mask.history")
for i in range(11):
    e.paint([(i, 0, 1)], 7, expected=e.revision)
assert e.state()["undo"] == 3 and e.state()["bytes"] <= 128
rejects(lambda: MaskEdits(mask, capacity=20), "mask.capacity")
f = FrameRef(ref, np.zeros((20, 20), np.uint8), grid.geometry)
for mode in ("PROBABILITY", "OCCUPANCY"):
    edits = MaskEdits(Segmentation(f, (seg,), "fractional", 100, mode))
    edits.paint([(2, 2, 0)], 7, expected=3, code=65)
    assert edits.snapshot().samples[2, 2] == 65 and edits.statistics(7)["weight"] == .65
    assert edits.statistics(7)["area_mm2"] == (.65 if mode == "OCCUPANCY" else None)
    rejects(lambda: edits.paint(points, 7, expected=4, code=255), "mask.bounds")
    rejects(lambda: edits.paint([(2, 2, 0)], 7, expected=4, code=255), "mask.value")
print("通过：局部编辑、修订过期、整网格定量、双向差异、概率隔离及历史上限")
