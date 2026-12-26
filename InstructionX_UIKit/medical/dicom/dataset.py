# -*- coding: utf-8 -*-
"""DICOM Part 10 元素树。保留原字节范围，显式长度的大载荷跳过不展开。"""

from __future__ import annotations

from dataclasses import dataclass
from struct import unpack, unpack_from, calcsize
from types import MappingProxyType

from ._encapsulated import ENCAPSULATED
from ..documents import FieldTree
from ..source import CancelToken, MedicalError, SourceSet

IMPLICIT = "1.2.840.10008.1.2"
EXPLICIT = IMPLICIT + ".1"
_NATIVE = (IMPLICIT, EXPLICIT)
_SHORT = frozenset("AE AS AT CS DA DS DT FL FD IS LO LT PN SH SL SS ST TM UI UL US".split())
_LONG = frozenset("OB OD OF OL OV OW SQ SV UC UN UR UT UV".split())
_NUMBER = dict(US="H", SS="h", UL="I", SL="i", FL="f", FD="d", UV="Q", SV="q")
_TAGS = {
    vr: set(map(lambda x: int(x, 16), tags.split())) for vr, tags in {
        "UI": "00687004 0040A124 30060024 00620021 00020002 00020003 00020010 00080016 00080018 0020000D 0020000E 00200052 00081150 00081155 00041510 00041511 00041512",
        "UL": "00420015 0040DB73 0040A163 00186016 00186018 0018601A 0018601C 0018601E 00020000 003A0010 00041200 00041202 00041400 00041420 00209157 00209057 00209128",
        "AT": "00280009 00209165 00209167",
        "FL": "00700010 00700011 00700014 00700103 00700022 00209241 00209245",
        "FD": "0040A161 00186028 0018602A 0018602C 0018602E 00189082 00189087 00189089 00209153",
        "US": ("00700020 00700021 00700042 00700066 00700401 0062000D 0062000E 00186012 00186014 00186024 00186026 003A0005 003A0202 003A021A 54001004 00280002 00280006 00280010 00280011 00280100 "
               "00280101 00280102 00280103 00280120 00280121 00620004 0062000B 00041410 00041212 00281101 00281102 00281103"),
        "SQ": ("00700308 00700309 0070030A 00082228 00082218 00540220 0070005A 00283110 20500010 00700209 00700231 00700232 00700233 0040A504 0040A301 0040A360 0040A375 0040A385 00089124 00620003 0062000F 00620011 00186011 003A0200 003A0208 003A0209 003A0211 54000100 0040B020 00041220 00081115 00081140 "
               "00082112 52009229 52009230 00289110 00289132 00289145 00209111 00209113 00209116 "
               "00209222 00209221 00189114 00189117 00189076 00189118 00620002 0062000A 0040A730 0040A043 0040A168 0040A300 004008EA "
               "00700001 00700008 00700009 00700060 00081199 00081110 0008114A 00089215 00283000 00283010"),
        "DS": ("300600C6 00181164 00182010 00700101 003A001A 003A0210 003A0212 003A0213 003A0214 003A0215 003A0218 00181068 00181066 00180050 00180088 "
               "00200032 00200037 00280030 00281050 00281051 00281052 00281053 00181063 00181065 0040A30A"),
        "IS": "00700062 00700102 00081160 00200011 00200013 00280008 00280034 00200100 00200012 00180086",
        "CS": ("0070030C 00080068 00280A02 00185101 00200020 00200062 00700002 00700003 00700004 00700005 00700012 00700015 00700024 00700041 00700100 00281056 20500020 "
               "0040A010 0040A050 00080105 00480301 00620008 00620010 00620013 00189361 00282110 00282114 00080005 00080008 00080060 00280004 00281054 54001006 003A0205 00041430 00041500 00620001 0040A040 00700023"),
        "OB": "00420011",
        "LO": "00420012 00420014 00280A04 00081030 0008103E 00080104 00100020 00620005 003A0020",
        "SH": "00080103 0040DB00 00209056 00080100 00080102 003A0203 00080050",
        "PN": "00100010 0040A123",
        "SL": "0040A162 00700052 00700053",
        "ST": "00700006",
        "DA": "0040A121",
        "TM": "0040A122",
        "DT": "0040A120",
        "UC": "00080119",
        "UR": "00687005 00080120",
        "OW": "7FE00010 54001010 5400100A 00281201 00281202 00281203",
        "OF": "7FE00008",
        "OD": "7FE00009",
        "UT": "0040A160",
    }.items()
}
_VR = {tag: vr for vr, tags in _TAGS.items() for tag in tags}
_CHARSETS = {"": "ascii", "ISO_IR 6": "ascii", "ISO_IR 100": "latin1", "ISO_IR 192": "utf8",
             "GB18030": "gb18030", "GBK": "gbk", "ISO_IR 144": "iso8859_5", "ISO_IR 126": "iso8859_7"}
