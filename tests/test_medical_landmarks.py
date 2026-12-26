# -*- coding: utf-8 -*-
"""有方向的对应点、修订和缺端失效。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import numpy as np
from dataclasses import replace
from InstructionX_UIKit.medical import (
    DocumentRef, Geometry, FrameRef, SourceToken, LandmarkPair, MedicalError, SpatialMapping,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


token = SourceToken("test", 1)
frame = FrameRef(DocumentRef(token, "a"), np.ones((12, 12)), Geometry(np.eye(4), "LPS", "mm", "test"))
target = replace(frame, ref=replace(frame.ref, key="b"))
matrix = np.eye(4)
matrix[:3, 3] = (10, -2, 3)
mapping = SpatialMapping(frame.ref, target.ref, matrix, 7, confirmed=True)
pair = LandmarkPair("01", (1, 2, 3), (11, 0, 6))
assert pair.residual(frame, target, mapping)["distance"] == 0.
assert not pair.residual(frame, target, mapping.inverse())
assert not pair.residual(frame, target, replace(mapping, confirmed=False))
assert not pair.residual(frame, replace(target, geometry=Geometry()), mapping)
shifted = pair.update("right", (11, .75, 5), expected=0)
error = shifted.residual(frame, target, mapping)
assert error["distance"] == 1.25 and error["vector"] == (0., .75, -1.)
assert not shifted.update("left", None, expected=1).residual(frame, target, mapping)
assert pair.revision == 0 and pair.complete
rejects(lambda: shifted.update("left", (0, 0, 0), expected=0), "landmark.stale")
rejects(lambda: LandmarkPair("x", (np.nan, 3, 4)), "landmark.point")
rejects(lambda: SpatialMapping(frame.ref, target.ref, np.zeros((4, 4)), 7, True), "mapping.invalid")
print("通过：显式变换只应用一次、点对实际偏差与旧值清理")
