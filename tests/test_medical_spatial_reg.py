# -*- coding: utf-8 -*-
"""刚性配准方向、单位与矩阵顺序。"""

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




from InstructionX_UIKit.medical import read_encapsulated_model, SpatialMapping

base = "1.2.840.10008.5.1.4.1.1."
token = SourceToken("source",4)
obj = b"o model\nv 1 2 3\nv 4 2 3\nv 1 3 3\nf 1 2 3\n"
stl = bytes(80)+pack("<I12fH",1,0,0,1,1,2,3,4,2,3,1,3,3,0)


def model(kind="stl",payload=None,*,identity="1.20",frame="2.10",unit="mm",mime="",extra=0,
          implicit=False,meta=None,tag=True):
    uid = base+("104.3" if kind=="stl" else "104.4")
    syntax="1.2.840.10008.1.2" + ("" if implicit else ".1")
    payload = (obj if kind=="obj" else stl) if payload is None else payload
    def e(t,v,b):
        return element(t,v,b,implicit=implicit)
    units = e(0x00080100,"SH",unit)+e(0x00080102,"SH","UCUM")+e(0x00080104,"LO",unit)
    body = (element(0x00020002,"UI",uid)+element(0x00020003,"UI",meta or identity)
            +e(0x00080016,"UI",uid)+e(0x00080018,"UI",identity)+e(0x00080060,"CS","M3D")
            +e(0x00200052,"UI",frame)+(e(0x004008EA,"SQ",item(units)) if unit else b"")
            +e(0x00420011,"OB",payload)+e(0x00420012,"LO",mime or "model/"+kind)
            +(e(0x00420015,"UL",len(payload)+extra) if tag else b""))
    return read_dicom(SourceSet({"a":part10(body,syntax)}))

from dataclasses import replace
from InstructionX_UIKit.medical import (read_rigid_registration, LandmarkPair, Volume, Geometry,
                                      DocumentRef, FrameRef)

move = np.eye(4)
move[:3,3] = (10,-2,3)
rotate = np.array([[0,-1,0,0],[1,0,0,0],[0,0,1,0],[0,0,0,1]])


def reg(*,source="2.10", target="2.11", transforms=(move,), kind="RIGID", copies=1, uid=None,
        implicit=False, target_transform=None, frames=None):
    def e(t,v,b):
        return element(t,v,b,implicit=implicit)
    def seq(t, parts):
        return e(t,"SQ",b"".join(item(z) for z in parts))
    def entry(space, chain, link=None):
        m = [e(0x0070030C,"CS",kind)+e(0x300600C6,"DS","\\".join("%g"%v for v in op.flat))
             for op in chain]
        refs = b""
        if link:
            refs = seq(0x00081140,[e(0x00081150,"UI",base+"104.3")+e(0x00081155,"UI",link)
                    +(e(0x00081160,"IS",frames) if frames else b"")])
        return refs+e(0x00200052,"UI",space)+seq(0x00700309,[seq(0x0070030A,m)])
    items = [entry(source,transforms,uid)]*copies
    if target_transform is not None:
        items.append(entry(target,(target_transform,)))
    syntax = "1.2.840.10008.1.2"+("" if implicit else ".1")
    body = (e(0x00080016,"UI",base+"66.1")+e(0x00080018,"UI","1.876")+e(0x00080060,"CS","REG")
            +e(0x00200052,"UI",target)+seq(0x00700308,items))
    d = read_dicom(SourceSet({"registration":part10(body,syntax)}))
    return read_rigid_registration(d,token,revision=6)


a = read_encapsulated_model(model(),token).mesh
b = read_encapsulated_model(model("obj",frame="2.11",identity="1.21"),token).mesh
pair = LandmarkPair("joint",(1,2,3),(11,0,6))
for implicit in (True,False):
    record = reg(implicit=implicit,target_transform=np.eye(4))
    idle = record.bind(a,b)
    assert not idle.confirmed and not idle.accepts(a,b)
    assert pair.residual(a,b,idle) is None
    mapping = record.bind(a,b,confirmed=True)
    assert not mapping.accepts(b,a) and mapping.revision==6
    assert pair.residual(a,b,mapping)["distance"]==0
    np.testing.assert_allclose(mapping.map_index(a,b,(1,2,3)),(11,0,6))
    np.testing.assert_allclose(mapping.inverse().map_index(b,a,(11,0,6)),(1,2,3))
    assert not mapping.accepts(replace(a,ref=replace(a.ref,revision=1)),b)
    rejects(lambda:record.bind(b,a,confirmed=True),"reg.direction")
    composed=reg(transforms=(rotate,move),implicit=implicit,uid="1.20").bind(a,b,confirmed=True)
    np.testing.assert_allclose(composed.map_world(a,b,(1,2,3)),(8,-1,6))
    assert reg(source="",uid="1.20").bind(a,b,confirmed=True).accepts(a,b)
print("通过 有方向的毫米刚性登记、显式确认、旋转再平移、逆向和零残差")
bad=read_encapsulated_model(model(unit="cm"),token).mesh
rejects(lambda:reg().bind(bad,b,confirmed=True),"reg.units")
rejects(lambda:reg(source="2.38").bind(a,b),"reg.reference")
rejects(lambda:reg(target="2.38").bind(a,b),"reg.direction")
rejects(lambda:reg(copies=2).bind(a,b),"reg.ambiguous")
rejects(lambda:reg(uid="1.22").bind(a,b),"reg.reference")
rejects(lambda:reg(uid="1.20",frames="2"),"reg.reference")
rejects(lambda:reg(transforms=(np.diag([-1,1,1,1]),)),"reg.rigid")
rejects(lambda:reg(transforms=(np.diag([2,2,2,1]),)),"reg.rigid")
rejects(lambda:reg(kind="AFFINE"),"reg.unsupported")
rejects(lambda:reg(kind="RIGID_SCALE"),"reg.unsupported")
rejects(lambda:reg(target_transform=move).bind(a,b),"reg.target")
print("通过 引用不一致、配准歧义、单位冲突、镜像或缩放不可测量")
v = Volume(DocumentRef(token,"v"),np.zeros((20,12,25),np.int16),
           Geometry(np.diag((.5,1.,1.,1.)),"LPS","mm","DICOM"),dimensions={"reference":"2.11"})
mapping=reg().bind(a,v,confirmed=True)
loc = mapping.locate_surface(a,v,dict(ref=a.ref,partition=a.partition,local=(1,2,3)))
assert loc["nearest"]==(22,0,6) and loc["world"]==(11,0,6)
assert not mapping.accepts(a,replace(v,dimensions={"reference":"2.11","conflict":True}))
assert not mapping.accepts(a,replace(v,dimensions={"reference":"2.65"}))
assert not mapping.inverse().accepts(replace(v,dimensions={"reference":"2.65"}),a)
print("通过 配准网格到体数据原始索引，仿射只应用一次")