_ITEM, _ITEM_END, _SEQ_END = 0xFFFEE000, 0xFFFEE00D, 0xFFFEE0DD
_INDEFINITE = 0xffffffff


@dataclass(frozen=True, slots=True)
class Element:
    """偏移量指向源文件，片段记录只包含起点和长度。"""

    tag: int
    vr: str
    offset: int
    length: int
    items: tuple = ()
    fragments: tuple = ()


@dataclass(frozen=True, slots=True)
class Dataset:
    """同一资源内的元素映射。嵌套项目具有独立私有创建者作用域。"""

    source: SourceSet
    name: str
    elements: object
    syntax: str
    offset: int = 0
    encoding: str = "ascii"

    def items(self, tag):
        """读取序列项，缺失时为空元组。"""
        e = self.elements.get(tag)
        return e.items if e else ()

    def bytes(self, tag, *, cancel=None):
        """显式授权后按需读取元素的原始字节，封装像素须按片段读取。"""
        e = self.elements.get(tag)
        if e is None or e.fragments or e.vr == "SQ":
            raise MedicalError("dicom.element")
        return self.source.read(self.name, offset=e.offset, length=e.length, cancel=cancel)

    def value(self, tag, default=None, *, vr=None):
        """返回单个短字段或多值元组，禁止隐式展开二进制与大字段。"""
        e = self.elements.get(tag)
        if e is None or not e.length:
            return default
        kind = vr or e.vr
        if e.length > 65536 or kind in ("SQ", "UN", "OB", "OW", "OF", "OD", "OL", "OV"):
            raise MedicalError("dicom.binary")
        data = self.bytes(tag)
        if kind == "AT":
            if len(data) % 4:
                raise MedicalError("dicom.length")
            values = tuple((g << 16) | k for g, k in (
                unpack_from("<HH", data, i) for i in range(0, len(data), 4)))
        elif kind in _NUMBER:
            code = _NUMBER[kind]
            n, remainder = divmod(len(data), calcsize("<"+code))
            if remainder:
                raise MedicalError("dicom.length")
            values = unpack("<"+str(n)+code, data)
        else:
            try:
                values = tuple(data.rstrip(b"\0 ").decode(self.encoding).split("\\"))
            except (LookupError, UnicodeError):
                raise MedicalError("dicom.charset") from None
        return values[0] if len(values) == 1 else values

    def number(self, tag, default=None, *, integer=False):
        """检查单个数值字段，禁止以缺省值掩盖非法数值。"""
        from math import isfinite
        value = self.value(tag)
        if value is None:
            return default
        try:
            v = float(value)
            if not isfinite(v) or integer and v != int(v):
                raise ValueError
            return int(v) if integer else v
        except (TypeError, ValueError, OverflowError):
            raise MedicalError("dicom.number") from None

    def private(self, group, creator, offset, *, vr=None):
        """仅在本层匹配组、创建者和块内偏移，不沿用父序列的保留号。"""
        if not group % 2 or not 0 <= offset <= 255 or not creator:
            raise MedicalError("dicom.private")
        slots = [tag & 255 for tag in self.elements if tag >> 16 == group and 16 <= tag & 65535 <= 255
                 and self.value(tag, vr="LO") == creator]
        if len(slots) > 1:
            raise MedicalError("dicom.private_ambiguous")
        if not slots:
            return None
        key = (group << 16) | (slots[0] << 8) | offset
        return self.elements.get(key) if vr is None else self.value(key, vr=vr)

    def field_tree(self, allowed=()):
        """默认只返回标签和字节范围。只对允许的短字段取值，不显示私有原文。"""
        allowed = frozenset(allowed)
        nodes = []
        for tag, e in self.elements.items():
            value = ""
            permission = tag in allowed and not tag >> 16 & 1
            if permission and e.length <= 4096 and not e.items:
                try:
                    field = self.value(tag, "")
                    value = "\\".join(map(str, field)) if isinstance(field, tuple) else str(field)
                except MedicalError:
                    pass
            items = tuple(item.field_tree(allowed) for item in e.items)
            nodes.append(FieldTree(f"({tag >> 16:04X},{tag & 65535:04X})", value, items,
                                   (e.offset, e.offset+e.length), self.encoding,
                                   metadata={"vr": e.vr, "size": e.length, "tag": tag,
                                             "allowed": permission, "private": bool(tag >> 16 & 1)}))
        return FieldTree("DICOM", children=tuple(nodes), metadata={"syntax": self.syntax})


def is_dicom(prefix):
    """探测 Part 10 前缀。无前缀数据集需显式提供传输语法。"""
    return prefix[128:132] == b"DICM"


