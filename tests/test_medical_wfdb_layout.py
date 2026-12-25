# -*- coding: utf-8 -*-
"""核对独立打包、错位、分段和同一时刻异频样本。"""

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
from InstructionX_UIKit.medical import SourceSet, SourceToken, read_wfdb, wfdb_header, Limits, MedicalError
from InstructionX_UIKit.medical._signals import traces


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token=SourceToken("wf",2)


def group(payload, fmt, n=3):
    return {"r.hea":f"r 1 100 {n}\nr.dat {fmt}+2 4(0)/uV".encode(), "r.dat":b"nn"+payload}


def read(data):
    return read_wfdb(SourceSet(data), token)


values = [-510, 0, 508]
for fmt, blob, expected in (
    (16, pack("<hhh",*values), values), (61, pack(">hhh",*values),values),
    (80, bytes((0,128,255)), [-128,0,127]),
    (160, pack("<HHH",*(x+32768 for x in values)),values),
    (212, bytes((2,14,0,252,1)),values),
    (310, pack("<HH", (514<<1)+(28<<11),15<<11),values),
    (311, pack("<I", 514+(508<<20)),values),
    (24, b"".join(v.to_bytes(3,"little",signed=True) for v in (-8388608,0,8388607)),[-8388608,0,8388607]),
    (32, pack("<iii", -(1<<31),0,2**31-1),[-(1<<31),0,2**31-1])):
    window = read(group(blob,fmt))
    b = window.blocks[0]
    assert b.raw[:,0].tolist() == expected, (fmt,b.raw)
    assert b.quality[:,0].tolist() == [fmt in (80,24,32),False,False]
    rejects(lambda: read(group(blob[:-1],fmt)), "truncated")
for fmt, blob in ((310,b"\xfe\x07"), (311,b"\xff\x03"), (212,b"\xff\x0f")):
    assert read(group(blob,fmt,1)).blocks[0].raw[0,0] == -1
r = {"r.hea": b"r 2 100 3\na 16x2:1 2(1)/mV 16 0 10 80 0 A\na 16 1/V 16 0 2 9 0 B",
     "a": pack("<9h",10,11,2,12,13,3,14,20,4)}
t = traces(read(r))
assert t["A"].rate == 200 and t["B"].rate == 100
assert t["A"].sample_at(10_000_000).raw == 13 and t["B"].sample_at(10_000_000).raw == 3
assert t["A"].sample_at(25_000_000) is None
rejects(lambda: read_wfdb(SourceSet(r,limits=Limits(decoded_bytes=25)),token),"limit")
r = {"m":b"r/5 2 2 8\nlayout 0\na 2\nmissing 2\nb 2\n~ 2",
     "layout.hea": b"layout 2 2 0\n~ 0 1/mV 16 0 0 0 0 A\n~ 0 1/V 16 0 0 0 0 B",
     "a.hea":b"a 2 2 2\na 16 2/mV 16 0 2 6 0 A\na 16 1/V 16 0 0 1 0 B",
     "b.hea":b"b 1 2 2\nb 16 4/mV 16 0 4 12 0 A",
     "a":pack("<hhhh",2,0,4,1),"b":pack("<hh",4,8)}
w = read(r)
assert w.start_ns == 0 and w.end_ns == 4_000_000_000
assert w.gaps == ((10**9,2*10**9,"missing_part"), (3*10**9,4*10**9,"gap"))
t = traces(w)
assert t["A"].sample_at(2*10**9).value == t["A"].sample_at(0).value == 1.
assert t["A"].sample_at(2*10**9).sequence == 4 and not t["A"].continuous(0,3)
assert t["B"].sample_at(2*10**9) is None
assert list(t["A"].gaps((0,4*10**9))) == [(10**9,2*10**9),(3*10**9,4*10**9)]
rejects(lambda:read(dict(r,b=b"")), "truncated")
rejects(lambda:read({**r,"b.hea":r["b.hea"].replace(b"/mV",b"/V")}), "wfdb.layout")
assert wfdb_header(SourceSet(group(b"",666))).samples == 3
rejects(lambda:read(group(b"",666)), "wfdb.encoding")
print("通过 WFDB 九种编码、异频帧、错位、变布局、分段校准与中断保时")
