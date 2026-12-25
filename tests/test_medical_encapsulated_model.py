# -*- coding: utf-8 -*-
"""封装模型的来源绑定、单位、填充及负例。"""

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

from hashlib import sha256
from demo.manual.examples.medical import _scan_files

for implicit in (True,False):
    for kind,raw in (("stl",stl),("obj",obj),("obj",obj+b" ")):
        d = model(kind,raw,implicit=implicit)
        result = read_encapsulated_model(d,token,expected_sha256=sha256(raw).hexdigest(),
                                         expected_instance="1.20",partition="one")
        assert result.payload()==raw and result.length==len(raw)
        assert result.frame_uid=="2.10" and result.mesh.unit=="mm" and result.mesh.space=="2.10"
        assert result.mesh.ref.parser=="DICOM/"+kind.upper()
        assert result.mesh.ref.key==result.instance and result.mesh.ref.fields[2]==result.digest
        assert not result.restrictions and result.mesh.partition=="one"
        assert len(result.mesh.faces)==1 and result.document.value(0x00420012)=="model/"+kind
        np.testing.assert_allclose(result.mesh.vertices[0],(1,2,3))
        assert _scan_files(d.source,token,CancelToken(3000))[0].ref==result.mesh.ref
        assert read_encapsulated_model(model(kind,raw,tag=False),token).payload()==raw
print("通过 二进制 STL、ASCII OBJ、隐式与显式 VR、填充、单位、身份与手册导入")
rejects(lambda: read_encapsulated_model(model(meta="7.8"),token),"dicom.identity")
rejects(lambda: read_encapsulated_model(model("obj",stl),token),"model.ascii_obj")
rejects(lambda: read_encapsulated_model(model("stl",obj),token),"model.binary_stl")
rejects(lambda: read_encapsulated_model(model(extra=1),token),"model.length")
rejects(lambda: read_encapsulated_model(model(mime="model/obj"),token),"model.mime")
rejects(lambda: read_encapsulated_model(model(),token,expected_sha256="wrong"),"model.identity")
normal = read_encapsulated_model(model(),token)
for doc,reason,unit in [(model(unit="cm"),"model.unit",None),(model(unit=""),"model.unit",None),
                        (model(),"model.unit_conflict","cm"),(model(frame=""),"model.frame",None)]:
    other = read_encapsulated_model(doc,token,expected_unit=unit)
    assert reason in other.restrictions and not other.mesh.unit
    assert other.mesh.ref!=normal.mesh.ref
    transform = SpatialMapping(normal.mesh.ref,other.mesh.ref,np.eye(4),1,True)
    assert not transform.accepts(normal.mesh,other.mesh)
external = read_encapsulated_model(model("obj",b"mtllib ../missing.mtl\n"+obj),token)
assert "model.external_material" in external.restrictions
print("通过 载荷错配、缺失单位、冲突来源、外部材质和联合量测保护")