class _Reader:
    """顺序窗口缓存。跳过大字段时仅移动游标，绝不扫描载荷寻找定界标记。"""

    def __init__(self, source, name, cancel, dictionary):
        self.source, self.name, self.cancel = source, name, cancel
        self.size = source.size(name)
        self.limits = source.limits
        self.start, self.cache = 0, b""
        self.total = 0
        self.dictionary = dictionary or {}

    def get(self, offset, n):
        if offset < 0 or n < 0 or offset+n > self.size:
            raise MedicalError("truncated")
        if not self.start <= offset or offset+n > self.start+len(self.cache):
            self.cache = self.source.read(self.name, offset=offset, length=min(self.size-offset, max(n, 8192)),
                                          cancel=self.cancel)
            self.start = offset
        return self.cache[offset-self.start:offset-self.start+n]

    def tick(self):
        self.total += 1
        if self.total > self.limits.max_elements:
            raise MedicalError("limit")
        if self.total % 256 == 0:
            self.cancel.check()

    def header(self, offset, explicit):
        head = self.get(offset, 8)
        group, element = unpack_from("<HH", head)
        tag = group << 16 | element
        if group == 0xfffe or not explicit:
            vr = self.dictionary.get(tag, _VR.get(tag, "UN"))
            return tag, vr, unpack_from("<I", head, 4)[0], offset+8
        vr = head[4:6].decode("ascii", "replace")
        if vr in _SHORT:
            return tag, vr, unpack_from("<H", head, 6)[0], offset+8
        if vr not in _LONG or head[6:] != b"\0\0":
            raise MedicalError("dicom.vr")
        return tag, vr, unpack("<I", self.get(offset+8, 4))[0], offset+12

    def sequence(self, pos, stop, length, syntax, depth, charset, fragments):
        items = []
        limit = stop if length == _INDEFINITE else pos+length
        while pos < limit:
            self.tick()
            start = pos
            tag, _, n, pos = self.header(pos, False)
            if tag == _SEQ_END and not n and length == _INDEFINITE:
                return pos, tuple(items)
            if tag != _ITEM or (n != _INDEFINITE and (pos+n > limit or n % 2)):
                raise MedicalError("dicom.item")
            if fragments:
                if n == _INDEFINITE:
                    raise MedicalError("dicom.fragment")
                items.append((pos, n))
                pos += n
            else:
                pos, item = self.dataset(pos, limit if n == _INDEFINITE else pos+n,
                                         syntax, depth+1, charset, start, n == _INDEFINITE)
                items.append(item)
        if pos != limit or length == _INDEFINITE:
            raise MedicalError("truncated")
        return pos, tuple(items)

    def dataset(self, pos, stop, syntax, depth=0, charset="ascii", start=0, delimiter=False, *, meta=False):
        if depth > min(96, self.limits.max_depth):
            raise MedicalError("limit")
        elements = {}
        ended = False
        while pos < stop:
            if meta and self.get(pos, 2) != b"\x02\x00":
                break
            self.tick()
            tag, vr, n, pos = self.header(pos, syntax != IMPLICIT)
            if tag == _ITEM_END and delimiter and not n:
                ended = True
                break
            if tag >> 16 == 0xfffe or tag in elements:
                raise MedicalError("dicom.structure")
            if n != _INDEFINITE and (pos+n > stop or n % 2):
                raise MedicalError("truncated" if pos+n > stop else "dicom.length")
            if vr == "SQ" or n == _INDEFINITE:
                frag = tag == 0x7FE00010
                end, parts = self.sequence(pos, stop, n, syntax, depth, charset, frag)
                elements[tag] = Element(tag, vr, pos, end-pos, () if frag else parts, parts if frag else ())
                pos = end
            else:
                elements[tag] = Element(tag, vr, pos, n)
                if tag == 0x00080005 and n <= 128:
                    code = self.get(pos, n).rstrip(b"\0 ").decode("ascii", "replace")
                    charset = _CHARSETS.get(code, "unknown-dicom")
                pos += n
        if delimiter and not ended or pos > stop:
            raise MedicalError("truncated")
        return pos, Dataset(self.source, self.name, MappingProxyType(elements), syntax, start, charset)


def read_dicom(source: SourceSet, *, name=None, syntax=None, cancel=None, dictionary=None,
               extra_syntaxes=()):
    """读取 Part 10 或显式指定语法的裸数据集。额外语法须具备显式小端元素布局。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    cancel.check()
    reader = _Reader(source, name or source.primary, cancel, dictionary)
    offset, meta = 0, {}
    if reader.size >= 132 and is_dicom(reader.get(0, 132)):
        offset, group = reader.dataset(132, reader.size, EXPLICIT, meta=True)
        meta = group.elements
        detected = group.value(0x00020010)
        if not detected or syntax and detected != syntax:
            raise MedicalError("dicom.syntax")
        syntax = detected
    if syntax not in _NATIVE and syntax not in ENCAPSULATED and syntax not in extra_syntaxes:
        raise MedicalError("dicom.syntax")
    _, dataset = reader.dataset(offset, reader.size, syntax)
    if not dataset.elements or meta.keys() & dataset.elements.keys():
        raise MedicalError("dicom.structure")
    cancel.check()
    return Dataset(source, reader.name, MappingProxyType({**meta, **dataset.elements}), syntax, offset,
                   dataset.encoding)
