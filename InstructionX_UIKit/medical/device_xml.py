# -*- coding: utf-8 -*-
"""版本绑定的本地设备 XML 映射、原始字段对照和设备读数适配。"""

from dataclasses import dataclass
from math import isfinite

from ._xml import parse_xml
from .documents import DisplayEvent, FieldTree
from .models import DocumentRef, SignalBlock
from .source import CancelToken, MedicalError
from .tables import SignalMapping, _rows, _sample


def _path(value):
    if (not isinstance(value, (tuple, list)) or not value or not all(
            isinstance(n, str) and n and n != "@" for n in value)
            or any(n.startswith("@") for n in value[:-1])):
        raise MedicalError("xml.path")
    return tuple(value)


@dataclass(frozen=True, slots=True)
class SignalXmlMapping:
    """宿主明确授权的布局。路径相对于根或记录行；末段的 @ 表示无命名空间属性。"""

    namespace: str
    root: str
    identity: tuple
    records: tuple
    columns: SignalMapping
    fields: tuple = ()

    def __post_init__(self):
        if (not isinstance(self.namespace, str) or not isinstance(self.root, str) or not self.root
                or not isinstance(self.columns, SignalMapping) or not self.identity):
            raise MedicalError("xml.mapping")
        try:
            identity = tuple((_path(path), val) for path, val in self.identity)
            aliases = tuple((key, _path(path)) for key, path in self.fields)
        except (TypeError, ValueError):
            raise MedicalError("xml.mapping") from None
        if (not identity or any(not isinstance(v,str) or not v for _, v in identity)
                or len(dict(identity)) != len(identity) or any(not isinstance(k, str) for k, _ in aliases)
                or len(dict(aliases)) != len(aliases) or not set(dict(aliases)) <= set(self.keys())):
            raise MedicalError("xml.mapping")
        object.__setattr__(self, "identity", identity)
        object.__setattr__(self, "records", _path(self.records))
        object.__setattr__(self, "fields", aliases)

    def keys(self):
        m = self.columns
        keys = [m.time, m.seq, m.segment]
        for c in m.columns:
            keys.extend((c.field, c.valid, c.quality))
        return tuple(dict.fromkeys(k for k in keys if k))


def _resolve(node, path, namespace, *, many=False):
    for i, part in enumerate(path):
        attr = part.startswith("@")
        key = part[1:] if attr else part
        matches = tuple(n for n in node.children if n.name == key and n.attribute == attr)
        if any(n.space != ("" if attr else namespace) for n in matches):
            raise MedicalError("xml.namespace")
        if many and i == len(path)-1:
            if not matches or attr:
                raise MedicalError("xml.records")
            return matches
        if len(matches) != 1:
            raise MedicalError("xml.field")
        node = matches[0]
    if any(node.elements()):
        raise MedicalError("xml.field")
    return node


def _extract(root, mapping):
    if not isinstance(mapping, SignalXmlMapping):
        raise MedicalError("mapping")
    if root.space != mapping.namespace or root.name != mapping.root:
        raise MedicalError("xml.namespace")
    for path, expected in mapping.identity:
        if _resolve(root, path, root.space).text != expected:
            raise MedicalError("xml.identity")
    aliases = dict(mapping.fields)
    layout = [(k, aliases.get(k, (k,))) for k in mapping.keys()]
    for row in _resolve(root, mapping.records, root.space, many=True):
        yield row, {k:_resolve(row, path, root.space) for k,path in layout}


def read_signal_xml(source, token, mapping, *, cancel=None):
    """委托 CSV/JSON 共用的数值与时间映射，拒绝缺少版次或含糊的字段。"""
    if not isinstance(mapping, SignalXmlMapping):
        raise MedicalError("mapping")
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    root = parse_xml(source, cancel)
    rows = ({k:n.text for k,n in fields.items()} for _,fields in _extract(root, mapping))
    return _rows(rows, token, mapping.columns, source.limits, cancel)


def signal_xml_fields(source, mapping=None, *, reveal=(), cancel=None):
    """返回授权对照树。无适用映射时只给出结构和范围，不呈现原值。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    root = parse_xml(source, cancel)
    allow = frozenset(reveal)
    mapped = {}
    version = ""
    if mapping is not None:
        if not isinstance(mapping, SignalXmlMapping):
            raise MedicalError("mapping")
        columns = {c.field:c for c in mapping.columns.columns}
        try:
            for i, (_, fields) in enumerate(_extract(root, mapping)):
                if not i % 256:
                    cancel.check()
                cells = {key:field.text for key,field in fields.items()}
                for key, field in fields.items():
                    column = columns.get(key)
                    valid = True
                    if column and key in allow:
                        try:
                            _, reason = _sample(cells,column,mapping.columns.decimal)
                            valid = reason==0
                        except MedicalError:
                            valid = False
                    mapped[field.span] = (key, i, column.channel if column else None, valid)
            version = mapping.columns.version
        except MedicalError as error:
            if error.code not in ("xml.namespace", "xml.identity", "xml.records", "xml.field"):
                raise
            mapped.clear()

    def build(n):
        cancel.check()
        key, row, channel, valid = mapped.get(n.span, ("", None, None, False))
        allowed = bool(key and key in allow)
        data = {"path_key":key, "row":row, "version":version, "attribute":n.attribute,
                "allowed":allowed, "content":n.content}
        if channel:
            data.update(unit=channel.unit, scale=channel.scale, zero=channel.zero,
                        valid=valid, decimal=mapping.columns.decimal)
        children = tuple(build(child) for child in n.children)
        return FieldTree(("@" if n.attribute else "") + n.name, n.text if allowed else "",
                         children, n.span, "utf-8", channel.key if channel else key, data)
    result = build(root)
    cancel.check()
    return result


def signal_reading(block, index, channel, *, revision, timestamp_ns=None, expires_ns=None,
                   source="", stamp="", mapping=""):
    """用已标定的信号样本建立设备显示快照，源时刻与宿主单调时钟分开传递。"""
    if not isinstance(block, SignalBlock) or type(index) is not int or not 0 <= index < len(block.raw):
        raise MedicalError("sample.index")
    c = next((i for i, ch in enumerate(block.channels) if ch.key == channel), None)
    if c is None:
        raise MedicalError("sample.channel")
    ch = block.channels[c]
    bits = int(block.quality[index, c])
    raw = block.raw[index, c].item()
    value = ch.physical(raw) if not bits and isfinite(raw) else None
    if value is not None and not isfinite(value):
        value = None
    state = "valid" if value is not None else "missing" if bits or not isfinite(raw) else "unknown"
    seq = index + block.first_seq
    ref = DocumentRef(block.token, ch.key, revision, mapping=mapping, fields=(block.segment, seq))
    data = dict(value=value, unit=ch.unit if value is not None else "", label=ch.label or ch.key,
                stamp=stamp, quality_bits=bits, source=source, sample_ns=block.time_ns(seq))
    return DisplayEvent(ref, data, timestamp_ns=timestamp_ns, expires_ns=expires_ns, quality=state)
