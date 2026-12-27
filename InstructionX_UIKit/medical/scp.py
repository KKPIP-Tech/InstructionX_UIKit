# -*- coding: utf-8 -*-
"""SCP-ECG 的目录、逐段完整性和独立节律波。仅对显式版次与编码提供样本。"""

from binascii import crc_hqx
from dataclasses import dataclass
from fractions import Fraction
from struct import iter_unpack, unpack_from

import numpy as np

from .documents import FieldTree
from .models import Channel, SignalBlock, SignalWindow
from .source import CancelToken, MedicalError


_LEADS = {1:"I", 2:"II", 3:"V1", 4:"V2", 5:"V3", 6:"V4", 7:"V5", 8:"V6", 9:"V7",
          61:"III", 62:"aVR", 63:"aVL", 64:"aVF", 65:"-aVR", 66:"V8", 67:"V9"}


@dataclass(frozen=True, slots=True)
class ScpSection:
    """原件中的零基字节位置和长度。目录的首字节编号另从一开始。"""

    number: int
    start: int
    size: int
    version: int
    protocol: int


@dataclass(frozen=True, slots=True)
class ScpLead:
    """保留文件内导联编号、首末样本编号和压缩前的时间跨度。"""

    code: int
    first: int
    last: int
    span: tuple[int, int]

    @property
    def count(self):
        return self.last-self.first+1


@dataclass(frozen=True, slots=True)
class ScpHeader:
    """无法解码时仍可核对已通过 CRC 校验的区段，绝不返回患者信息段的原文。"""

    sections: tuple[ScpSection, ...]
    leads: tuple[ScpLead, ...] = ()
    step_us: int = 0
    nanovolts: int = 0
    difference: int = 0
    encoding: str = ""
    restriction: str = ""

    def field_tree(self):
        parts = []
        for s in self.sections:
            fields = []
            start = s.start+16
            if s.number == 3:
                for i, lead in enumerate(self.leads):
                    pos = start+2+9*i
                    fields.append(FieldTree(str(i+1), str(lead.code), span=(pos+8,pos+9),
                                            mapped=_LEADS.get(lead.code, ""),
                                            metadata={"first":lead.first, "last":lead.last,
                                                      "samples":lead.span}))
            if s.number == 6 and self.leads:
                fields.append(FieldTree("AVM", str(self.nanovolts), span=(start,start+2),
                                        mapped="scale", metadata={"unit":"nV"}))
                fields.append(FieldTree("interval", str(self.step_us), span=(start+2,start+4),
                                        mapped="period", metadata={"unit":"µs"}))
            parts.append(FieldTree(str(s.number), children=tuple(fields), span=(s.start,s.start+s.size),
                                   metadata={"version":s.version, "protocol":s.protocol}))
        return FieldTree("SCP-ECG", children=tuple(parts),
                         metadata={"encoding":self.encoding, "restriction":self.restriction})


def _section(data, offset):
    if offset < 6 or offset+16 > len(data):
        raise MedicalError("scp.truncated")
    crc, num, size, ver, proto = unpack_from("<HHIBB", data, offset)
    if size < 16 or size & 1 or offset+size > len(data):
        raise MedicalError("scp.length")
    if crc_hqx(data[offset+2:offset+size], 65535) != crc:
        raise MedicalError("scp.section_crc")
    return ScpSection(num, offset, size, ver, proto)


