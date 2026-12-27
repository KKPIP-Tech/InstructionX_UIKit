# -*- coding: utf-8 -*-
"""精确版本的本地字段对照。授权、字典、单位与参数全部由宿主提供。"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, localcontext
from types import MappingProxyType
import re

from .documents import FieldTree
from .models import DocumentRef
from .source import MedicalError


@dataclass(frozen=True, slots=True)
class VendorIdentity:
    """四项必须完全相同。不以文件名、品牌前缀或最近版本猜测。"""

    namespace: str
    model: str
    firmware: str
    edition: str

    def __post_init__(self):
        if not all(isinstance(v,str) and v.strip() and len(v)<=256
                   for v in (self.namespace,self.model,self.firmware,self.edition)):
            raise MedicalError("vendor.identity")


@dataclass(frozen=True, slots=True)
class VendorRule:
    """宿主声明的名称、单位与可选数值映射。私有标签以组、创建者、块内偏移和 VR 定位。"""

    source: str
    target: str
    unit: str = ""
    output_unit: str = ""
    zero: str = ""
    scale: str = ""
    codes: object = field(default_factory=dict,repr=False)
    private: tuple = ()

    def __post_init__(self):
        if (not self.source or not self.target or not all(isinstance(s,str) and len(s)<=1024
                for s in (self.source,self.target,self.unit,self.output_unit,self.zero,self.scale))
                or self.codes and self.scale or self.zero and not self.scale
                or self.output_unit and self.output_unit!=self.unit and not self.scale):
            raise MedicalError("vendor.rule")
        if self.scale and (not _number(self.scale) or self.zero and _number(self.zero) is None):
            raise MedicalError("vendor.scale")
        if self.private:
            if len(self.private)!=4:
                raise MedicalError("vendor.tag")
            group,creator,offset,vr = self.private
            if (type(group) is not int or not 0<=group<=65535 or not group%2
                    or type(offset) is not int or not 0<=offset<=255 or not isinstance(creator,str)
                    or not creator or not isinstance(vr,str) or not re.fullmatch("[A-Z]{2}",vr)):
                raise MedicalError("vendor.tag")
        codes = dict(self.codes)
        if any(not isinstance(v,str) or len(v)>4096 for pair in codes.items() for v in pair):
            raise MedicalError("vendor.codes")
        object.__setattr__(self,"private",tuple(self.private))
        object.__setattr__(self,"codes",MappingProxyType(codes))


def _number(s):
    if len(s)>128 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,3})?",s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


@dataclass(frozen=True, slots=True)
class VendorDictionary:
    """不可变的单版本字段表。重复键与重复私有地址均拒绝注册。"""

    identity: VendorIdentity
    revision: str
    rules: tuple
    _by_key: object = field(init=False,repr=False,compare=False)

    def __post_init__(self):
        rules = tuple(self.rules)
        if (not isinstance(self.identity,VendorIdentity) or not isinstance(self.revision,str)
                or not self.revision or not all(isinstance(r,VendorRule) for r in rules)):
            raise MedicalError("vendor.dictionary")
        by_key = {r.source:r for r in rules}
        addresses = [r.private[:3] for r in rules if r.private]
        if len(by_key)!=len(rules) or len(set(addresses))!=len(addresses):
            raise MedicalError("vendor.duplicate")
        object.__setattr__(self,"rules",rules)
        object.__setattr__(self,"_by_key",MappingProxyType(by_key))


@dataclass(frozen=True, slots=True)
class VendorField:
    """已授权的单条对照。无披露权限时不保存原值和映射值。"""

    key: str
    name: str
    span: tuple
    raw: str = field(default="",repr=False)
    unit: str = ""
    target: str = ""
    value: str = field(default="",repr=False)
    output_unit: str = ""
    kind: str = "unknown"
    formula: str = field(default="",repr=False)
    revealed: bool = False

    def __post_init__(self):
        if (not self.key or not self.name or not all(isinstance(v,str) and len(v)<=8192
                for v in (self.key,self.name,self.raw,self.target,self.unit,self.output_unit,self.value,self.formula))
                or self.span and (len(self.span)!=2 or not all(type(v) is int for v in self.span)
                                  or not 0<=self.span[0]<=self.span[1])
                or not self.revealed and (self.raw or self.value or self.formula)
                or self.kind not in ("unknown","blocked","identity","codes","scaled","conflict","invalid")):
            raise MedicalError("vendor.field")
        object.__setattr__(self,"span",tuple(self.span))


@dataclass(frozen=True, slots=True)
class VendorDocument:
    """对照列表不保留文件、映射函数或未授权原文。"""

    ref: DocumentRef
    identity: VendorIdentity
    revision: str
    rows: tuple

    def __post_init__(self):
        rows = tuple(self.rows)
        if (not isinstance(self.ref,DocumentRef) or not isinstance(self.identity,VendorIdentity)
                or not isinstance(self.revision,str) or len(rows)>1_000_000
                or not all(isinstance(r,VendorField) for r in rows)
                or len({r.key for r in rows})!=len(rows)):
            raise MedicalError("vendor.document")
        object.__setattr__(self,"rows",rows)


def _row(key,name,span,raw,unit,rule,revealed,*,valid=True,decimal="."):
    if not revealed:
        return VendorField(key,name,span,kind="blocked" if rule else "unknown")
    if not rule:
        return VendorField(key,name,span,raw,unit,revealed=True)
    output = rule.output_unit or rule.unit or unit
    formula = ""
    if not valid:
        kind,value = "invalid",""
    elif rule.unit and unit!=rule.unit:
        kind,value,output = "conflict","",""
    elif rule.codes:
        value = rule.codes.get(raw,"")
        kind = "codes" if raw in rule.codes else "unknown"
    elif rule.scale:
        num = _number(raw.replace(",",".") if decimal=="," else raw)
        if num is None:
            kind,value = "invalid",""
        else:
            kind = "scaled"
            with localcontext() as context:
                context.prec = 2500
                value = format((num-Decimal(rule.zero or "0"))*Decimal(rule.scale),"f")
            formula = f"({raw} − {rule.zero or '0'}) × {rule.scale}"
    else:
        kind,value = "identity",raw
    return VendorField(key,name,span,raw,unit,rule.target,value,output,kind,formula,True)


def vendor_fields(tree,ref,identity,*,dictionary=None,reveal=(),include=None,trust_mapping=False,
                  capacity=100000,cancel=None):
    """只抽取宿主允许的叶字段。未知版次仅保留允许检查的结构，不使用旧字典。"""
    if not isinstance(tree,FieldTree) or not isinstance(ref,DocumentRef) or not isinstance(identity,VendorIdentity):
        raise MedicalError("vendor.source")
    if dictionary is not None and not isinstance(dictionary,VendorDictionary):
        raise MedicalError("vendor.dictionary")
    if type(capacity) is not int or not 0<capacity<=1_000_000:
        raise MedicalError("vendor.limit")
    known = dictionary is not None and identity==dictionary.identity
    revision = dictionary.revision if known else ref.mapping if trust_mapping and dictionary is None else ""
    allow = frozenset(reveal)
    keep = None if include is None else frozenset(include)
    rows = []
    pending = [(tree,())]
    count = 0
    while pending:
        node,path = pending.pop()
        if cancel and not count%256:
            cancel.check()
        count += 1
        if count>1_000_000 or len(path)>128:
            raise MedicalError("vendor.limit")
        meta = node.metadata
        if node.children:
            if len(pending)+len(node.children)+count>1_000_000:
                raise MedicalError("vendor.limit")
            pending.extend((node.children[i],path+(i,)) for i in range(len(node.children)-1,-1,-1))
            if not (meta.get("path_key") or node.value or node.mapped):
                continue
        name = meta.get("path_key") or meta.get("path") or node.key
        if keep is not None and name not in keep:
            continue
        if len(rows)>=capacity:
            raise MedicalError("vendor.limit")
        span = meta.get("content",meta.get("value_span",node.span)) or ()
        disclosed = bool(revision and name in allow and meta.get("allowed",True) and not meta.get("private"))
        rule = dictionary._by_key.get(name) if known else None
        if rule and rule.private:
            raise MedicalError("vendor.private")
        unit = str(meta.get("unit",""))
        if dictionary is None and trust_mapping and node.mapped and revision:
            if meta.get("version") and str(meta["version"])!=revision:
                disclosed = False
            scale = meta.get("scale")
            rule = VendorRule(name,node.mapped,"" if scale is not None else unit,unit,
                              str(meta.get("zero",0)) if scale is not None else "",
                              str(scale) if scale is not None else "")
            if scale is not None:
                unit = str(meta.get("raw_unit",""))
        key = ".".join(map(str,path)) or "0"
        rows.append(_row(key,name,span,node.value if disclosed else "",unit,rule,disclosed,
                         valid=bool(meta.get("valid",True)),decimal=meta.get("decimal",".")))
    return VendorDocument(ref,identity,revision,tuple(rows))


def private_fields(dataset,ref,identity,*,dictionary,reveal=(),cancel=None):
    """只在当前数据项解析私有保留块。未知固件或未授权时只返回允许的字段结构。"""
    if not isinstance(dictionary,VendorDictionary):
        raise MedicalError("vendor.dictionary")
    if dictionary.identity!=identity:
        return VendorDocument(ref,identity,"",())
    allow = frozenset(reveal)
    rows = []
    for rule in dictionary.rules:
        if cancel:
            cancel.check()
        if not rule.private:
            continue
        group,creator,offset,vr = rule.private
        element = dataset.private(group,creator,offset)
        if element is None:
            continue
        span = element.offset,element.offset+element.length
        permitted = rule.source in allow and element.length<=4096 and element.vr in (vr,"UN")
        raw = dataset.value(element.tag,vr=vr) if permitted else None
        if isinstance(raw,tuple):
            raw = "\\".join(map(str,raw))
        rows.append(_row(rule.source,rule.source,span,str(raw) if raw is not None else "",
                         rule.unit,rule,permitted))
    return VendorDocument(ref,identity,dictionary.revision,tuple(rows))
