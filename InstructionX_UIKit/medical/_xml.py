# -*- coding: utf-8 -*-
"""有界的本地 XML 结构和半开字节范围。拒绝文档类型、声明实体和处理指令。"""

from dataclasses import dataclass
from re import compile as pattern
from xml.parsers import expat

from .source import CancelToken, MedicalError

_ATTR = pattern(rb"""(?<=\s)([^\s=<>/]+)\s*=\s*("[^"]*"|'[^']*')""")
_SEP = "\x1f"


@dataclass(frozen=True, slots=True)
class Node:
    space: str
    name: str
    text: str
    span: tuple[int, int]
    content: tuple[int, int]
    children: tuple
    attribute: bool = False

    def attr(self, name, fallback=None):
        return next((n.text for n in self.children if n.attribute and not n.space
                     and n.name == name), fallback)

    def elements(self, name=None):
        return (n for n in self.children if not n.attribute and (name is None or n.name == name))


def _tag(name):
    space, _, key = name.rpartition(_SEP)
    return space, key


def _reject(*_):
    raise MedicalError("xml.restricted")


def parse_xml(source, cancel=None):
    """支持 UTF-8，字节坐标始终对应原件，包括 BOM 和实体引用的长度。"""
    limits = source.limits
    cancel = cancel or CancelToken(limits.timeout_ms)
    if source.size() > min(limits.decoded_bytes, 128 << 20):
        raise MedicalError("limit")
    data = source.read(cancel=cancel)
    if b"\0" in data:
        raise MedicalError("xml.encoding")
    parser = expat.ParserCreate("utf-8", namespace_separator=_SEP)
    parser.ordered_attributes = True
    stack = []
    nodes = 0
    used = 0
    root = None

    def reserve(n):
        nonlocal nodes, used
        nodes += n
        used += n*128
        if nodes > limits.max_elements or used > limits.decoded_bytes:
            raise MedicalError("limit")
        if not nodes % 128:
            cancel.check()

    def begin(name, props):
        if len(stack) >= min(limits.max_depth, 256):
            raise MedicalError("xml.depth")
        reserve(1 + len(props)//2)
        start = parser.CurrentByteIndex
        end = start+1
        quote = 0
        while end < len(data):
            b = data[end]
            if not quote:
                if b == 62:
                    break
                if b in (34, 39):
                    quote = b
            elif b == quote:
                quote = 0
            end += 1
            if end-start > 1 << 20:
                raise MedicalError("limit")
        if end >= len(data):
            raise MedicalError("xml.syntax")
        attrs = []
        for match in _ATTR.finditer(data, start, end):
            alias = match[1]
            if alias == b"xmlns" or alias.startswith(b"xmlns:"):
                continue
            i = len(attrs)*2
            if i >= len(props):
                raise MedicalError("xml.fields")
            space, key = _tag(props[i])
            value_span = (match.start(2)+1, match.end(2)-1)
            attrs.append(Node(space, key, props[i+1], match.span(), value_span, (), True))
        if len(attrs)*2 != len(props):
            raise MedicalError("xml.fields")
        stack.append((start, end+1, data[end-1] == 47, attrs, []))

    def text(value):
        nonlocal used
        used += len(value)*4+32
        if used > limits.decoded_bytes:
            raise MedicalError("limit")
        if stack:
            stack[-1][4].append(value)

    def finish(name):
        nonlocal root
        start, left, empty, children, parts = stack.pop()
        right = left if empty else parser.CurrentByteIndex
        stop = left if empty else data.index(b">", right)+1
        node = Node(*_tag(name), "".join(parts), (start, stop), (left, right), tuple(children))
        if stack:
            stack[-1][3].append(node)
        else:
            root = node

    def declaration(_, encoding, standalone):
        if encoding and encoding.lower() not in ("utf-8", "utf8"):
            raise MedicalError("xml.encoding")

    parser.XmlDeclHandler = declaration
    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = _reject
    parser.ExternalEntityRefHandler = parser.ProcessingInstructionHandler = _reject
    parser.StartElementHandler, parser.EndElementHandler = begin, finish
    parser.CharacterDataHandler = text
    try:
        for offset in range(0, len(data), 65536):
            cancel.check()
            parser.Parse(data[offset:offset+65536], False)
        parser.Parse(b"", True)
    except MedicalError:
        raise
    except (expat.ExpatError, LookupError, ValueError, OverflowError):
        raise MedicalError("xml.syntax") from None
    cancel.check()
    return root
