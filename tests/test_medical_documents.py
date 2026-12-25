# -*- coding: utf-8 -*-
"""验证只读文档的几何、标定、换源与版本边界。"""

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
    Annotation, SourceToken, DocumentRef, Geometry, FrameRef, Volume, Mesh, MeshPatch,
    DisplayEvent, FieldTree, Measurement,
)


def reject(call):
    try:
        call()
    except (ValueError, TypeError):
        return
    raise AssertionError("应拒绝")


def main():
    ref = DocumentRef(SourceToken("k", 1), "item")
    g = Geometry(np.diag((2, 3, 4, 1)), "space", "mm", "external")
    assert np.array_equal(g.to_index(g.to_world((1, 2, 3))), [1, 2, 3])
    reject(lambda: Geometry().to_world((1, 2, 3)))
    reject(lambda: Geometry(np.zeros((4, 4))))
    frame = FrameRef(ref, [[1, 2]], g, valid=[[1, 0]], slope=-2, intercept=1)
    assert frame.probe(0, 0) == -1 and frame.probe(1, 0) is frame.probe(-1, 0) is None
    volume = Volume(ref, np.ones((2, 3, 4)), g)
    reject(lambda: volume.voxels.setflags(write=True))
    mesh = Mesh(ref, [[0, 0, 0]])
    reject(lambda: replace(mesh, faces=[[0, 0, 1]]))
    next_mesh = replace(mesh, ref=replace(ref, revision=1))
    patch = MeshPatch(ref, next_mesh)
    assert patch.apply(mesh) is next_mesh
    reject(lambda: patch.apply(next_mesh))
    reject(lambda: patch.apply(replace(mesh, partition="changed")))
    values = {"a": [0]}
    state = DisplayEvent(ref, values)
    values["a"][0] = 1
    assert state.values["a"] == (0,)
    change = DisplayEvent(next_mesh.ref, {"b": None}, full=False)
    assert change.merge(state).values == {"a": (0,), "b": None}
    reject(lambda: change.merge(None))
    reject(lambda: replace(change, ref=replace(ref, revision=2)).merge(state))
    reject(lambda: replace(change, ref=replace(ref, key="other")).merge(state))
    reject(lambda: FieldTree("a", span=(3, 2)))
    reject(lambda: Annotation(ref, "a", "x", (object(),)))
    reject(lambda: Measurement(ref, "distance", None, "mm"))
    print("[通过] 几何往返、未知标定、网格差分、字段冻结、事件版本与空测量")


if __name__ == "__main__":
    main()
