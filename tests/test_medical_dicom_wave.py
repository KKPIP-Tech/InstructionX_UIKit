# -*- coding: utf-8 -*-
"""复用组、定标、缺路、时间偏移、定界元素与单路无效码。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from struct import pack
from InstructionX_UIKit.medical import SourceSet, MedicalError, SourceToken, read_dicom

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

import numpy as np
from InstructionX_UIKit.medical import read_dicom_waveform
from InstructionX_UIKit.medical.ecg import LEADS
from InstructionX_UIKit.medical._signals import traces

token = SourceToken("code", 1)


def dataset(rate=500, mode="SS", implicit=False):
    def e(tag, vr, data):
        return element(tag, vr, data, implicit=implicit)

    defs = []
    for i, name in enumerate(LEADS):
        row = e(0x003A0203, "SH", name)
        if name != "V6":
            row += (e(0x003A0210, "DS", "10")+e(0x003A0211, "SQ", item(e(0x00080100, "SH", "uV")))
                    +e(0x003A0212, "DS", "0.5")+e(0x003A0213, "DS", str(i*5)))
        row += e(0x003A0215, "DS", "1" if name == "V5" else "0")
        defs.append(item(row+e(0x003A021A, "US", 16)))
    values = np.tile(np.arange(12), (1000, 1)).astype("<i2")
    values[100, 1], values[225, 1] = 20, 220
    values[300:620, 8] = -32768
    group = (e(0x003A0005, "US", 12)+e(0x003A0010, "UL", len(values))+e(0x003A001A, "DS", str(rate))
             +e(0x003A0200, "SQ", b"".join(defs))+e(0x54001004, "US", 16)
             +e(0x54001006, "CS", mode)+e(0x5400100A, "OW", pack("<h", -32768))
             +e(0x54001010, "OW", values.tobytes()))
    seq = e(0x54000100, "SQ", item(group))
    return SourceSet({"a": part10(seq, "1.2.840.10008.1.2" if implicit else "1.2.840.10008.1.2.1")})


if __name__ == "__main__":
    for implicit in (False, True):
        doc = read_dicom(dataset(implicit=implicit))
        series = traces(read_dicom_waveform(doc, token))
        a, b = (series["II"].sample(i) for i in (100, 225))
        assert a.value == 105 and b.value-a.value == 1000 and a.channel.unit == "uV"
        assert b.time_ns-a.time_ns == 250_000_000
        assert series["V5"].sample(0).time_ns == 2_000_000
        assert series["V6"].sample(0).value is None
        series = traces(read_dicom_waveform(dataset(1000, implicit=implicit), token))
        assert list(series["V3"].gaps((0, 10**9))) == [(300000000, 620000000)]
        assert series["V1"].continuous(0, 999)
    rejects(lambda: read_dicom_waveform(dataset(mode="AB"), token), "wave.encoding")
    rejects(lambda: read_dicom_waveform(dataset(), token, group=1), "wave.group")
    rejects(lambda: read_dicom(SourceSet({"a": dataset().read()[:-1]})), "truncated")
    ignored = element(0x00100010, "PN", "X")
    seq = (pack("<HH2sHI", 0x3a, 0x200, b"SQ", 0, 0xffffffff)+pack("<HHI", 0xfffe, 0xe000, 0xffffffff)
           +ignored+pack("<HHI", 0xfffe, 0xe00d, 0)+pack("<HHI", 0xfffe, 0xe0dd, 0))
    d = read_dicom(SourceSet({"s": part10(seq)}))
    inner = d.items(0x003A0200)[0]
    assert inner.field_tree().children[0].value == ""
    assert inner.field_tree([0x00100010]).children[0].value == "X"
    print("显式与隐式小端复用组、定标、错位和缺口通过")
