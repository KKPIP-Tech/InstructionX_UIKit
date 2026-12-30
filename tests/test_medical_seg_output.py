# -*- coding: utf-8 -*-
"""受限分割写出三种像素域、空间和独立回读。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
from hashlib import sha256
import numpy as np
from InstructionX_UIKit.medical import (
    SourceSet, Limits, CancelToken, MedicalError, SourceToken, DocumentRef, read_dicom,
    DicomOutput, DicomExport,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


token = SourceToken("out",2)


def output(**kw):
    return replace(DicomOutput(study="1.2.777.1",series="1.2.777.2",instance="1.2.777.3",
                               implementation="1.2.777.4",series_number=3,instance_number=2,
                               date="20261225",time="090432.123",manufacturer="Fixture",
                               model="A",serial="fixture1",software="1.0"),**kw)


def read(out):
    return read_dicom(SourceSet({"obj":out.payload}))


from InstructionX_UIKit.medical import (
    FrameRef, Geometry, Volume, Segmentation, Segment, SegmentProperty, ReportCode, encode_seg, read_seg,
)
import json
import subprocess

ctx = output(patient_name="FIXTURE^A", patient_id="ARTIFICIAL")
space = "1.2.777.8"
def grid(x,z=0):
    a = np.eye(4)
    a[:3,3] = x,0,z
    return Geometry(a,"LPS","mm","fixture")


def frame(i):
    key = DocumentRef(token,"1.2.778.50",parser="DICOM",fields=(i+1,))
    return FrameRef(key,np.arange(72,dtype=np.uint16).reshape(8,9),grid(0,i),
                    dimensions=dict(reference=space,storage="1.2.840.10008.5.1.4.1.1.2.1",
                                    study=ctx.study,series="1.2.778.51",frame=i+1,frames=3,lossy=False),
                    photometric="MONOCHROME2")


frames = tuple(map(frame,range(3)))
def mask(kind, n=1, *, wide=False):
    vals = np.zeros((3,7,9),dtype=np.uint16 if wide else np.uint8)
    vals[:,4,3] = 7 if kind=="label" else 42 if kind=="fractional" else 1
    vals[1,0,0] = 7 if kind=="label" else 1
    if kind=="label":
        segments = (Segment(0,"Background","MANUAL"),Segment(7,"Label","MANUAL"))
    else:
        segments = (Segment(n,"Region "+str(n),"MANUAL",cielab=(1400,4200,1500)),)
    key = DocumentRef(token,"draft"+str(n),revision=1)
    volume = Volume(key,vals, grid(2),dimensions=dict(reference=space))
    if kind=="fractional":
        return Segmentation(volume,segments,kind,100,"PROBABILITY")
    return Segmentation(volume,segments,kind)


def write(masks, **kw):
    if isinstance(masks,Segmentation):
        masks = (masks,)
    category = ReportCode("T-D0050","SRT","Tissue")
    tissue = ReportCode("T-D0050","SRT","Tissue")
    props = {s.number:SegmentProperty(category,tissue) for m in masks for s in m.segments}
    args = dict(properties=props,organization_uid="1.2.777.9",label="EXP",
                authorized=True,source_frames=frames,context=ctx)
    args.update(kw)
    return encode_seg(masks,**args)

def independent(tool, path):
    root = Path(os.environ["UIKIT_DCMTK"])
    if tool == "seg-reader":
        root = Path(os.environ.get("UIKIT_SEG_READER", root))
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


from base64 import b64decode
reader = os.environ.get("UIKIT_DCMTK")
if reader:
    exe = Path(os.environ.get("UIKIT_SEG_READER", reader))/(
        "seg-reader.exe" if sys.platform == "win32" else "seg-reader")
    use_reader = exe.exists() or bool(os.environ.get("UIKIT_SEG_READER"))
    if not use_reader:
        print("[跳过] 未提供 seg-reader，仅执行 dcm2json 独立回读")
for item in (mask("binary"), mask("fractional"), mask("label"), mask("label",wide=True),
             (mask("binary"),mask("binary",2))):
    masks = item if type(item)==tuple else (item,)
    original = tuple(m.samples.tobytes() for m in masks)
    out = write(item)
    data = read(out)
    seg = read_seg(data,token)
    assert seg.reference == space and out.profile == "F22.05" and not out.losses
    assert len(seg.masks)==len(masks) and len(seg.frames)==3*len(masks)
    for i,(a,b) in enumerate(zip(masks,seg.masks)):
        assert np.array_equal(a.samples,b.samples)
        assert b.segments == a.segments and b.maximum == a.maximum and b.fraction==a.fraction
        assert b.background == a.background and b.samples.dtype.itemsize==a.samples.dtype.itemsize
        assert b.grid.geometry.to_world((3,4,2)).tolist()==[5.,4.,2.]
        assert [f.sources for f in seg.frames[i*3:i*3+3]]==[((frames[j].ref.key,(j+1,)),) for j in range(3)]
        assert a.samples.tobytes() == original[i]
    if reader:
        with TemporaryDirectory() as folder:
            path = Path(folder)/"segment.dcm"
            out.write_new(path,authorized=True)
            rows = json.loads(independent("dcm2json",path)[0])
            stream = b64decode(rows["7FE00010"]["InlineBinary"])
            bits = val(rows,"00280100")
            assert bits == (1 if masks[0].kind=="binary" else 8*masks[0].samples.dtype.itemsize)
            raw = np.concatenate([m.samples.ravel() for m in masks])
            assert int(val(rows,"00280008")) == 3*len(masks)
            reference = np.unpackbits(np.frombuffer(stream,"u1"),bitorder="little") if bits==1 else (
                np.frombuffer(stream,"<u2" if bits==16 else "u1"))
            assert np.array_equal(reference[:len(raw)],raw) and not any(reference[len(raw):])
            if masks[0].kind=="fractional":
                assert val(rows,"0062000E")==100 and val(rows,"00620010")=="PROBABILITY"
            for i,fg in enumerate(val(rows,"52009230",False)):
                source = val(val(fg,"00089124"),"00082112")
                assert val(source,"00081155")==frames[0].ref.key and val(source,"00081160")==i%3+1
                assert val(val(fg,"00209113"),"00200032",False) == [2,0,i%3]
            method = "dcm2json 字段和像素"
            if use_reader:
                samples, err = independent("seg-reader", path)
                assert not err and np.array_equal(np.fromstring(samples, dtype=int, sep=" "), raw), err
                method += " + " + ("dcmdata 标签平面" if masks[0].kind == "label" else "dcmseg 分帧")
            print("独立复读", method, masks[0].kind, len(raw), "个像素", bits, "位", len(masks), "组")
if not reader:
    assert not os.environ.get("UIKIT_SEG_READER"), "指定独立读片器时还需提供 UIKIT_DCMTK"
    print("[跳过] 未指定 UIKIT_DCMTK，未独立回读 SEG")
original=write(mask("label"))
doc=read_seg(read(original),token)
old=doc.masks[0]
newctx=replace(ctx,series="1.2.777.61",instance="1.2.777.62")
edit = old.samples.copy()
edit[1,1,2] = 7
mask1 = replace(old,grid=replace(old.grid,voxels=edit))
rejects(lambda:write(mask1,context=newctx,original=doc),"export.revision")
mask2 = replace(mask1,grid=replace(mask1.grid,ref=replace(mask1.grid.ref,revision=1)))
copy = write(mask2,context=newctx,original=doc)
assert "replaced/pixels" in copy.losses and old.samples[1,1,2] == 0
assert read_seg(read(copy),token).masks[0].samples[1,1,2]==7
assert doc.original.source.read() == original.payload
rejects(lambda:write(doc.masks,context=newctx),"export.original")
rejects(lambda:write(mask("fractional",7)),"export.numbering")
rejects(lambda:write(mask("binary"),properties={}),"export.property")
rejects(lambda:write(mask("binary"),authorized=False),"export.permission")
rejects(lambda:write(mask("binary"),limits=Limits(max_frames=2)),"export.limit")
rejects(lambda:write(mask("binary"),source_frames=frames[:2]),"export.scope")
for change,reason in (({"reference":"1.2.99"},"reference"), ({"lossy":True},"lossy"),
                      ({"study":"1.2.93"},"study")):
    changed = replace(frames[0],dimensions=dict(frames[0].dimensions,**change))
    rejects(lambda:write(mask("binary"),source_frames=(changed,*frames[1:])), "export."+reason)
rejects(lambda:write(mask("binary"),source_frames=frames[::-1]),"export.plane")
other=replace(frames[1],ref=replace(frames[1].ref,revision=2))
rejects(lambda:write(mask("binary"),source_frames=(frames[0],other,frames[2])),"export.revision")
zero=replace(mask("label"),background=None)
assert read_seg(read(write(zero)),token).masks[0].background is None
print("通过三类分割的标签零、层间位连续、重叠保护、原件、编辑修订与源帧映射")
