# -*- coding: utf-8 -*-
"""TID 1500 的二维线长测量组。只写有来源、有标定且可回读的未签署综合 SR。"""

from dataclasses import dataclass
from math import isclose
from struct import pack, unpack

from ..documents import Annotation
from ..measurement import measure_image, validate_image
from ..models import DocumentRef
from ..reports import MeasurementReport, ReportCode, ReportTarget
from ._output import (
    _Writer, _code, _decimal, _identifier, _image_group, _image_target, _require, _source, _string,
)
from .report import _SR, read_sr
from .seg import _SEG, SegDocument


@dataclass(frozen=True, slots=True, kw_only=True)
class LineMeasurement:
    """宿主确认的线长原文、编码、跟踪键和可选分割目标。不会从当前页面推断。"""

    line: Annotation
    concept: ReportCode
    value: str
    unit: ReportCode
    tracking_id: str
    tracking_uid: str
    segmentation: DocumentRef | None = None
    segment: int | None = None


def _dcm(value, name):
    return ReportCode(value,"DCM",name)


def _node(kind, name, rows, relation="CONTAINS", template=""):
    result = [(0x0040A040,"CS",kind), *rows]
    if name:
        result.append((0x0040A043,"SQ",[_code(name)]))
    if relation:
        result.append((0x0040A010,"CS",relation))
    if template:
        result.append((0x0040A504,"SQ",[[(0x00080105,"CS","DCMR"),(0x0040DB00,"CS",template)]]))
    return result


def _container(name, children, relation="CONTAINS", template=""):
    return _node("CONTAINER",name,[(0x0040A050,"CS","SEPARATE"),(0x0040A730,"SQ",children)],
                 relation,template)


def _image(target, name, relation="CONTAINS"):
    return _node("IMAGE",name,[(0x00081199,"SQ",[_source(target)])],relation)


def _coordinates(line):
    # UIKit 的首个像素中心为 (0,0)，SCOORD 的首个像素中心为 (0.5,0.5)。
    values = tuple(x+.5 for xy in line.anchors for x in xy)
    _require(len(values)==4 and unpack("<4f",pack("<4f",*values))==values, "precision")
    return values


def _measurement(m, frame, writer):
    _require(isinstance(m.line,Annotation) and m.line.kind=="line" and m.line.ref==frame.ref,"frame")
    validate_image(m.line)
    value = measure_image(frame,m.line,statistics=False,cancel=writer.cancel)
    _require(isinstance(m.concept,ReportCode) and (m.concept.scheme,m.concept.value)==("SCT","410668003"),
             "concept")
    _require(isinstance(m.unit,ReportCode) and m.unit.scheme=="UCUM" and value["unit"]==m.unit.value=="mm"
             and value["value"] is not None and frame.allows("geometry"),"unit")
    _require(isinstance(m.value,str) and
             isclose(float(_decimal(m.value)),value["value"],rel_tol=1.e-8,abs_tol=1.e-8), "measurement")
    if m.line.metadata.get("text"):
        writer.losses.append("omitted/annotation-text")
    if m.line.metadata.get("locked"):
        writer.losses.append("omitted/editor-lock")
    if m.line.metadata.get("migration"):
        writer.losses.append("omitted/migration-history")
    return _node("NUM",m.concept,[(0x0040A300,"SQ",[[(0x0040A30A,"DS",m.value),
                  (0x004008EA,"SQ",[_code(m.unit)])]])])


