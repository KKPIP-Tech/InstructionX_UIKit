# -*- coding: utf-8 -*-
"""将获准的仪器消息投影为字段对照和只读结果，不判断医学意义。"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal
import re

from ._device_read import check, request
from .documents import DisplayEvent
from .models import DocumentRef
from .source import MedicalError
from .vendor import VendorDictionary, VendorDocument, _row


@dataclass(frozen=True, slots=True)
class InstrumentValue:
    """适配器返回单条记录的原始读数与字节范围。标记、状态和时间由宿主提供。"""

    key: str
    code: str
    span: tuple
    raw: str = field(repr=False)
    unit: str = ""
    flag: str = ""
    status: str = ""
    quality: str = "valid"
    timestamp_ns: int | None = None
    expires_ns: int | None = None

    def __post_init__(self):
        if (not all(isinstance(x,str) and len(x)<=4096 for x in (
                self.key,self.code,self.raw,self.unit,self.flag,self.status))
                or not self.key or not self.code or self.quality not in ("valid","invalid","missing","unknown","offline")
                or not isinstance(self.span,(tuple,list)) or len(self.span)!=2
                or not all(type(x) is int for x in self.span) or not 0<=self.span[0]<=self.span[1]
                or any(x is not None and (type(x) is not int or x<0)
                       for x in (self.timestamp_ns,self.expires_ns))):
            raise MedicalError("vendor.value")
        object.__setattr__(self,"span",tuple(self.span))


@dataclass(frozen=True, slots=True)
class InstrumentResults:
    """同一份消息的厂商原文对照与结果表快照。"""

    fields: VendorDocument
    events: tuple


_REVERSE = {"<":">",">":"<","<=":">=",">=":"<=","≤":"≥","≥":"≤"}


def _convert(item, rule, decimal):
    raw = item.raw
    op = ""
    if rule and rule.scale:
        marker = re.match(r"\s*(<=|>=|[=<>≤≥])",raw)
        if marker:
            op = marker[1]
            raw = raw[marker.end():]
        raw = raw.strip()
        if decimal=="," and "." in raw:
            raw = ""
    row = _row(item.key,item.code,item.span,raw,item.unit,rule,True,
               valid=item.quality=="valid",decimal=decimal)
    if op and row.kind=="scaled":
        if Decimal(rule.scale)<0:
            op = _REVERSE.get(op,op)
        row = replace(row,value=op+row.value)
    return replace(row,raw=item.raw)


def read_instrument_results(access, ref, dictionary, *, keys, decimal=".", encoding="utf-8", cancel=None):
    """按行键和字典修订读取获准字段，原值与源字节不符时整批拒收。"""
    cancel = check(access,ref,"instrument.results",cancel,"fields")
    if (not isinstance(dictionary,VendorDictionary) or access.identity!=dictionary.identity
            or access.expected.dictionary!=dictionary.revision):
        raise MedicalError("vendor.dictionary")
    if (decimal not in (".",",") or encoding not in ("utf-8","ascii","gb18030","latin1","utf-16-le","utf-16-be")
            or not isinstance(keys,(list,tuple)) or not keys
            or len(keys)>min(access.session.source.limits.max_elements,1_000_000)
            or not all(isinstance(key,str) and 0<len(key)<=4096 for key in keys)
            or len(set(keys))!=len(keys)):
        raise MedicalError("vendor.value")
    keys = tuple(keys)
    result = request(access,ref,cancel,"fields",keys=keys,dictionary=dictionary.revision)
    if (not isinstance(result,tuple) or len(result)!=2 or result[0]!=ref
            or not isinstance(result[1],tuple) or len(result[1])!=len(keys)):
        raise MedicalError("vendor.reference")
    rows, events = [], []
    source = access.session.source
    remaining = access.session.decoded_limit
    for key,item in zip(keys,result[1]):
        cancel.check()
        if not isinstance(item,InstrumentValue) or item.key!=key:
            raise MedicalError("vendor.reference")
        a,b = item.span
        if b-a>16384 or b>source.size():
            raise MedicalError("vendor.reference")
        try:
            text = source.read(offset=a,length=b-a,cancel=cancel).decode(encoding)
        except UnicodeError:
            raise MedicalError("vendor.encoding") from None
        if text!=item.raw:
            raise MedicalError("vendor.reference")
        rule = dictionary._by_key.get(item.code)
        if rule and rule.private:
            raise MedicalError("vendor.private")
        row = _convert(item,rule,decimal)
        remaining -= sum(len(s.encode("utf8")) for s in (key,row.name,row.target,row.raw,row.unit,
                         row.value,row.output_unit,row.formula,item.flag,item.status))
        if remaining<0:
            raise MedicalError("limit")
        rows.append(row)
        quality = item.quality
        if quality=="valid":
            if row.kind in ("conflict","invalid"):
                quality = "invalid"
            elif row.kind=="unknown":
                quality = "unknown"
            elif not row.value:
                quality = "missing"
        valid = quality=="valid"
        values = dict(code=item.code,name=row.target,value=row.value if valid else "",
                      unit=row.output_unit if valid else "",flag=item.flag if valid else "",
                      status=item.status if valid else "")
        link = DocumentRef(ref.token,key,ref.revision,ref.parser,ref.mapping,
                           (ref.key,dictionary.revision,item.span))
        events.append(DisplayEvent(link,values,item.timestamp_ns,item.expires_ns,quality))
    access.session.check()
    cancel.check()
    return InstrumentResults(VendorDocument(ref,access.identity,dictionary.revision,rows),tuple(events))
