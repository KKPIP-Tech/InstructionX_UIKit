# -*- coding: utf-8 -*-
"""逐段核验心电文件的版次、区间、损坏与受限压缩。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from binascii import crc_hqx
from struct import pack, pack_into
from InstructionX_UIKit.medical import (SourceSet, SourceToken, Limits, scp_header, read_scp_ecg,
                                       CancelToken, MedicalError)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


token = SourceToken("source", 1)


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


def src(value, **kw):
    return SourceSet({"item": value}, limits=Limits(**kw))


def read(**kw):
    return read_scp_ecg(src(build(**kw)),token).blocks[0]


d = build()
head = scp_header(src(d))
assert head.encoding == "raw" and head.sections[0].version == 20
assert head.field_tree().children[-1].span[1] == len(d)
assert d[slice(*head.leads[0].span)] == pack("<3h", 0,3,-7)
block=read()
assert block.first_seq==2 and block.first_ns==2000000 and block.rate==1000
assert block.raw[:,0].tolist() == [0,3,-7] and block.channels[0].key=="II"
assert block.channels[0].scale == .1 and block.channels[0].unit=="uV"
assert read(enc=1).raw[:,0].tolist() == [0,3,-4]
assert read(enc=2).raw[:,0].tolist() == [0,3,-1]
assert read(coding=19999,signal=bytes([0b01001010,0])).raw[:,0].tolist() == [0,1,-1]
# 每种差分与压缩组合都从给定码字独立恢复，覆盖正负转义及符号边界。
chunks = ("0","100","101","1111111100","1111111101","1111111110"+"10000000",
          "1111111110"+"01111111","1111111111"+"1000000000000000","1111111111"+"0111111111111111")
bits = "".join(chunks)
encoded = int(bits.ljust((len(bits)+15)//16*16, "0"),2).to_bytes((len(bits)+15)//16*2,"big")
assert read(coding=19999,count=9,signal=encoded).raw[:,0].tolist() == [
    0,1,-1,8,-8,-128,127,-32768,32767]
for order, expected in ((0,[0,1,-1]),(1,[0,1,0]),(2,[0,1,1])):
    sample = read(coding=19999,enc=order,signal=bytes([0b01001010,0]))
    assert sample.raw[:,0].tolist() == expected
for kw, code in (({"version":21},"scp.edition"),({"coding":1},"scp.encoding"),
                 ({"flags":5},"scp.reference"),({"bimodal":1},"scp.bimodal"),
                 ({"avm":0},"scp.calibration"),({"enc":9},"scp.encoding")):
    assert scp_header(src(build(**kw))).restriction==code
    rejects(lambda: read(**kw), code)
rejects(lambda:read(shift=1), "scp.directory")
rejects(lambda:read_scp_ecg(src(d[:-1]),token),"scp.truncated")
bad = bytearray(d)
bad[-1]^=128
rejects(lambda:scp_header(src(bytes(bad))),"scp.crc")
pack_into("<H",bad,0,crc_hqx(bad[2:],65535))
rejects(lambda:scp_header(src(bytes(bad))),"scp.section_crc")
rejects(lambda:read(count=4),"scp.length")
rejects(lambda:read(code=255),"scp.identity")
rejects(lambda:read(coding=19999,signal=b"\xff\xff"),"scp.truncated")
rejects(lambda:read(coding=19999,signal=b"\0\1"),"scp.padding")
rejects(lambda:read_scp_ecg(src(d,max_elements=1),token),"limit")
cancel=CancelToken()
cancel.cancel()
rejects(lambda:scp_header(src(d),cancel=cancel),"cancelled")
print("SCP-ECG 2.0 目录、原始与前缀表、差分恢复、缩放、非零时基及拒绝路径通过")

# ECG Toolkit, commit 78970784934e92e54f6ed4e0c29063b13a46eddc，三个原始示例均需由使用者授权提供。
if "UIKIT_ECG_REFERENCES" in os.environ:
    from InstructionX_UIKit.medical import read_dicom_waveform
    import xml.etree.ElementTree as ET
    import numpy as np
    import hashlib

    folder = Path(os.environ["UIKIT_ECG_REFERENCES"])
    hashes = {
        "dcm": "f8f4143c9f602efabd9ca2d89c0ff751740f4c24a2f4e68bb3a1fb13c2c11060",
        "scp": "c7135a29ef2e36b829d0972f3859eee5b7c2f48e6a99af28b19f3a0e1a91edfe",
        "xml": "36d2e5f74ffe3537f44302b77b6da5abe448246122c857f5c81ea0c55f62fb6b",
    }
    files = {}
    for ext, digest in hashes.items():
        path = folder/("Example."+ext)
        assert path.stat().st_size < 1000000
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        files[ext] = data
    header = scp_header(src(files["scp"]))
    assert (header.encoding, header.difference, header.step_us, header.nanovolts) == (
        "standard", 2, 2000, 2500)
    assert len(header.sections) == 8 and all(
        (section.protocol, section.version) == (20,20) for section in header.sections)
    names = {1:"I", 2:"II", 61:"III", 62:"AVR", 63:"AVL", 64:"AVF",
             **{i:"V"+str(i-2) for i in range(3,9)}}
    ref = {}
    xml = ET.fromstring(files["xml"])
    assert all(v.attrib == dict(value="0.002",unit="s") for v in xml.findall(".//{*}increment"))
    for node in xml.findall(".//{*}sequence"):
        digits = node.find("{*}value/{*}digits")
        if digits is not None and len(digits.text.split()) == 5000:
            key = node.find("{*}code").attrib["code"].rsplit("_",1)[-1]
            assert node.find("{*}value/{*}scale").attrib == dict(value="2.5",unit="uV")
            assert node.find("{*}value/{*}origin").attrib == dict(value="0",unit="uV")
            ref[key] = np.array(digits.text.split(), np.int16)
    assert len(ref) == 12
    for ext, reader in (("dcm", read_dicom_waveform), ("scp", read_scp_ecg)):
        record = reader(src(files[ext]), token).blocks[0]
        assert record.raw.shape == (5000,12) and record.rate == 500 and record.first_ns == 0
        for i, ch in enumerate(record.channels):
            assert ch.scale == 2.5 and ch.unit == "uV" and ch.zero == 0
            name = names[int(ch.key.split("-")[-1])] if ext == "dcm" else ch.key.upper()
            assert np.array_equal(record.raw[:,i], ref[name])
            anchors = [0,2500,4999]
            assert np.array_equal(record.raw[anchors,i]*ch.scale, ref[name][anchors]*2.5)
            assert [(record.first_ns+j*1_000_000_000//record.rate) for j in anchors] == [
                0,5_000_000_000,9_998_000_000]
    print("外部参考已核验，12 导联 60000 个 SCP、DICOM 和 XML 样本全等")
else:
    print("[跳过] 未配置 UIKIT_ECG_REFERENCES，三种外部原件待核对")