def _parse(source, cancel):
    if source.size() < 22:
        raise MedicalError("scp.truncated")
    if source.size() > min(128 << 20, source.limits.decoded_bytes):
        raise MedicalError("limit")
    data = memoryview(source.read(cancel=cancel))
    crc, length = unpack_from("<HI", data)
    if length != len(data):
        raise MedicalError("scp.truncated" if length > len(data) else "scp.length")
    if crc_hqx(data[2:], 65535) != crc:
        raise MedicalError("scp.crc")
    first = _section(data, 6)
    if first.number or first.size < 136 or (first.size-16)%10 or bytes(data[16:22]) != b"SCPECG":
        raise MedicalError("scp.directory")
    if (first.size-16)//10 > min(source.limits.max_elements, 65536):
        raise MedicalError("limit")
    slots = {}
    for key, size, pos in iter_unpack("<HII", data[22:first.size+6]):
        if key in slots or (not size and pos) or (size and (pos < 7 or size < 16)):
            raise MedicalError("scp.directory")
        slots[key] = (pos-1, size)
    if any(k not in slots for k in range(12)) or not slots[1][1] or slots[0] != (6,first.size):
        raise MedicalError("scp.directory")
    end = 6
    sections = {}
    for num, (start, size) in sorted(slots.items(), key=lambda pair:pair[1][0]):
        if not size:
            continue
        cancel.check()
        if start != end:
            raise MedicalError("scp.directory")
        part = first if not num else _section(data, start)
        if (num, size) != (part.number, part.size):
            raise MedicalError("scp.directory")
        end = start+size
        sections[num] = part
    if end != len(data):
        raise MedicalError("scp.directory")
    seq = tuple(sections.values())
    if any((part.version, part.protocol) != (20, 20) for part in seq if part.number <= 11):
        return ScpHeader(seq, restriction="scp.edition"), data
    if 3 not in sections or 6 not in sections:
        return ScpHeader(seq, restriction="scp.no_rhythm"), data
    three, six = sections[3], sections[6]
    if three.size < 18 or six.size < 22:
        raise MedicalError("scp.truncated")
    count, flags = unpack_from("<BB", data, three.start+16)
    if not count or three.size != 18+9*count+count%2 or six.size < 22+2*count:
        raise MedicalError("scp.leads")
    if count > source.limits.max_elements:
        raise MedicalError("limit")
    avm, step, diff, bimodal = unpack_from("<HHBB", data, six.start+16)
    cursor = six.start+22+2*count
    leads = []
    total = 0
    for i in range(count):
        a,b,key = unpack_from("<IIB", data, three.start+18+9*i)
        size, = unpack_from("<H", data, six.start+22+2*i)
        if a < 1 or b < a or not size or cursor+size > six.start+six.size:
            raise MedicalError("scp.leads")
        lead = ScpLead(key, a, b, (cursor, cursor+size))
        total += lead.count
        leads.append(lead)
        cursor += size
    if six.start+six.size-cursor not in (0, 1):
        raise MedicalError("scp.length")
    limits = source.limits
    if total > limits.max_elements:
        raise MedicalError("limit")
    limits.product(total, itemsize=12)
    encoding = "raw"
    if 2 in sections:
        two = sections[2]
        if two.size < 18:
            raise MedicalError("scp.truncated")
        table, = unpack_from("<H", data, two.start+16)
        if two.size == 18 and table == 19999:
            encoding = "standard"
        elif two.size != 18 or table:
            encoding = "custom"
    reason = ("scp.reference" if flags & 1 else "scp.bimodal" if bimodal else
              "scp.encoding" if diff not in (0, 1, 2) or encoding == "custom" else
              "scp.calibration" if not avm or not step else "")
    return ScpHeader(seq, tuple(leads), step, avm, diff, encoding, reason), data


def scp_header(source, *, cancel=None):
    """核验完整性、版本和各段范围。restriction 非空时不提供节律波。"""
    return _parse(source, cancel or CancelToken(source.limits.timeout_ms))[0]


def _standard(raw, count, cancel):
    """标准前缀表，按高位在先取符号并核对尾部填充范围。"""
    result = np.empty(count, dtype=np.int64)
    offset = 0
    bits = 0
    buf = 0

    def take(n):
        nonlocal bits, buf, offset
        while bits < n:
            if offset >= len(raw):
                raise MedicalError("scp.truncated")
            buf = (buf << 8) | raw[offset]
            offset += 1
            bits += 8
        bits -= n
        value = buf >> bits
        buf &= (1 << bits)-1
        return value

    for i in range(count):
        if not i % 1024:
            cancel.check()
        length = 0
        while length < 9 and take(1):
            length += 1
        if length == 9:
            width = 16 if take(1) else 8
            number = take(width)
            if number & (1 << (width-1)):
                number -= 1 << width
        elif length:
            number = -length if take(1) else length
        else:
            number = 0
        result[i] = number
    if (len(raw)-offset)*8+bits > 15 or buf or any(raw[offset:]):
        raise MedicalError("scp.padding")
    return result


def read_scp_ecg(source, token, *, names=None, cancel=None):
    """按导联码或调用者传入的逐列键解码，不补缺失导联，不拼接非同步时间段。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    info, data = _parse(source, cancel)
    if info.restriction:
        raise MedicalError(info.restriction)
    if names is None:
        names = tuple(_LEADS.get(lead.code, "") for lead in info.leads)
    else:
        names = tuple(names)
    if (len(names) != len(info.leads) or any(not isinstance(k, str) or not k for k in names)
            or len(set(names)) != len(names)):
        raise MedicalError("scp.identity")
    groups = {}
    for name, lead in zip(names, info.leads):
        cancel.check()
        raw = data[slice(*lead.span)]
        if info.encoding == "raw":
            if len(raw) != lead.count*2:
                raise MedicalError("scp.length")
            values = np.frombuffer(raw, dtype="<i2").astype(np.int64)
        else:
            values = _standard(raw, lead.count, cancel)
        if info.difference == 1:
            np.cumsum(values, out=values)
        elif info.difference == 2 and len(values) > 1:
            values[1] -= values[0]
            np.cumsum(values[1:], out=values[1:])
            np.cumsum(values, out=values)
        if values.min() < -32768 or values.max() > 32767:
            raise MedicalError("scp.range")
        groups.setdefault((lead.first, lead.last), []).append((
            Channel(name, "uV", info.nanovolts/1000, calibration="SCP-ECG"), values.astype(np.int16)))
    blocks = []
    for (a, b), group in groups.items():
        cancel.check()
        blocks.append(SignalBlock(token, tuple(c for c, _ in group), np.column_stack([v for _, v in group]),
                                  Fraction(1000000, info.step_us), a-1, (a-1)*info.step_us*1000))
    cancel.check()
    return SignalWindow(tuple(blocks))
