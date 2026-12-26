# -*- coding: utf-8 -*-
"""设备表格的显式列、时间、缺测和歧义。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from dataclasses import replace

from InstructionX_UIKit.medical import (
    SourceToken, SourceSet, Channel, SignalMapping, SignalColumn, read_signal_csv, MedicalError,
)
def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



m = SignalMapping((SignalColumn("value", Channel("x", "mV", .01), (-999,)),), 1000,
                  time="t", time_scale_ns=1_000_000)


def parse(data, mapping=m):
    return read_signal_csv(SourceSet({"table": data.encode()}), SourceToken("source", 1), mapping)


w = parse("t,value\n0,0\n1,125\n2,-999\n5,4")
a, b = w.blocks
assert a.raw[:, 0].tolist() == [0, 125, -999]
assert a.quality[:, 0].tolist() == [0, 0, 1]
assert a.channels[0].physical(a.raw[1, 0]) == 1.25
assert b.first_ns == 5000000 and b.first_seq == 3
rejects(lambda: parse("t,value\n0,1,3"), "column")
rejects(lambda: parse("t,value\n0,1\n0,4"), "order")
rejects(lambda: parse('t,value\n0,"1,25"'), "number")
rejects(lambda: parse("t,t,value\n0,1,2"), "column")
rejects(lambda: parse("t,value\n0,1", None), "mapping")
w = parse("t;value\n0;1,25", replace(m, decimal=",", delimiter=";"))
assert w.blocks[0].raw[0, 0] == 1.25
print("设备波形表显式映射通过")
