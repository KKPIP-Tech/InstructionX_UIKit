# -*- coding: utf-8 -*-
"""本地 DICOMweb 资源解析、身份和回执。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")



from struct import pack
from json import dumps
from unittest.mock import patch
from InstructionX_UIKit.medical import (
    SourceToken, DocumentRef, SourceSet, MedicalError, Limits, read_dicomweb, web_frame, web_payload,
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



ref = DocumentRef(SourceToken("test",1),"web")
mime = 'multipart/related; type="application/dicom"; boundary="ab?"'


def local(body, **kw):
    return SourceSet({"local":body}, limits=Limits(**kw))


def multi(kind, items):
    return b"".join(b"--ab?\r\nContent-Type: "+kind+b"\r\nContent-Location: https://invalid.test/instances/"
                    +key+b"\r\n\r\n"+data+b"\r\n" for key,data in items)+b"--ab?--\r\n"


def attr(vr,*values):
    return dict(vr=vr,Value=values)


def run():
    q = [dict({"00080018":attr("UI",f"1.{k}"),"00080060":attr("CS","MR"),
               "00100010":attr("PN",{"Alphabetic":"hidden"})}) for k in (1,2)]
    items = read_dicomweb(local(dumps(q).encode()),ref,"QIDO-RS",tags=["00080060"],
                          headers={"Authorization":"hidden"})
    assert len(items)==2 and items[1].tags=={"00080060":("MR",)}
    assert "hidden" not in repr(items)
    raw = multi(b"application/dicom",[(b"1.2",image_data(uid="1.2")),(b"1.1",image_data(uid="1.1"))])
    w = local(raw)
    parts = read_dicomweb(w,ref,"WADO-RS",content_type=mime,tags=["00080060"])
    assert [p.instance for p in parts]==["1.2","1.1"]
    selected = next(p for p in parts if p.instance==items[1].instance)
    assert selected.tags["00080060"]=="CT"
    frame = web_frame(w,selected)
    assert frame.ref.key=="1.2" and frame.ref.fields==(1,) and frame.pixels[0,0]==-1
    assert web_payload(w,selected).read()==image_data(uid="1.2")
    rejects(lambda:web_frame(local(raw.replace(b"1.2\x00",b"2.3\x00")),selected),"web.changed")
    rejects(lambda:read_dicomweb(local(raw[:-9]),ref,"WADO-RS",content_type=mime),"web.boundary")
    rejects(lambda:read_dicomweb(local(raw.replace(b"/1.2",b"/1.5")),ref,"WADO-RS",
                                 content_type=mime),"web.identity")
    rows = [{"00081150":attr("UI","2.3"),"00081155":attr("UI",f"1.{k}")} for k in (2,1,3)]
    rows[1]["00081196"]=attr("US",0xB000)
    rows[2]["00081197"]=attr("US",0xC122)
    receipt = {"00081199":attr("SQ",*rows[:2]), "00081198":attr("SQ",rows[2])}
    results = read_dicomweb(local(dumps(receipt).encode()),ref,"STOW-RS",http=202)
    assert [(p.instance,p.status,p.reason) for p in results]==[
        ("1.2","stored",None),("1.1","warning",0xB000),("1.3","failed",0xC122)]
    del rows[2]["00081197"]
    rejects(lambda:read_dicomweb(local(dumps(receipt).encode()),ref,"STOW-RS",http=202),"web.receipt")
    part = multi(b"application/octet-stream",[(b"1.2/frames/2",b"binary\r\n--ab?xyz")])
    frames = read_dicomweb(local(part),ref,"WADO-RS",content_type=mime)
    assert frames[0].frame_ref().fields==(2,)
    assert web_payload(local(part),frames[0]).read()==b"binary\r\n--ab?xyz"
    rendered = read_dicomweb(local(b"jpeg"),ref,"WADO-RS",content_type="image/jpeg",
                             location="/instances/1.2/frames/2/rendered")[0]
    assert rendered.kind=="rendered" and rendered.frame_ref() is None
    rejects(lambda:web_frame(w,rendered),"web.original")
    rejects(lambda:read_dicomweb(local(part,max_frames=1),ref,"WADO-RS",content_type=mime),"web.limit")


with patch("socket.socket.connect",side_effect=AssertionError("network")):
    run()
print("本地查询、逆序实例身份、原始帧及渲染图、逐项失败码、篡改与无网络通过")
