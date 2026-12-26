# -*- coding: utf-8 -*-
"""核对口扫分区差分的提交、超时、冻结、过期、恢复与资源边界。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from dataclasses import replace
import numpy as np
from InstructionX_UIKit.medical import Mesh, MeshPatch, DocumentRef, SourceToken, MedicalError
from InstructionX_UIKit.medical._mesh_feed import MeshFeed

token = SourceToken("feed", 6)


def part(key="p", revision=0, *, source=token, scale=1.):
    return Mesh(DocumentRef(source, key, revision), [[0, 0, 0], [3, 0, 0], [0, 4, 0]], [[0, 1, 2]],
                partition=key, scale=scale)


def patch(key="p", revision=1):
    return MeshPatch(part(key, revision-1).ref, part(key, revision))
def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



feed = MeshFeed(max_parts=6, max_bytes=480)
feed.reset([part(), part("q")])
assert feed.patch(patch(), ready=False, now=100, ttl_ms=20) == "pending"
assert feed.states()["p"]["pending"] == part(revision=1).ref
assert feed.patch(patch()) == "stale"
assert feed.commit("p", part(revision=2).ref) == "stale"
assert feed.commit("p", part(revision=1).ref, now=400) == "updated"
assert feed.states()["p"]["committed_ns"] == 400 and feed.states()["p"]["arrived_ns"] == 100
assert feed.expire(20_000_100) == ["p"] and feed.expire(20_000_101) == []
assert feed.patch(patch(revision=2)) == "snapshot"
assert feed.states()["q"]["state"] == "ready"
assert feed.snapshot(part(revision=2))
feed.freeze()
for i in range(3, 13):
    assert feed.patch(patch(revision=i)) == "updated"
assert feed.display["p"].mesh.ref.revision == 2 and feed.states()["p"]["latest"].revision == 12
assert feed.patch(patch(revision=11)) == "stale"
feed.follow()
assert feed.display["p"].mesh.ref.revision == 12
assert feed.patch(patch(revision=15)) == "snapshot"
assert not feed.snapshot(part(revision=14))
assert feed.snapshot(part(revision=15))
assert feed.patch(patch(revision=16), pose=np.diag([2, 1, 1, 1])) == "snapshot"
rejects(lambda: feed.snapshot(part(revision=16, scale=2.)), "mesh.calibration")
assert feed.snapshot(part(revision=16), pose=np.eye(4))
assert feed.patch(patch(revision=17), ready=False, now=0, ttl_ms=1) == "pending"
assert feed.commit("p", part(revision=17).ref, now=1_000_000) == "snapshot"
assert feed.states()["q"]["state"] == "ready"
feed.reset([part(source=SourceToken("feed", 7))])
assert feed.patch(patch()) == "stale"
assert not feed.snapshot(part(revision=20))
rejects(lambda: feed.reset([part(), part()]), "mesh.partition")
rejects(lambda: feed.reset([part(str(i)) for i in range(6)]), "mesh.limit")
assert len(feed.parts) == 1
print("[通过] L04 独立分区、提交前等待、重连、失联、变换冲突与冻结追帧")
