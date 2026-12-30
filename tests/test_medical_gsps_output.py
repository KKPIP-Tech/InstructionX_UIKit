# -*- coding: utf-8 -*-
"""灰阶显示状态新建、原件保留和独立检查。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from struct import pack

import numpy as np

from InstructionX_UIKit.medical import (
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, read_dicom, read_dicom_frame,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

def element(tag, vr, data, *, implicit=False):
    if vr in ("US", "SS", "UL") and type(data) is int:
        data = pack({"US": "<H", "SS": "<h", "UL": "<I"}[vr], data)
    if isinstance(data, str):
        data = data.encode()
    if len(data) % 2:
        data += b"\x00" if vr in ("UI", "OB") else b" "
    prefix = pack("<HH", tag >> 16, tag & 65535)
    if implicit:
        return prefix+pack("<I", len(data))+data
    size = (b"\0\0"+pack("<I", len(data)) if vr in ("SQ", "OW", "OB", "OV", "UN", "UT")
            else pack("<H", len(data)))
    return prefix+vr.encode()+size+data


def item(data):
    return pack("<HHI", 0xfffe, 0xe000, len(data)) + data


def part10(body, syntax="1.2.840.10008.1.2.1"):
    return bytes(128)+b"DICM"+element(0x00020010, "UI", syntax)+body





from dataclasses import replace
from InstructionX_UIKit.medical import (
    DocumentRef, FrameRef, Geometry, DisplayGraphic, PresentationState, read_gsps,
)

token = SourceToken("presentation", 2)
storage = "1.2.840.10008.5.1.4.1.1.4"
y, x = np.indices((144, 184))
base = FrameRef(DocumentRef(token, "1.2.96", parser="DICOM", fields=(2,)), (x+y).astype("u2"),
                Geometry(np.eye(4), "LPS", "mm", "spacing"),
                dict(series="1.2.95", storage=storage, frame=2, frames=3), photometric="MONOCHROME2")


def presentation(*, implicit=False, n=2, flip="Y", angle=90, br=(165, 129), anchor=(.82, .21),
                 mode="SCALE TO FIT", lut="IDENTITY", extra=False):
    def e(tag, vr, data):
        return element(tag, vr, data, implicit=implicit)

    def seq(tag, *parts):
        return e(tag, "SQ", b"".join(item(p) for p in parts))

    def coord(tag, pair):
        return e(tag, "FL", pack("<2f", *pair))

    def graphic(kind, *points, unit="PIXEL", fill="N"):
        f = [v for p in points for v in p]
        return (e(0x00700020, "US", 2)+e(0x00700021, "US", len(points))
                +e(0x00700022, "FL", pack("<"+"f"*len(f), *f))+e(0x00700023, "CS", kind)
                +e(0x00700005, "CS", unit)+e(0x00700024, "CS", fill))

    def txt(value, pos, units):
        return (e(0x00700006, "ST", value)+e(0x00700004, "CS", units)
                +coord(0x00700014, pos)+e(0x00700015, "CS", "Y"))

    target = (e(0x00081150, "UI", storage)+e(0x00081155, "UI", "1.2.96")
              +e(0x00081160, "IS", str(n)))
    refs = seq(0x00081140, target)
    data = e(0x00080016, "UI", "1.2.840.10008.5.1.4.1.1.11.1")+e(0x00080018, "UI", "1.2.99")
    data += seq(0x00081115, e(0x0020000E, "UI", "1.2.95")+refs)
    data += seq(0x00283110, refs+e(0x00281050, "DS", "144.5")+e(0x00281051, "DS", "200"))
    data += e(0x00700042, "US", angle)+e(0x00700041, "CS", flip)+e(0x20500020, "CS", lut)
    area = e(0x00700052, "SL", pack("<ii", 21, 16))+e(0x00700053, "SL", pack("<ii", *br))
    area += e(0x00700100, "CS", mode)+e(0x00700101, "DS", ".5\\.5")
    if mode == "MAGNIFY":
        area += e(0x00700103, "FL", pack("<f", 2.))
    data += seq(0x0070005A, refs+area)
    name = e(0x00700002, "CS", "REVIEW")
    data += seq(0x00700060, name+e(0x00700062, "IS", "1"))
    shapes = [graphic("POLYLINE", (35.5, 52.5), (62.5, 69.5))]
    if extra:
        shapes.extend((graphic("CIRCLE", (64., 63.), (64., 76.), fill="Y"),
                       graphic("POINT", (.5, .5), unit="DISPLAY"),
                       graphic("ELLIPSE", (42., 62.), (66., 62.), (54., 58.), (54., 66.)),
                       graphic("INTERPOLATED", (2., 4.), (55., 80.), (132., 22.))))
    data += seq(0x00700001, refs+name+seq(0x00700009, *shapes)
                +seq(0x00700008, txt("A", (35.5, 52.5), "PIXEL"), txt("B", anchor, "DISPLAY")))
    syntax = "1.2.840.10008.1.2"+("" if implicit else ".1")
    return read_dicom(SourceSet({"presentation": part10(data, syntax)}))

from InstructionX_UIKit.medical import encode_gsps, DicomOutput, DicomExport
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
def output(**kw):
    return replace(DicomOutput(study="1.2.777.1",series="1.2.777.2",instance="1.2.777.3",
                               implementation="1.2.777.4",series_number=3,instance_number=2,
                               date="20261225",time="090432.123",manufacturer="Fixture",
                               model="A",serial="fixture1",software="1.0"),**kw)


def read(out):
    return read_dicom(SourceSet({"obj":out.payload}))


ctx=output(patient_name="FIXTURE^A",patient_id="ARTIFICIAL")
base=replace(base,dimensions=dict(base.dimensions,study=ctx.study))
origin=presentation(extra=True)
a=read_gsps(origin,token,base)
o=encode_gsps(a,base,ctx,label="IMAGE_AREA",authorized=True)

assert o.profile=="F23.03" and o.losses==() and o.references == (base.ref,a.ref)
restored = read_gsps(read(o),token,base)
assert replace(restored,ref=a.ref) == a
assert restored.ref.key == ctx.instance and o.instance != a.ref.key
assert read(o).value(0x00100010) == ctx.patient_name
assert restored.graphics[-1].units == "DISPLAY" and restored.graphics[-2].units == "PIXEL"
assert restored.graphics[-2].points == ((35.5,52.5),)
for opts,code in ((dict(authorized=False),"export.permission"),
                  (dict(pixel_spacing=False),"export.spacing"),
                  (dict(context=replace(ctx,study="1.2.999")),"export.study"),
                  (dict(context=replace(ctx,instance=a.ref.key)),"export.identity"),
                  (dict(frame=replace(base, ref=replace(base.ref,revision=1))),"gsps.target")):
    args=dict(state=a,frame=base,context=ctx,authorized=True,label="AREA")
    args.update(opts)
    rejects(lambda:encode_gsps(**args),code)
raw = origin.source.read()
extended = read_dicom(SourceSet({"ext":raw+element(0x77770091,"ST","PRIVATE_FIELD")}))
before = extended.source.read()
new = encode_gsps(read_gsps(extended,token,base),base,ctx,label="REVIEW",authorized=True)
assert new.losses == ("omitted/77770091",) and b"PRIVATE_FIELD" not in new.payload
assert before == extended.source.read()
delta = encode_gsps(replace(a,window=(140.,170.)),base,ctx,label="REVIEW",authorized=True)
assert delta.losses == ("replaced/presentation",)
assert read_gsps(read(delta),token,base).window == (140.,170.)
text = DisplayGraphic("NOTES","TEXT","DISPLAY",((.1,.2),),text="局部一",box_units="DISPLAY",
                      bounds=((.25,.25),(.75,.75)),align="CENTER",leader=True)
display = replace(a,original=None,graphics=(text,),aspect=(1,2))
new = encode_gsps(display,base,ctx,label="ASPECT",authorized=True)
assert new.losses == ("precision/float32",)
assert read_gsps(read(new),token,base).graphics[0].text == text.text
assert read(new).items(0x0070005A)[0].value(0x00700102) == ("1","2")
assert not read(new).items(0x0070005A)[0].value(0x00700101)
cancel = CancelToken()
cancel.cancel()
rejects(lambda:encode_gsps(a,base,ctx,label="A",authorized=True,cancel=cancel),"cancelled")
print("通过单帧 GSPS 写出、显示区域、图文顺序、变换、来源版本、原件与损失清单")

def independent(tool, path):
    root = Path(os.environ["UIKIT_DCMTK"])
    p = subprocess.run([root/(tool+(".exe" if sys.platform=="win32" else "")),path],
                       capture_output=True,timeout=25)
    assert p.returncode == 0, (tool,p.stderr[:400])
    return p.stdout,p.stderr


def val(item, tag, single=True):
    values = item[tag]["Value"]
    if not single:
        return values
    assert len(values) == 1
    return values[0]


if "UIKIT_DCMTK" in os.environ:
    with TemporaryDirectory() as folder:
        path = Path(folder)/"presentation.dcm"
        o.write_new(path,authorized=True)
        out, err = independent("dcmpschk",path)
        assert b"Test passed" in out+err and b"Test failed" not in out+err,err
        obj = json.loads(independent("dcm2json",path)[0])
        assert val(obj,"00700042")==90 and val(obj,"00700041")=="Y"
        voi = val(obj,"00283110")
        assert (val(voi,"00281050"),val(voi,"00281051")) == a.window
        target = val(val(obj,"00081115"),"00081140")
        assert val(target,"00081155")==base.ref.key and val(target,"00081160")==2
        area = val(obj,"0070005A")
        assert tuple(val(area,"00700052",False)+val(area,"00700053",False)) == a.area
        annotations = val(obj,"00700001",False)
        assert len(annotations)==7
        for item, unit, pts in zip(annotations[-2:],("PIXEL","DISPLAY"),((35.5,52.5),(.82,.21))):
            text = val(item,"00700008")
            assert val(text,"00700004")==unit and np.allclose(val(text,"00700014",False),pts)
        print("独立 DCMTK 呈现状态语义检查及两种锚点回读通过")
else:
    print("[跳过] 未指定 UIKIT_DCMTK，未独立回读 GSPS")
