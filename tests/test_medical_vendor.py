# -*- coding: utf-8 -*-
"""授权字段字典、私有组偏移和来源位置。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from struct import pack,pack_into
from binascii import crc_hqx
from InstructionX_UIKit.medical import (
    Channel, SignalMapping, SignalColumn, SignalXmlMapping, signal_xml_fields, read_dicom, scp_header,
)
from dataclasses import replace
from InstructionX_UIKit.medical import (
    DocumentRef, SourceToken, VendorDictionary, VendorRule, VendorIdentity, vendor_fields, private_fields,
    MedicalError, SourceSet, FieldTree,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ident = VendorIdentity("urn:site","abc","4.1","2022")
ref = DocumentRef(SourceToken("sample",3),"obj",mapping="v1")
rule = VendorRule("sample","value","a","b",zero="10",scale="0.02")
dictionary = VendorDictionary(ident,"site.1",(rule,VendorRule("q","quality",codes={"1":"yes"})))

def sample(k,v,u=""):
    return FieldTree(k,v,span=(3,6),metadata={"unit":u})

tree=FieldTree("e",children=(sample("sample","125","a"),sample("q","1"),sample("raw","<2"),
                            sample("sample","123","c"),sample("sample","<2","a"),sample("hide","hidden")))
data=vendor_fields(tree,ref,ident,dictionary=dictionary,reveal=("sample","q","raw"))
assert [row.kind for row in data.rows]==["scaled","codes","unknown","conflict","invalid","unknown"]
assert data.rows[0].value=="2.30" and data.rows[1].value=="yes" and data.rows[2].raw=="<2"
assert data.rows[-1].raw=="" and "hidden" not in repr(data)
for key in ("namespace","model","firmware","edition"):
    changed=replace(ident,**{key:"unknown"})
    blocked=vendor_fields(tree,ref,changed,dictionary=dictionary,reveal=("sample","q","raw"))
    assert not blocked.revision and all(not r.revealed and not r.raw and not r.target for r in blocked.rows)
rejects(lambda:replace(rule,scale="0"),"vendor.scale")
rejects(lambda:vendor_fields(tree,ref,ident,capacity=2),"vendor.limit")
rejects(lambda:VendorDictionary(ident,"test",(rule,rule)),"vendor.duplicate")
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
    size = (b"\0\0"+pack("<I", len(data)) if vr in ("SQ", "OW", "OB", "UN", "UT")
            else pack("<H", len(data)))
    return prefix+vr.encode()+size+data


def item(data):
    return pack("<HHI", 0xfffe, 0xe000, len(data)) + data


def part10(body, syntax="1.2.840.10008.1.2.1"):
    return bytes(128)+b"DICM"+element(0x00020010, "UI", syntax)+body

def image_data(*, z=0, modality="CT", uid="1", implicit=False, orientation="1\\0\\0\\0\\1\\0",
               private=0x10, padding=False, mono="MONOCHROME2", raw=None, extra=b""):
    def e(tag, vr, data):
        return element(tag, vr, data, implicit=implicit)
    body = (e(0x00080018, "UI", uid)+e(0x00080060, "CS", modality)
            +e(0x00190000 | private, "LO", "unit")+e(0x00190001 | private<<8, "US", 37)
            +e(0x0020000D, "UI", "2")+e(0x0020000E, "UI", "3")+e(0x00200052, "UI", "4")
            +e(0x00200032, "DS", f"10\\20\\{z}")+e(0x00200037, "DS", orientation)
            +e(0x00280002, "US", 1)+e(0x00280004, "CS", mono)
            +e(0x00280010, "US", 2)+e(0x00280011, "US", 3)+e(0x00280030, "DS", "0.8\\0.5")
            +e(0x00280100, "US", 16)+e(0x00280101, "US", 12)+e(0x00280102, "US", 11)
            +e(0x00280103, "US", 1)+extra)
    if padding:
        body += e(0x00280120, "SS", -2048)
    if modality == "CT":
        body += e(0x00281052, "DS", "-100")+e(0x00281053, "DS", "2")+e(0x00281054, "LO", "HU")
    blob = raw if raw is not None else pack("<6H", 0xfff, 0, 1, 0x800, 2, 3)
    body += e(0x7FE00010, "OW", blob)
    return part10(body, "1.2.840.10008.1.2" if implicit else "1.2.840.10008.1.2.1")



p=replace(rule,private=(0x19,"unit",1,"US"))
by_device=VendorDictionary(ident,"fw1",(p,))
for block in (0x10,0x13):
    f=read_dicom(SourceSet({"m":image_data(private=block)}))
    d=private_fields(f,ref,ident,dictionary=by_device,reveal=("sample",))
    assert d.rows[0].raw=="37" and d.rows[0].value=="0.54" and d.rows[0].span
    assert not private_fields(f,ref,ident,dictionary=by_device).rows[0].raw
    assert not private_fields(f,ref,changed,dictionary=by_device,reveal=("sample",)).rows
    other=VendorDictionary(ident,"fw2",(replace(p,private=(0x19,"other",1,"US")),))
    assert not private_fields(f,ref,ident,dictionary=other,reveal=("sample",)).rows

def section(key, payload, edition=20):
    data = pack("<HIBB6s", key, len(payload)+16, edition, edition, b"SCPECG" if not key else b"")+payload
    return pack("<H",crc_hqx(data,65535))+data


def build(*, version=20, coding=None, enc=0, flags=4, bimodal=0, shift=0, avm=100,
          signal=pack("<3h", 0, 3, -7), code=2, count=3):
    table = {1:section(1,b"\xff\0\0\0",version),
             3:section(3,pack("<BBIIBx",1,flags,3,2+count,code),version),
             6:section(6,pack("<HHBBH",avm,1000,enc,bimodal,len(signal))+signal,version)}
    if coding is not None:
        table[2]=section(2,pack("<H",coding),version)
    slots = pack("<HII",0,136,7)
    pos = 143
    for i in range(1,12):
        n = len(table.get(i,b""))
        slots += pack("<HII",i,n,(pos+(shift if i==3 else 0)) if n else 0)
        pos += n
    data = section(0,slots,version) + b"".join(table[k] for k in sorted(table))
    data = pack("<I",len(data)+6)+data
    return pack("<H",crc_hqx(data,65535))+data



tree=scp_header(SourceSet({"d":build()})).field_tree()
rows=vendor_fields(tree,ref,ident,reveal=("interval","AVM"),trust_mapping=True).rows
assert [r.raw for r in rows if r.revealed]==["100","1000"]
assert [r.output_unit for r in rows if r.revealed]==["nV","µs"]

m = SignalMapping((SignalColumn("v", Channel("A", "mV", .01), (-999,), quality="q"),), 1000,
                  time="t", time_scale_ns=1_000_000, version="lab-map-3")
model = SignalXmlMapping("urn:lab", "Doc", ((("@fw",), "3"), (("Model",), "M1")),
                         ("Strip","Sample"), m, (("q", ("V","@bits")), ("v",("V",)), ("t",("@at",))))
token = SourceToken("signal", 4)
def source(value, *, limits=None):
    return SourceSet({"sample": value.encode()}, **({"limits":limits} if limits else {}))


xml = """<?xml version="1.0" encoding="UTF-8"?>
<Doc xmlns="urn:lab" fw="3" note="x > y"><Model>M1</Model><Other>保密</Other>
<Strip>
 <Sample at='0'><V bits="0">0</V></Sample>
 <Sample at='1'><V bits="0">1&#50;5</V></Sample>
 <Sample at='2'><V bits="0">-999</V></Sample>
 <Sample at='3'><V bits="8">12</V></Sample>
</Strip></Doc>"""

tree=signal_xml_fields(source(xml),model,reveal=("v",))
newref=replace(ref,mapping=m.version)
rows=vendor_fields(tree,newref,ident,reveal=("v","q"),trust_mapping=True).rows
assert [r.value for r in rows if r.revealed]==["0.000","1.250","",""]
assert all(not r.raw for r in rows if r.name!="v")
assert not any(r.raw for r in vendor_fields(tree,replace(ref,mapping="bad"),ident,
               reveal=("v",),trust_mapping=True).rows)
print("同组私有字段重排、四维版本、白名单、定标、SCP 与设备 XML 路径对照通过")