def _segment_source(m, doc, frame, writer):
    _require(isinstance(doc,SegDocument) and doc.ref==m.segmentation and doc.original is not None
             and type(m.segment) is int and 1 <= m.segment <= 65535, "missing")
    raw = doc.original
    _require(raw.value(0x00080018)==doc.ref.key and raw.value(0x0020000D)==writer.info.study and
             doc.reference==frame.dimensions.get("reference") and
             raw.value(0x00200052)==doc.reference, "reference")
    _require(m.segment in {p.number for mask in doc.masks for p in mask.segments}, "segment")
    mask = doc.for_segment(m.segment)
    storage = _SEG+("7" if mask.kind=="label" else "4")
    _require(mask.background!=m.segment and raw.value(0x00080016)==storage,"segment")
    # 只引用已写入对象的段。尚未保存的网格版本需先发布为新 SEG。
    _require(mask.grid.ref.revision==doc.ref.revision and mask.grid.ref.token==doc.ref.token
             and mask.grid.ref.key==doc.ref.key,"revision")
    series = _identifier(raw.value(0x0020000E))
    _require(series not in (writer.info.series,writer.info.study,writer.info.instance),"identity")
    writer.reference(doc.ref)
    return series,ReportTarget(doc.ref.key,storage,segments=(m.segment,))


def _evidence(grouped, series, target):
    obj = ReportTarget(target.key,target.storage)
    _require(not any(obj.key in items and (s!=series or items[obj.key]!=obj)
                     for s,items in grouped.items()),"identity")
    grouped.setdefault(series,{})[obj.key] = obj


def _group(m, frame, segments, evidence, writer):
    series, target = _image_target(writer,frame)
    _evidence(evidence,series,target)
    tracking = _string(m.tracking_id,"UT")
    uid = _identifier(m.tracking_uid)
    _require(uid not in (writer.info.instance,writer.info.series,writer.info.study,frame.ref.key),
             "identity")
    nodes = [
        _node("TEXT",_dcm("112039","Tracking Identifier"),[(0x0040A160,"UT",tracking)],"HAS OBS CONTEXT"),
        _node("UIDREF",_dcm("112040","Tracking Unique Identifier"),[(0x0040A124,"UI",uid)],"HAS OBS CONTEXT"),
        _measurement(m,frame,writer),
    ]
    if m.segmentation is not None or m.segment is not None:
        _require(isinstance(m.segmentation,DocumentRef),"missing")
        uid, src = _segment_source(m,segments.get(m.segmentation),frame,writer)
        _evidence(evidence,uid,src)
        nodes.append(_image(src,_dcm("121112","Source of Measurement")))
    image = _image(target,None,"SELECTED FROM")
    nodes.append(_node("SCOORD",_dcm("121112","Source of Measurement"),[
        (0x00700023,"CS","POLYLINE"),(0x00700022,"FL",_coordinates(m.line)),
        (0x0040A730,"SQ",[image])]))
    return _container(_dcm("125007","Measurement Group"),nodes,template="1501")


def _previous(report, writer, measurements):
    if report is None:
        return
    _require(isinstance(report,MeasurementReport) and not report.unmapped
             and report.items[(1,)].template=="1500" and not any(
                 v.link or v.kind not in ("TEXT","UIDREF","IMAGE","NUM","SCOORD","CONTAINER","PNAME")
                 for v in report.items.values()), "unmapped")
    writer.reference(report.ref)
    _require(len(report.groups)==len(measurements), "scope")
    root = report.items[(1,)].original
    if root is not None:
        _require(root.value(0x00080018)==report.ref.key and
                 root.value(0x0020000D,writer.info.study)==writer.info.study and
                 root.value(0x0020000E)!=writer.info.series,"identity")
    for path, m in zip(report.groups,measurements):
        _require(report.tracking(path)==(m.tracking_id,m.tracking_uid),"tracking")
        group = [v for p,v in report.items.items() if report.group_of(p)==path]
        for item in group:
            if item.kind in ("TEXT","UIDREF"):
                _require(item.name.scheme=="DCM" and item.name.value in ("112039","112040"),"unmapped")
        numeric = [v for v in group if v.kind=="NUM"]
        shapes = [v for v in group if v.kind=="SCOORD"]
        _require(len(numeric)==len(shapes)==1 and shapes[0].graphic=="POLYLINE"
                 and len(shapes[0].points)==2 and numeric[0].name==m.concept and numeric[0].unit==m.unit
                 and not numeric[0].code.value,"unmapped")
        _require(numeric[0].value==m.value and shapes[0].points==tuple(
            tuple(x+.5 for x in xy) for xy in m.line.anchors), "measurement")
    writer.losses.extend(("replaced/instance-metadata","omitted/other-attributes"))


