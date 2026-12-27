# -*- coding: utf-8 -*-
"""有界 UTF-8 JSON 树，原样保留数字词法和每个节点的字节区间。"""

from __future__ import annotations

from dataclasses import dataclass
from json import loads
import re

from .source import MedicalError, CancelToken


@dataclass(frozen=True, slots=True)
class Json:
    key: str
    kind: str
    value: str
    span: tuple
    children: tuple = ()
    key_start: int = 0

    def child(self, key):
        return next((x for x in self.children if x.key == key), None)


_SPACE = re.compile(rb"[ \n\r\t]*")
_NUMBER = re.compile(rb"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?")
_QUOTE = re.compile(rb'["\\]')


def parse_json(source, cancel=None):
    """返回值树和同一次读取的原文，拒绝重复键、孤立代理码和非有限字面量。"""
    limits = source.limits
    cancel = cancel or CancelToken(limits.timeout_ms)
    if source.size() > min(limits.decoded_bytes, 128 << 20):
        raise MedicalError("json.limit")
    raw = source.read(cancel=cancel)
    nodes = used = 0

    def space(pos):
        return _SPACE.match(raw, pos).end()

    def string(pos):
        if raw[pos:pos+1] != b'"':
            raise MedicalError("json.string")
        tail = pos+1
        while hit := _QUOTE.search(raw, tail):
            if hit[0] == b'"':
                try:
                    val = loads(raw[pos:hit.end()].decode("utf8"))
                    val.encode("utf8")
                except ValueError:
                    raise MedicalError("json.string") from None
                return val, hit.end()
            tail = hit.end()+1
            if not tail % 4096:
                cancel.check()
        raise MedicalError("json.string")

    def item(key, pos, start, depth):
        nonlocal nodes, used
        nodes += 1
        if nodes % 256 == 1:
            cancel.check()
        if nodes > limits.max_elements or depth > min(256, limits.max_depth):
            raise MedicalError("json.limit")
        first = raw[pos:pos+1]
        children, value = (), ""
        if first in (b"{", b"["):
            obj = first == b"{"
            kind, end = ("object", b"}") if obj else ("array", b"]")
            tail = space(pos+1)
            keys, entries = set(), []
            if raw[tail:tail+1] != end:
                while True:
                    offset = tail
                    if obj:
                        label, tail = string(tail)
                        if label in keys:
                            raise MedicalError("json.duplicate")
                        keys.add(label)
                        tail = space(tail)
                        if raw[tail:tail+1] != b":":
                            raise MedicalError("json.syntax")
                        tail = space(tail+1)
                    else:
                        label = str(len(entries))
                    child = item(label, tail, offset, depth+1)
                    entries.append(child)
                    tail = space(child.span[1])
                    if raw[tail:tail+1] == end:
                        break
                    if raw[tail:tail+1] != b",":
                        raise MedicalError("json.syntax")
                    tail = space(tail+1)
            tail += 1
            children = tuple(entries)
        elif first == b'"':
            kind = "string"
            value, tail = string(pos)
        elif match := _NUMBER.match(raw, pos):
            kind, value, tail = "number", match[0].decode("ascii"), match.end()
        else:
            for literal in (b"true", b"false", b"null"):
                if raw.startswith(literal, pos):
                    value = literal.decode("ascii")
                    kind, tail = ("null" if literal == b"null" else "boolean"), pos+len(literal)
                    break
            else:
                raise MedicalError("json.syntax")
        used += len(key.encode("utf8")) + len(value.encode("utf8"))
        if used > limits.decoded_bytes:
            raise MedicalError("json.limit")
        return Json(key, kind, value, (pos, tail), children, start)

    begin = space(3 if raw.startswith(b"\xef\xbb\xbf") else 0)
    root = item("$", begin, begin, 1)
    if space(root.span[1]) != len(raw):
        raise MedicalError("json.trailing")
    cancel.check()
    return root, raw
