# -*- coding: utf-8 -*-
"""只读 HL7 v2 ER7 结构，保留分隔、重复序号和原文字节边界，不作业务解释。"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
import re

from ._positions import Positions
from .models import DocumentRef
from .source import CancelToken, MedicalError


_VERSIONS = frozenset(("2.1","2.2","2.3","2.3.1","2.4","2.5","2.5.1","2.6","2.7",
                       "2.7.1","2.8","2.8.1","2.8.2","2.9","2.9.1"))
_CODECS = {"":"ascii", "ASCII":"ascii", "UNICODE UTF-8":"utf8", "8859/1":"latin1",
           "GB 18030-2000":"gb18030"}
_MESSAGES = {"ADT", "ORM", "OML", "ORU", "ACK"}


@dataclass(frozen=True, slots=True)
class Hl7Field:
    """每个叶子保留一至五级序号、字节范围和解码值，空分量参与位置编号。"""

    path: tuple
    span: tuple
    value: str = field(repr=False)
    children: tuple = ()


@dataclass(frozen=True, slots=True)
class Hl7Message:
    """单条消息及结构诊断。issue 非空时只允许查看原文和失败偏移。"""

    ref: DocumentRef
    raw: bytes = field(repr=False)
    encoding: str
    charset: str
    version: str
    separators: str
    message: str
    segments: tuple = field(repr=False)
    issue: str = ""
    offset: int = 0
    _starts: tuple = field(default=(),repr=False)

    def at(self, path):
        """按段行、字段、重复、分量、子分量的一基路径查找。"""
        if not path or not self.segments:
            return None
        children = self.segments
        for n in path:
            if type(n) is not int or not 1<=n<=len(children):
                return None
            node = children[n-1]
            children = node.children
        return node

    def locate(self, byte, end=None):
        """返回包含原文选区的最深字段，跨段选区仅定位开始段。"""
        if not self.segments or not 0 <= byte <= len(self.raw):
            return None
        k = bisect_right(self._starts,byte)-1
        if k < 0:
            return None
        node = self.segments[k]
        right = byte if end is None else end
        while True:
            child = next((c for c in node.children if c.span[0] <= byte <= right <= c.span[1]),None)
            if child is None:
                return node
            node = child

    def segment_key(self, line):
        """返回段代码及同名段在本消息中的一基序号。"""
        item = self.at((line,))
        if item is not None:
            return item.value, self._ordinals[line-1]

    _ordinals: tuple = field(default=(),repr=False)


class _Issue(Exception):
    pass


def _ranges(text, a, b, sep, escape):
    start = a
    while a < b:
        if text[a] == escape:
            closing = text.find(escape,a+1,b)
            if closing == -1:
                raise _Issue("escape",a)
            a = closing+1
        elif text[a] == sep:
            yield start,a
            a += 1
            start = a
        else:
            a += 1
    yield start,b


def _unescape(value, sep, encoding, start):
    esc = sep[3]
    if esc not in value:
        return value
    table = dict(zip("FSRET",sep))
    if len(sep)==6:
        table["P"] = sep[5]
    out = []
    i = 0
    while i < len(value):
        p = value.find(esc,i)
        if p == -1:
            out.append(value[i:])
            break
        end = value.find(esc,p+1)
        if end < 0 or end == p+1:
            raise _Issue("escape",start+p)
        key = value[p+1:end]
        out.append(value[i:p])
        if key.startswith("X"):
            if not re.fullmatch(r"X(?:[0-9A-Fa-f]{2})+",key):
                raise _Issue("escape",start+p)
            try:
                decoded = bytes.fromhex(key[1:]).decode(encoding)
            except UnicodeError:
                decoded = value[p:end+1]
            out.append(decoded)
        else:
            out.append(table.get(key,value[p:end+1]))
        i = end+1
    return "".join(out)


def read_hl7(source, ref, *, charset=None, versions=None, cancel=None):
    """读取单条 ER7。未知字符集、分隔定义、版本和类型返回带原因的原文对象。"""
    limits = source.limits
    cancel = cancel or CancelToken(limits.timeout_ms)
    if source.size() > min(limits.decoded_bytes, 32<<20) or not isinstance(ref,DocumentRef):
        raise MedicalError("hl7.limit")
    raw = source.read(cancel=cancel)
    codec = "latin1"
    sep = message = version = name = ""

    def failed(reason, offset):
        return Hl7Message(ref,raw,codec,name,version,sep,message,(),"hl7."+reason,offset)

    if not raw.startswith(b"MSH") or len(raw)<9:
        return failed("header",0)
    split_at = raw.find(raw[3:4],4,10)
    if split_at not in (8,9):
        return failed("separators",3)
    sep = raw[3:split_at].decode("latin1")
    if len(set(sep))!=len(sep) or not all("!"<=c<="~" for c in sep):
        return failed("separators",3)
    head = re.split(rb"[\r\n]",raw,maxsplit=1)[0]
    if len(head)>65536:
        return failed("header",0)
    # MSH-2 内的转义符是定义本身。优先按宿主明确交付的字符集解码。
    parts = head[split_at+1:].split(raw[3:4])
    if len(parts)>15:
        name = parts[15].decode("latin1")
    if charset is not None:
        if name and charset!=name:
            return failed("charset",max(0,head.rfind(parts[15])))
        name = charset
    if name not in _CODECS:
        return failed("charset",max(0,head.rfind(parts[15])) if len(parts)>15 else 0)
    codec = _CODECS[name]
    try:
        raw.decode(codec)
    except UnicodeDecodeError as exc:
        codec = "latin1"
        return failed("encoding",exc.start)
    lf = re.search(rb"(?<!\r)\n",raw)
    if lf:
        return failed("terminator",lf.start())
    loc = Positions(raw,codec,cancel)
    text = loc.text
    field_sep, component, repeat, escape, sub = sep[:5]
    count = 0

    def reserve():
        nonlocal count
        count += 1
        if count>limits.max_elements:
            raise MedicalError("hl7.limit")
        if count%1024==1:
            cancel.check()

    def entry(path, a, b, special=False):
        reserve()
        span = loc.byte_at(a),loc.byte_at(b)
        value = text[a:b]
        if special:
            return Hl7Field(path,span,value)
        if len(path)==5 or not value:
            return Hl7Field(path,span,_unescape(value,sep,codec,a))
        # 非空字段从重复到子分量都使用明确的一基坐标。
        char = (repeat,component,sub)[len(path)-2]
        ranges = _ranges(text,a,b,char,escape)
        children = tuple(entry((*path,i),left,right) for i,(left,right) in enumerate(ranges,1))
        return Hl7Field(path,span,value,children)

    segments, ordinals, counts = [], [], Counter()
    if limits.max_depth < 5:
        raise MedicalError("hl7.limit")
    try:
        a = 0
        while a<len(text):
            b = text.find("\n",a)
            if b==-1:
                b = len(text)
            reserve()
            code = text[a:a+3]
            line = len(segments)+1
            if (not re.fullmatch("[A-Z][A-Z0-9]{2}",code) or (a+3<b and text[a+3]!=field_sep)
                    or line>1 and code=="MSH"):
                raise _Issue("segment",a)
            fields = []
            pos = a+4
            if line==1:
                fields.extend((entry((line,1),3,4,True),entry((line,2),4,split_at,True)))
                pos = split_at+1
            if pos<=b:
                for left,right in _ranges(text,pos,b,field_sep,escape):
                    fields.append(entry((line,len(fields)+1),left,right))
            if line==1:
                if len(fields)<12:
                    raise _Issue("header",b)
                version = fields[11].value.split(component,1)[0]
                message = fields[8].value
                if (version not in _VERSIONS or versions is not None and version not in versions
                        or len(sep)==6 and version in {"2.1","2.2","2.3","2.3.1","2.4","2.5","2.5.1","2.6"}):
                    return failed("version",fields[11].span[0])
                if message.split(component,1)[0] not in _MESSAGES:
                    return failed("message",fields[8].span[0])
                if len(fields)>=18 and fields[17].value and fields[17].value!=name:
                    return failed("charset",fields[17].span[0])
            counts[code]+=1
            ordinals.append(counts[code])
            segments.append(Hl7Field((line,),(loc.byte_at(a),loc.byte_at(b)),code,tuple(fields)))
            a = b+1
    except _Issue as exc:
        return failed(exc.args[0],loc.byte_at(exc.args[1]))
    cancel.check()
    return Hl7Message(ref,raw,codec,name,version,sep,message,tuple(segments),
                      _starts=tuple(s.span[0] for s in segments), _ordinals=tuple(ordinals))