def _verify(report, references, measurements, writer, previous):
    _require(not report.unmapped and len(report.groups)==len(measurements), "roundtrip")
    for path, m in zip(report.groups,measurements):
        writer.cancel.check()
        numbers = [report.items[p] for p in report.children(path) if report.items[p].kind=="NUM"]
        _require(len(numbers)==1 and (numbers[0].name,numbers[0].unit,numbers[0].value)==(
            m.concept,m.unit,m.value) and report.tracking(path)==(m.tracking_id,m.tracking_uid),"roundtrip")
        locations = references.locations(report,numbers[0].path)
        lines = [r for r in locations if r.graphic=="POLYLINE"]
        _require(len(lines)==1 and lines[0].frame.ref==m.line.ref and lines[0].points==m.line.anchors,
                 "roundtrip")
        if m.segmentation is not None:
            _require(any(loc.segmentation==m.segmentation and loc.segment==m.segment
                         and loc.frame.ref==m.line.ref for loc in locations),"reference")
    if previous is not None:
        _require(list(previous.items.values())==list(report.items.values()), "unmapped")


def encode_sr(measurements, frames, context, *, observer, segments=(), original=None,
              authorized=False, limits=None, cancel=None):
    """按每线一组写入 TID 1500 / 1501。只含未签署的部分内容，不创建诊断或批准状态。"""
    from ..references import ReportReferences

    writer = _Writer(context,authorized,limits,cancel)
    if isinstance(measurements,LineMeasurement):
        measurements = (measurements,)
    _require(isinstance(measurements,(tuple,list)) and 0<len(measurements)<=writer.limits.max_elements
             and all(isinstance(m,LineMeasurement) and isinstance(m.line,Annotation)
                     for m in measurements),"measurement")
    _require(isinstance(frames,(list,tuple)) and isinstance(segments,(list,tuple))
             and len(frames)+len(segments)<=writer.limits.max_frames,"limit")
    references = ReportReferences(frames,segments,capacity=min(100_000,writer.limits.max_frames))
    available = {f.ref:f for f in frames}
    masks = {doc.ref:doc for doc in segments}
    _previous(original,writer,measurements)
    groups, evidence, keys = [],{},set()
    for entry in measurements:
        writer.cancel.check()
        _require(entry.line.ref in available, "frame")
        _require(_identifier(entry.tracking_uid) not in keys,"tracking")
        keys.add(entry.tracking_uid)
        groups.append(_group(entry,available[entry.line.ref],masks,evidence,writer))
    person = _node("PNAME",_dcm("121008","Person Observer Name"),
                   [(0x0040A123,"PN",_string(observer,"PN"))],"HAS OBS CONTEXT")
    container = _container(_dcm("126010","Imaging Measurements"),groups)
    root = _container(_dcm("126000","Imaging Measurement Report"),[person,container],"","1500")
    series = [_image_group(s,targets.values(),0x00081199) for s,targets in evidence.items()]
    storage = _SR+"33"
    body = writer.common(storage,"SR")+root+[
        (0x00080023,"DA",context.date),(0x00080033,"TM",context.time),(0x00081111,"SQ",[]),
        (0x0040A491,"CS","PARTIAL"),(0x0040A493,"CS","UNVERIFIED"),(0x0040A372,"SQ",[]),
        (0x0040A375,"SQ",[[(0x0020000D,"UI",context.study),(0x00081115,"SQ",series)]])]
    result,doc = writer.finish("F21.03",storage,body)
    report = read_sr(doc,measurements[0].line.ref.token,cancel=writer.cancel)
    _verify(report,references,measurements,writer,original)
    return result
