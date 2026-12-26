# -*- coding: utf-8 -*-
"""四维稀疏组合、冲突、缺失与跨源数据。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from InstructionX_UIKit.medical import DimensionAxis, DimensionIndex, DocumentRef, SourceToken, MedicalError

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def axis(key, n):
    return DimensionAxis(key, [str(i) for i in range(n)], spatial=key == "layer")


token = SourceToken("series", 1)
axes = axis("time", 40), axis("echo", 5), axis("b", 4), axis("layer", 50)
frames = { (t, e, b, s): DocumentRef(token, "item", fields=(t, e, b, s))
           for t in range(40) for e in range(5) for b in range(4) for s in range(50)}
idx = DimensionIndex(axes, frames, revision=6)
assert len(idx.records) == 40000 and idx.revision == 6 and idx.token == token
assert idx.resolve(dict(echo=0, b=1, layer=43, time=8)).fields == (8, 0, 1, 43)
p, q = (0, 0, 0, 0), (1, 1, 1, 1)
for data, code in (([4], "dimension.range"), (dict(time=1), "dimension.keys"),
                   ((40, 0, 0, 0), "dimension.range")):
    rejects(lambda: idx.resolve(data), code)
other = DocumentRef(SourceToken("series", 2), "other")
rejects(lambda: DimensionIndex(axes, {p: frames[p], q: other}), "dimension.source")
bad = DimensionIndex(axes, [(p, frames[p]), (p, frames[q])])
assert bad.resolve(p) is None and bad.resolve(q) is None
assert len(bad.candidates(p)) == 2 and not bad.candidates(q)
assert dict(idx.values(q)) == dict(echo=1, time=1, layer=1, b=1)
frames.clear()
assert len(idx.records) == 40000
print("通过 4 万组四维索引、冲突候选、缺帧和代次拒绝")
