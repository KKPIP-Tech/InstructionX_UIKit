# -*- coding: utf-8 -*-
"""私有语法授权与独立逐帧对照，仅使用合成压缩替身。"""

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
from zlib import compress, decompress
from InstructionX_UIKit.medical import (
    Adapter, DeviceAccess, Manifest, Registry, Probe, VendorIdentity, PrivatePixelDecoder, PixelLayout,
)

rle = "1.2.840.10008.1.2.5"
jpeg = "1.2.840.10008.1.2.4."
token = SourceToken("codec", 1)


def document(parts, *, bot=b"", frames=1, syntax=rle, extra=b"", rows=2, cols=3, bits=16, depth=12,
             signed=1, photo="MONOCHROME2", planar=0, limits=None, plain=None):
    color = not photo.startswith("MONOCHROME")
    body = (element(0x00080018, "UI", "1.2.3")+element(0x00280008, "IS", str(frames))
            +element(0x00280002, "US", 3 if color else 1)+element(0x00280004, "CS", photo)
            +element(0x00280010, "US", rows)+element(0x00280011, "US", cols)
            +element(0x00280100, "US", bits)+element(0x00280101, "US", depth)
            +element(0x00280102, "US", depth-1)+element(0x00280103, "US", signed)+extra)
    if color:
        body += element(0x00280006, "US", planar)
    if plain is None:
        body += pack("<HH4sI", 0x7fe0, 0x10, b"OB\0\0", 0xffffffff)+item(bot)
        body += b"".join(item(s+b"\0"*(len(s)%2)) for s in parts)
        body += pack("<HHI", 0xfffe, 0xe0dd, 0)
    else:
        body += element(0x7fe00010, "OB", plain)
        syntax = "1.2.840.10008.1.2.1"
    return read_dicom(SourceSet({"scan":part10(body, syntax)}, limits=limits), extra_syntaxes=[syntax])



uid = "2.25.345611"
raw = np.asarray([[-33,-2,8],[74,192,511]],dtype="<i2")
parts = [compress(raw.tobytes()), compress((-raw).tobytes())]
doc = document(parts, frames=2, syntax=uid)
reg=Registry()
model="dicom.pixels"
identity=VendorIdentity("test","Unit","fw3","2026")
allowed=("read","view","decode","statistics","geometry","probe")
m=Manifest("test.decoder","1",uid,("2026",),model,allowed,firmware=("fw3","fw4"),
           mapping="m3",decoder="stand-in",license_ref="fixture",proof="fixture")
hit=Probe(100,"2026",firmware="fw3",namespace="test",device_model="Unit")
class Codec(Adapter):
    def read(self,source,selection,cancel):
        assert selection["operation"]=="decode" and selection["size"]==12
        data=b"".join(source.read(selection["name"],offset=a,length=n,cancel=cancel)
                      for a,n in selection["fragments"])
        return decompress(data)

layout=PixelLayout(16,12,11,True,"MONOCHROME2")
def bind(d=doc, manifest=m, found=hit, reader=Codec):
    reg.install(manifest,lambda *_:found,reader,approved=True,replace=True)
    return DeviceAccess(reg.open(d.source),manifest,identity,token,allowed,allowed,allowed)

def read(d,decoder,index=0,**kw):
    return read_dicom_frame(d,kw.get("token",token),index=index,codecs={d.syntax:decoder})

access=bind()
decoder=PrivatePixelDecoder(doc,access,layout,frames=[0,1],uses={0:["probe"]})
p=read(doc,decoder)
assert p.ref.mapping=="m3" and p.dimensions["decoder"]=="stand-in" and p.allows("probe")
assert not p.allows("geometry") and not p.allows("statistics") and not p.dimensions["quantitative"]
assert np.array_equal(p.pixels,raw)
q=read(doc,decoder,1)
assert np.array_equal(q.pixels,-raw) and q.probe(0,0) is None
full=PrivatePixelDecoder(doc,access,layout,frames=[1],uses={1:["statistics","geometry","probe"]})
assert read(doc,full,1).dimensions["quantitative"]
rejects(lambda:read(doc,full),"restricted")
rejects(lambda:read(doc,decoder,token=SourceToken("codec",2)),"restricted")
other=document(parts,frames=2,syntax=uid)
rejects(lambda:read(other,decoder),"restricted")
rejects(lambda:PrivatePixelDecoder(other,access,layout,frames=[0]),"dicom.syntax")
rejects(lambda:PrivatePixelDecoder(doc,access,layout,frames=[2]),"dicom.frame")
rejects(lambda:PrivatePixelDecoder(doc,replace(access,granted=["read"]),layout,frames=[0]),"restricted")
rejects(lambda:PrivatePixelDecoder(doc,replace(access,verified=["read","decode","view"]),layout,
                                   frames=[0],uses={0:["probe"]}),"unverified")
rejects(lambda:read(doc,PrivatePixelDecoder(doc,access,replace(layout,signed=False),frames=[0])),
        "dicom.pixel_format")
assert not read(doc,lambda *_:raw.tobytes()).allows("probe")
reg.disable(m.plugin_id)
rejects(lambda:read(doc,decoder),"revoked")
rejects(lambda:read_dicom_frame(doc,token),"dicom.no_decoder")
assert doc.value(0x00280010)==2
assert np.array_equal(read_dicom_frame(document([],plain=raw.tobytes()),token).pixels,raw)
rejects(lambda:bind(found=replace(hit,firmware="fw4")),"unsupported_version")
rejects(lambda:bind(found=replace(hit,device_model="Other")),"unsupported_version")
tiny=bind(manifest=replace(m,max_decoded=11))
rejects(lambda:read(doc,PrivatePixelDecoder(doc,tiny,layout,frames=[0])),"limit")
class Bad(Codec):
    def read(self,*args):
        return b""
bad=bind(reader=Bad)
rejects(lambda:read(doc,PrivatePixelDecoder(doc,bad,layout,frames=[0])),"dicom.decoder_size")
many=document([parts[0][:4],parts[0][4:]],syntax=uid)
multi=bind(many)
rejects(lambda:read(many,PrivatePixelDecoder(many,multi,layout,frames=[0])),"dicom.pixel_format")
d=PrivatePixelDecoder(many,multi,replace(layout,multi_fragment=True),frames=[0])
assert np.array_equal(read(many,d).pixels,raw)
print("合成私有压缩两帧逐值一致，验证作用域、片段、版本、关闭、长度与标准像素回归通过")
