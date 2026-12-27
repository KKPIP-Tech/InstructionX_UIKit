# -*- coding: utf-8 -*-
"""DICOM SR 的显式内容树、部分 TID 1500 测量组、空间坐标和对象引用。"""

from math import isfinite

from ..models import DocumentRef
from ..reports import MeasurementReport, ReportCode, ReportItem, ReportTarget
from ..source import CancelToken, MedicalError
from .dataset import _NATIVE

_SR = "1.2.840.10008.5.1.4.1.1.88."
_TEXT = {"UIDREF": 0x0040A124, "TEXT": 0x0040A160, "DATETIME": 0x0040A120,
         "DATE": 0x0040A121, "TIME": 0x0040A122, "PNAME": 0x0040A123}


def _seq(doc, tag):
    items = doc.items(tag)
    if len(items) > 1:
        raise MedicalError("report.sequence")
    return items[0] if items else None


def _code(doc, tag):
    code = _seq(doc, tag)
    if not code:
        return ReportCode()
    values = [code.value(j) for j in (0x00080100, 0x00080119, 0x00080120)]
    values = [s for s in values if s]
    if len(values) != 1 or not isinstance(values[0], str):
        raise MedicalError("report.code")
    return ReportCode(values[0], code.value(0x00080102, ""), code.value(0x00080104, ""),
                      code.value(0x00080103, ""))


def _tuple(v):
    return v if isinstance(v, tuple) else () if v is None else (v,)


def _ids(value):
    try:
        values = _tuple(value)
        if any(type(v) not in (int, str) for v in values):
            raise ValueError
        return tuple(int(v) for v in values)
    except (ValueError, TypeError):
        raise MedicalError("report.range") from None


def _target(src):
    key, storage = src.value(0x00081155), src.value(0x00081150)
    if not key or not storage:
        raise MedicalError("report.target")
    return ReportTarget(key, storage, _ids(src.value(0x00081160)), _ids(src.value(0x0062000B)))


def _num(doc, fields):
    value = _seq(doc, 0x0040A300)
    qualifier = _code(doc, 0x0040A301)
    fields["code"] = qualifier
    if value is None:
        if not qualifier.value:
            fields["issue"] = "report.empty"
        return
    fields["unit"] = _code(value, 0x004008EA)
    original = value.value(0x0040A30A)
    fp = value.value(0x0040A161)
    a, b = value.value(0x0040A162), value.value(0x0040A163)
    if original is not None:
        fields["value"] = str(original)
    elif fp is not None:
        fields["value"] = str(fp)
    elif a is not None and b:
        fields["value"] = f"{a}/{b}"
    if original is not None:
        value.number(0x0040A30A)
    if fp is not None and (not isinstance(fp, float) or not isfinite(fp)):
        raise MedicalError("report.number")
    if (a is not None or b is not None) and (type(a) is not int or type(b) is not int or not b):
        raise MedicalError("report.number")
    if not fields.get("value") or not fields["unit"].value:
        fields["issue"] = "report.incomplete"


def _points(doc, dimensions):
    values = _tuple(doc.value(0x00700022))
    kind = doc.value(0x00700023)
    if not values or len(values) % dimensions or not all(isinstance(v, float) and isfinite(v) for v in values):
        raise MedicalError("report.graphic")
    pts = tuple(values[i:i+dimensions] for i in range(0, len(values), dimensions))
    if (not kind or kind in ("POINT", "CIRCLE", "ELLIPSE", "ELLIPSOID")
            and len(pts) != {"POINT": 1, "CIRCLE": 2, "ELLIPSE": 4, "ELLIPSOID": 6}[kind]):
        raise MedicalError("report.graphic")
    return kind, pts


def _read(doc, path):
    kind = doc.value(0x0040A040)
    fields = {"relation": doc.value(0x0040A010, "")}
    try:
        link = _ids(doc.value(0x0040DB73))
        if link:
            if kind or doc.items(0x0040A730):
                raise MedicalError("report.link")
            return ReportItem(path, "REF", original=doc, link=link, **fields)
        fields["name"] = _code(doc, 0x0040A043)
        template = _seq(doc, 0x0040A504)
        if template:
            if template.value(0x00080105) == "DCMR":
                fields["template"] = template.value(0x0040DB00, "")
            else:
                fields["issue"] = "report.template"
        if kind == "NUM":
            _num(doc, fields)
        elif kind == "CODE":
            fields["code"] = _code(doc, 0x0040A168)
        elif kind in _TEXT:
            fields["value"] = "\\".join(map(str, _tuple(doc.value(_TEXT[kind]))))
        elif kind in ("IMAGE", "COMPOSITE", "WAVEFORM"):
            targets = tuple(_target(src) for src in doc.items(0x00081199))
            if len(targets) != 1:
                raise MedicalError("report.target")
            fields["targets"] = targets
            if kind == "WAVEFORM":
                fields["issue"] = "report.channels"
        elif kind in ("SCOORD", "SCOORD3D"):
            dim = 2 if kind == "SCOORD" else 3
            fields["graphic"], fields["points"] = _points(doc, dim)
            fields["space"] = (doc.value(0x30060024, "") if dim == 3
                               else doc.value(0x00480301, "FRAME"))
            if (dim == 3 and not fields["space"]) or (dim == 2 and fields["space"] != "FRAME"):
                fields["issue"] = "report.space"
            if fields["graphic"] not in ("POINT", "MULTIPOINT", "POLYLINE", "CIRCLE", "ELLIPSE"):
                fields["issue"] = "report.graphic"
        elif kind != "CONTAINER":
            fields["issue"] = "report.unknown"
    except MedicalError as exc:
        if exc.code in ("cancelled", "limit", "timeout", "truncated", "changed"):
            raise
        fields["issue"] = exc.code
    return ReportItem(path, kind or "UNKNOWN", original=doc, **fields)


def read_sr(document, token, *, revision=0, cancel=None, capacity=100_000):
    """解析基础文本、增强、综合和三维综合 SR。原对象保留在各内容项上，错误引用不作推断。"""
    doc = document
    storage, uid = doc.value(0x00080016), doc.value(0x00080018)
    if doc.syntax not in _NATIVE or storage not in {_SR+n for n in ("11", "22", "33", "34")} or not uid:
        raise MedicalError("report.type")
    if doc.value(0x0040A040) != "CONTAINER":
        raise MedicalError("report.root")
    cancel = cancel or CancelToken(doc.source.limits.timeout_ms)

    def items(node, path):
        cancel.check()
        yield _read(node, path)
        for n, child in enumerate(node.items(0x0040A730), 1):
            yield from items(child, path+(n,))

    ref = DocumentRef(token, uid, revision, "DICOM SR")
    return MeasurementReport(ref, items(doc, (1,)), capacity=min(capacity, doc.source.limits.max_elements))
