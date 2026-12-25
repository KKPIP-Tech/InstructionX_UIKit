# -*- coding: utf-8 -*-
"""本地 ER7 消息的结构和原始位置。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")



from InstructionX_UIKit.medical._positions import Positions

from InstructionX_UIKit.medical import read_hl7, DocumentRef, MedicalError, SourceSet, SourceToken, Limits

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref=DocumentRef(SourceToken("one", 1), "message")
def message(typ="ORU", version="2.5.1", sep="|^~\\&", charset="UNICODE UTF-8", content="管𝄞", lines=1, codec="utf8"):
    f,c,r,e,s = sep
    msh = f.join(("MSH",sep[1:],"IN","LOCAL","APP","LOCAL","","",typ+c+"R01","X","T",
                  version,"","","","","",charset))
    data = f.join(("OBX","1","ST","123"+c+content+c+"L","","<0.30"+r+"B"+s+"C","U",""))
    note = f.join(("Z99",e+"F"+e+e+"R"+e+e+"S"+e+e+"E"+e+e+"T"+e,
                   e+"Z"+f+"A"+e,e+"X3031"+e))
    return (msh+"\r\n"+(data+"\r")*lines+note+"\r").encode(codec)

def parse(raw, limits=None, **kwargs):
    return read_hl7(SourceSet({"m":raw},limits=limits),ref,**kwargs)

for typ in ("ADT","ORM","OML","ORU","ACK"):
    for sep in ("|^~\\&","*#$%?"):
        raw=message(typ,sep=sep,lines=2)
        m=parse(raw)
        assert not m.issue and m.message.startswith(typ) and m.charset=="UNICODE UTF-8"
        assert m.segment_key(3)==("OBX",2)
        assert m.at((1,1)).value==sep[0] and m.at((1,2)).value==sep[1:]
        assert m.at((2,5,1,1,1)).value=="<0.30" and m.at((2,5,2,1,2)).value=="C"
        assert m.at((4,1,1,1,1)).value==sep[0]+sep[2]+sep[1]+sep[3]+sep[4]
        assert m.at((4,2,1,1,1)).value==sep[3]+"Z"+sep[0]+"A"+sep[3]
        assert m.at((4,3,1,1,1)).value=="01"
        for path in ((2,3,1,2,1),(4,3,1,1,1),(2,5,2,1,2)):
            item=m.at(path)
            assert m.locate(*item.span)==item
            assert m.locate(item.span[0])==item
        selected=m.at((2,3,1,2,1))
        assert raw[slice(*selected.span)].decode()=="管𝄞"
        positions = Positions(raw)
        assert positions.byte_from_unit(positions.unit_at(raw.index(b"\n")))==raw.index(b"\r")
        for p in raw.replace(b"\r\n",b"\r").split(b"\r"):
            if not p:
                continue
            b=raw.index(p)
            assert positions.byte_from_unit(positions.unit_at(b))==b
        assert positions.unit_at(selected.span[1])-positions.unit_at(selected.span[0])==3
        assert not m.at((1,99)) and not m.at((0,1))
for codec, charset, content in (("gb18030","GB 18030-2000","管子表述"),("latin1","8859/1","été")):
    raw=message(content=content,codec=codec,charset=charset)
    m=parse(raw)
    assert not m.issue and m.at((2,3,1,2,1)).value==content
    assert raw[slice(*m.at((2,3,1,2,1)).span)].decode(codec)==content
for raw,issue in ((message(version="8.0"),"version"), (message(charset="XYZ"),"charset"),
                  (b"MSH|hello|","separators"),(message(typ="XYZ"),"message"),
                  (b"bad","header"),(message(content="\\R"),"escape"),
                  (message().replace(b"\r",b"\n"),"terminator"),(message()+b"\xff","encoding")):
    m=parse(raw)
    assert m.issue=="hl7."+issue and not m.segments and m.raw==raw and m.offset>=0,(m,issue)
assert parse(message(),versions=("2.4",)).issue=="hl7.version"
rejects(lambda:parse(message(),Limits(max_elements=10)),"hl7.limit")
rejects(lambda:parse(message(),Limits(decoded_bytes=8)),"hl7.limit")
print("五类消息、自定义分隔、重复、Z 段、三种字符集、原文定位、版本和错误位置通过")
