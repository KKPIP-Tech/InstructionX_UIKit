# -*- coding: utf-8 -*-
"""源域长度、面积、统计、映射和迁移失配。"""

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
from InstructionX_UIKit.medical import (
    DocumentRef, FrameRef, Geometry, SourceToken, image_annotation, measure_image,
    migrate_image_annotation, decode_annotations, encode_annotations, MedicalError,
)

ref = DocumentRef(SourceToken("shape", 0), "a", 2)
geo = Geometry(np.diag([.5, .8, 2, 1]), "LPS", "mm", "affine")
a = np.arange(-2048, 2048, dtype=np.int16).reshape(64, 64)
valid = np.ones_like(a, bool)
valid[8, 8] = False
frame = FrameRef(ref, a, geo, dimensions={"frame": 1}, slope=2, intercept=-100, valid=valid, unit="u")

import json

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



line = image_annotation(frame, "0", "line", [(1, 1), (21, 1)])
assert measure_image(frame, line)["value"] == 10.
shape = ((3, 4), (13, 4), (13, 14), (3, 14))
roi = image_annotation(frame, "1", "polygon", shape)
result = measure_image(frame, roi)
assert result["unit"] == "mm²" and abs(result["value"]-40.) < 1.e-6
assert result["perimeter"] == 26.
values = a[4:15, 3:14][valid[4:15, 3:14]]*2.-100
s = result["statistics"]
assert s["count"] == 120 and np.allclose([s["mean"], s["std"]], [values.mean(), values.std()])
for kind in ("ellipse", "rectangle"):
    item = image_annotation(frame, kind, kind, shape[::2])
    info = measure_image(frame, item)
    if kind == "ellipse":
        assert info["statistics"]["count"] == 80 and np.isclose(info["value"], np.pi*10.)
    else:
        assert info["statistics"] == s
ang = image_annotation(frame, "a", "angle", shape[:3])
assert measure_image(frame, ang)["value"] == 90.
no_geo = replace(frame, geometry=Geometry())
px = image_annotation(no_geo, "p", "line", line.anchors)
assert measure_image(no_geo, px)["unit"] == "px" and measure_image(no_geo, px)["value"] == 20.
rejects(lambda: measure_image(no_geo, line), "annotation.calibration")
rejects(lambda: measure_image(replace(frame, ref=replace(ref, revision=3)), roi), "annotation.source")
assert decode_annotations(encode_annotations((roi, line))) == (roi, line)
old = dict(schema="instructionx.annotation/1", id=line.key, revision=4,
           target=dict(source=ref.key, assetVersion="a", frameNumber=1),
           geometry=dict(space=line.space, axes=["column", "row"], kind="line", points=line.anchors),
           calibration=dict(source="PixelSpacing", rowColMm=[.8, .5]),
           result=dict(unit="mm", value=10., method="plane-distance/1"))
data = json.dumps(old).encode()
converted = migrate_image_annotation(data, frame, asset_version="a")
assert converted.revision == 4 and converted.anchors == line.anchors
assert converted.metadata["migration"]["source_schema"] == old["schema"]
rejects(lambda: migrate_image_annotation(data, frame, asset_version="b"), "annotation.source")
rejects(lambda: migrate_image_annotation(data.replace(b"/1", b"/2"), frame, asset_version="a"),
        "annotation.version")
assert data == json.dumps(old).encode()
print("通过 物理长度、角度、面积、掩码、标注往返与版本核对")
