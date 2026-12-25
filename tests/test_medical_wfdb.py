# -*- coding: utf-8 -*-
"""WFDB 两种编码、固定分段、事件与 JSON、CSV、流入口对照。"""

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
    Channel, SourceToken, SignalMapping, SignalColumn, read_wfdb, read_signal_csv, read_signal_json,
    SourceSet, SignalBlock, MedicalError, wfdb_events, wfdb_header,
)
def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



token = SourceToken("wf", 1)
raw = np.zeros((200, 2), dtype="<i2")
raw[175, 0], raw[:, 1] = 100, 10
data = {
    "r.hea": b"r 2 250 200\nr.dat 16 200(0)/mV 16 0 0 100 0 I\nr.dat 16 20(10)/mV 16 0 10 2000 0 II\n",
    "r.dat": raw.tobytes(),
    "r.atr": pack("<HH", (1<<10)+175, 0),
}
window = read_wfdb(SourceSet(data), token, annotations="r.atr", labels={1: "T"})
assert window.events == ((700_000_000, "T"),)
b = window.blocks[0]
assert b.time_ns(175)-b.time_ns(50) == 500_000_000
assert b.channels[0].physical(b.raw[175, 0]) == .5 and b.channels[1].physical(b.raw[175, 1]) == 0.
assert wfdb_events(pack("<HHHHH", 59<<10, 0, 1000, 1025, 0), 1000)[0][0] == 1001000000
rejects(lambda: read_wfdb(SourceSet({**data,"r.dat": data["r.dat"][:-1]}), token), "truncated")
rejects(lambda: read_wfdb(SourceSet({**data,"r.dat": bytes(raw.nbytes)}), token), "wfdb.checksum")
data["r.hea"] = data["r.hea"].replace(b"dat 16", b"dat 777")
assert wfdb_header(SourceSet(data)).samples == 200
rejects(lambda: read_wfdb(SourceSet(data), token), "wfdb.encoding")
parts = {"r.hea": b"r/3 1 500 6\na 2\n~ 2\nb 2"}
for name in "ab":
    parts[name+".hea"] = f"{name} 1 500 2\n{name}.dat 212 1/mV".encode()
    parts[name+".dat"] = bytes((255, 15, 200))
w = read_wfdb(SourceSet(parts), token)
assert w.blocks[0].raw[:, 0].tolist() == [-1, 200]
assert w.blocks[1].first_seq == 4 and w.blocks[1].first_ns == 8_000_000
m = SignalMapping((SignalColumn("x", Channel("x", "mV", .01), missing=(-999,)),), 1000)
csv = read_signal_csv(SourceSet({"t": b"x\n0\n125\n-999"}), token, m).blocks[0]
js = read_signal_json(SourceSet({"t": b'{"s":[{"x":0},{"x":125},{"x":-999}]}'}), token, m, records=("s",)).blocks[0]
stream = SignalBlock(token, (m.columns[0].channel,), [0, 125, -999], 1000, quality=[0,0,1])
for source in (csv, js):
    assert np.array_equal(source.quality, stream.quality)
    assert np.array_equal(source.raw, stream.raw)
    assert np.array_equal(source.timestamps(), stream.timestamps())
rejects(lambda: read_signal_json(SourceSet({"t": b'[{"x":2,"x":3}]'}), token, m), "column")
rejects(lambda: read_signal_json(SourceSet({"t": b"[]"}), token, None), "mapping")
print("波形输入、分段、注记与格式对照通过")
