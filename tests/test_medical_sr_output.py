# -*- coding: utf-8 -*-
"""线长测量 TID 1500 写出、来源和独立回读。"""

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
    return FrameRef(key,np.arange(144,dtype=np.uint16).reshape(8,18),grid(0,i),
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

from InstructionX_UIKit.medical import (
    LineMeasurement, encode_sr, image_annotation, read_sr, ReportReferences, MeasurementReport, ReportItem,
)

seg = read_seg(read(write(mask("binary"))),token)
ctx2=replace(ctx,series="1.2.777.81",instance="1.2.777.82")
line = image_annotation(frames[1],"rule","line",[(0,2),(10,2)])
measure = LineMeasurement(line=line,concept=ReportCode("410668003","SCT","Length"),value="10.00",
                          unit=ReportCode("mm","UCUM","mm"),tracking_id="Track-1",tracking_uid="1.2.777.83",
                          segmentation=seg.ref,segment=1)


def report(m=measure,**kw):
    args = dict(context=ctx2,observer="TEST^Observer",frames=frames,segments=(seg,),authorized=True)
    args.update(kw)
    return encode_sr(m,**args)

from xml.etree import ElementTree
def independent(tool, path,*args):
    root = Path(os.environ["UIKIT_DCMTK"])
    p = subprocess.run([root/(tool+(".exe" if sys.platform=="win32" else "")),*args,path],
                       capture_output=True,timeout=25)
    assert p.returncode == 0, (tool,p.stderr[:400])
    return p.stdout,p.stderr


def val(item, tag, single=True):
    values = item[tag]["Value"]
    if not single:
        return values
    assert len(values) == 1
    return values[0]


out = report()
r = read_sr(read(out),token)
assert out.profile=="F21.03" and set(out.references)=={frames[1].ref,seg.ref} and not out.losses
assert r.groups==((1,2,1),)
assert r.items[(1,)].template=="1500" and r.items[r.groups[0]].template=="1501"
num = (1,2,1,3)
assert r.items[num].display=="10.00 mm" and r.tracking(num)==("Track-1","1.2.777.83")
assert r.items[(1,2,1,5)].points==((.5,2.5),(10.5,2.5))
locs = ReportReferences(frames,(seg,)).locations(r,num)
assert [x.points for x in locs if x.graphic] == [line.anchors]
assert any(x.frame.ref==frames[1].ref and x.segmentation==seg.ref and x.segment==1 for x in locs)
rejects(lambda:ReportReferences(frames).locations(r,num),"report.missing")
assert r.items[num].value=="10.00"
rejects(lambda:report(segments=()),"export.missing")
rejects(lambda:report(replace(measure,segment=91)),"export.segment")
rejects(lambda:report(replace(measure,segmentation=replace(seg.ref,revision=3))),"export.missing")
rejects(lambda:report(replace(measure,line=replace(line,ref=frames[2].ref))),"annotation.calibration")
rejects(lambda:report(replace(measure,line=replace(line,metadata={**line.metadata,"unknown":2}))),
        "annotation.fields")
rejects(lambda:report(replace(measure,value="10.5")),"export.measurement")
rejects(lambda:report(replace(measure,unit=ReportCode("cm","UCUM","cm"))),"export.unit")
rejects(lambda:report(authorized=False),"export.permission")
rejects(lambda:report(frames=frames[1:]),"report.missing")
rejects(lambda:report((measure,measure)),"export.tracking")
cancel=CancelToken()
cancel.cancel()
rejects(lambda:report(cancel=cancel),"cancelled")
other=replace(measure,line=image_annotation(frames[0],"b","line",[(1,3),(11,3)]),
              segment=None,segmentation=None,tracking_uid="1.2.777.84",tracking_id="Track-2")
double = read_sr(read(report((measure,other))),token)
assert len(double.groups)==2 and double.tracking(double.groups[1])[0]=="Track-2"
ctx3=replace(ctx2,series="1.2.777.95",instance="1.2.777.96")
extra = ReportItem((1,2,1,6),"FUTURE",issue="unknown")
future = MeasurementReport(r.ref,[*r.items.values(),extra])
rejects(lambda:report(context=ctx3,original=future),"export.unmapped")
assert r.items[num].value=="10.00" and read(out).value(0x0040A493)=="UNVERIFIED"
again=report(original=r,context=ctx3)
assert again.instance != out.instance and "omitted/other-attributes" in again.losses
assert list(read_sr(read(again),token).items.values()) == list(r.items.values())
print("通过未签署 TID 1500 线长组、坐标原点、限定帧和段、修订及未知扩展阻断")

if "UIKIT_DCMTK" in os.environ:
    with TemporaryDirectory() as folder:
        path = Path(folder)/"measurement.dcm"
        out.write_new(path,authorized=True)
        xml, warning = independent("dsr2xml",path,"+Wt")
        assert all(b"VR checker" in x for x in warning.splitlines() if x), warning
        if warning:
            print("外部工具未检查 UTF-8 字段语法，另按原值检查")
        root = ElementTree.fromstring(xml)
        assert [n.text for n in root.findall(".//template/id")] == ["1500","1501"]
        assert root.findtext(".//num/value")=="10.00"
        assert root.findtext(".//num/unit/value")=="mm" and root.findtext(".//num/unit/scheme/designator")=="UCUM"
        assert root.findtext(".//text/value")=="Track-1" and root.findtext(".//uidref/value")==measure.tracking_uid
        spatial = root.find(".//scoord")
        assert spatial.get("type")=="POLYLINE" and spatial.findtext("data")=="0.5/2.5,10.5/2.5"
        assert spatial.find("image/value/instance").get("uid")==frames[1].ref.key
        assert spatial.findtext("image/value/frames")=="2"
        assert root.find(".//container/image/value/instance").get("uid")==seg.ref.key
        assert root.findtext(".//container/image/value/segments")=="1"
        raw = json.loads(independent("dcm2json",path)[0])
        evidence = val(val(raw,"0040A375"),"00081115",False)
        assert {val(val(s,"00081199"),"00081155") for s in evidence}=={seg.ref.key,frames[0].ref.key}
        assert val(raw,"0040A491")=="PARTIAL" and val(raw,"0040A493")=="UNVERIFIED"
        print("独立 SR XML 和 DICOM JSON 回读数值原文、跟踪、双引用和端点通过")
else:
    print("[跳过] 未指定 UIKIT_DCMTK，未独立回读 SR")
