# -*- coding: utf-8 -*-
"""标注交换。仅序列化已声明的版本与允许的源字段，未知语义拒绝静默改写。"""

from collections.abc import Mapping
from dataclasses import fields
import json

from ._source import SourceToken
from .documents import Annotation
from .models import DocumentRef
from .source import MedicalError


def _plain(value):
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, (SourceToken, DocumentRef, Annotation)):
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value)}
    return value


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise MedicalError("annotation.duplicate")
    return dict(pairs)


def _invalid(value):
    raise MedicalError("annotation.numeric")


def encode_annotations(items, *, version=1, max_bytes=8 << 20):
    """生成独立的 UTF-8 JSON。持久化和覆盖确认交给宿主。"""
    if version != 1:
        raise MedicalError("annotation.version")
    entries = tuple(items)
    if not all(isinstance(item, Annotation) for item in entries):
        raise MedicalError("annotation")
    if len({a.key for a in entries}) != len(entries):
        raise MedicalError("annotation.duplicate")
    try:
        data = json.dumps(dict(schema=version, items=_plain(entries)), allow_nan=False,
                          ensure_ascii=False, separators=(",", ":")).encode("utf8")
    except (ValueError, TypeError, RecursionError):
        raise MedicalError("annotation.invalid") from None
    if len(data) > max_bytes:
        raise MedicalError("limit")
    return data


def decode_annotations(data: bytes, *, reference=None, max_bytes=8 << 20):
    """解码时核对整个来源引用。仅在无 reference 时允许载入待核对清单。"""
    if len(data) > max_bytes:
        raise MedicalError("limit")
    try:
        doc = json.loads(data, object_pairs_hook=_unique, parse_constant=_invalid)
        if type(doc.get("schema")) is not int or doc["schema"] != 1:
            raise MedicalError("annotation.version")
        if set(doc) != {"schema", "items"} or not isinstance(doc["items"], list):
            raise MedicalError("annotation.fields")
        items = []
        for obj in doc["items"]:
            if type(obj.get("schema")) is not int or obj["schema"] != 1:
                raise MedicalError("annotation.version")
            if set(obj) != {f.name for f in fields(Annotation)} or not isinstance(obj["anchors"], list):
                raise MedicalError("annotation.fields")
            raw = obj.pop("ref")
            token = SourceToken(**raw.pop("token"))
            ref = DocumentRef(token, **raw)
            if reference is not None and ref != reference:
                raise MedicalError("annotation.source")
            items.append(Annotation(ref=ref, **obj))
        encode_annotations(items, max_bytes=max_bytes)
        return tuple(items)
    except MedicalError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise MedicalError("annotation.invalid") from None
