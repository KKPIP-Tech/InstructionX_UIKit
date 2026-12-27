# -*- coding: utf-8 -*-
"""写出共用患者参考系及同一网格的二值、分数和标签分割。"""

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from ..documents import FrameRef, Volume
from ..masks import Segmentation
from ..reports import ReportCode, ReportTarget
from ._output import (
    _Writer, _code, _content, _identifier, _image_group, _image_target, _require, _source, _string,
)
from .seg import _SEG, SegDocument, read_seg
from .report import _code as _read_code


@dataclass(frozen=True, slots=True)
class SegmentProperty:
    """分类、属性代码、算法名和可选跟踪名必须由宿主提供。"""

    category: ReportCode
    property_type: ReportCode
    algorithm_name: str = ""
    tracking_id: str = ""


def _segment(segment, prop):
    _require(isinstance(prop,SegmentProperty), "property")
    _require(segment.algorithm in ("MANUAL","SEMIAUTOMATIC","AUTOMATIC"),"algorithm")
    rows = [(0x00620004,"US",segment.number),(0x00620005,"LO",segment.label),
            (0x00620008,"CS",segment.algorithm),(0x00620003,"SQ",[_code(prop.category)]),
            (0x0062000F,"SQ",[_code(prop.property_type)])]
    if segment.algorithm != "MANUAL" or prop.algorithm_name:
        rows.append((0x00620009,"LO",_string(prop.algorithm_name,"LO")))
    if segment.cielab:
        rows.append((0x0062000D,"US",segment.cielab))
    if segment.tracking_uid or prop.tracking_id:
        rows.extend([(0x00620020,"UT",_string(prop.tracking_id,"UT")),
                     (0x00620021,"UI",_identifier(segment.tracking_uid))])
    return rows


def _orientation(first):
    geo = first.grid.geometry
    _require(isinstance(first.grid,Volume) and geo.calibrated and geo.space=="LPS" and geo.unit=="mm"
             and not first.grid.dimensions.get("unknown_depth"),"geometry")
    a = geo.affine
    dx,dy = np.linalg.norm(a[:3,:2],axis=0)
    x,y = a[:3,0]/dx, a[:3,1]/dy
    normal = np.cross(x,y)
    dz = float(a[:3,2]@normal)
    _require(abs(x@y) <= 1.e-6 and dz > 1.e-6,"geometry")
    return normal, (dy,dx), tuple(x)+tuple(y), dz


def _sources(writer, references, shape, first, normal, coordinate):
    _require(len(references) == shape[0], "scope")
    groups, planes, seen = {},[],set()
    for i,frame in enumerate(references):
        writer.cancel.check()
        _require(isinstance(frame,FrameRef) and frame.geometry.calibrated
                 and frame.geometry.space=="LPS" and frame.geometry.unit=="mm"
                 and frame.dimensions.get("reference")==coordinate,"reference")
        _require(frame.dimensions.get("lossy") is False and frame.allows("geometry"),"lossy")
        _require(frame.ref.token==references[0].ref.token and frame.ref.revision==references[0].ref.revision,
                 "revision")
        point = first.grid.geometry.to_world((0,0,i))
        m = frame.geometry.affine
        _require(abs((point-m[:3,3])@normal) <= .001 and
                 max(abs(normal@m[:3,0]),abs(normal@m[:3,1])) < 1.e-5,"plane")
        series, target = _image_target(writer,frame)
        _require((target.key,target.frames) not in seen, "duplicate")
        seen.add((target.key,target.frames))
        record = ReportTarget(target.key,target.storage)
        _require(not any(target.key in g and (s!=series or g[target.key]!=record)
                         for s,g in groups.items()),"identity")
        groups.setdefault(series,{})[target.key] = record
        planes.append((point,target))
    return planes, [_image_group(s,g.values(),0x0008114A) for s,g in groups.items()]


def _plane(index, point, target, segment):
    # 下面两个标准码标识数据的派生关系，不表示组织、疾病或诊断。
    purpose = ReportCode("121322","DCM","Source Image for Image Processing Operation")
    derivation = ReportCode("113076","DCM","Segmentation")
    src = _source(target)+[(0x0040A170,"SQ",[_code(purpose)])]
    link = [(0x00089215,"SQ",[_code(derivation)]),(0x00082112,"SQ",[src])]
    dims = (index+1,) if segment is None else (segment,index+1)
    items = [(0x00209111,"SQ",[[(0x00209157,"UL",dims)]]),
             (0x00209113,"SQ",[[(0x00200032,"DS",tuple(point))]]),(0x00089124,"SQ",[link])]
    if segment is not None:
        items.append((0x0062000A,"SQ",[[(0x0062000B,"US",segment)]]))
    return items


def _dimensions(org, label):
    def entry(index, group):
        return [(0x00209164,"UI",org),(0x00209165,"AT",index),(0x00209167,"AT",group)]
    indices = [entry(0x00200032,0x00209113)]
    if not label:
        indices.insert(0,entry(0x0062000B,0x0062000A))
    return [(0x00209221,"SQ",[[(0x00209164,"UI",org)]]),(0x00209222,"SQ",indices)]


def _pack(masks, bits, writer):
    """按帧顺序连续打包，不为单个非整字节平面添加虚构样本。"""
    chunks = []
    remainder = np.empty(0,dtype=np.uint8)
    for mask in masks:
        for plane in mask.samples:
            writer.cancel.check()
            if bits == 1:
                data = np.asarray(plane,dtype=np.uint8).reshape(-1)
                if len(remainder):
                    data = np.concatenate((remainder,data))
                usable = len(data)//8*8
                chunks.append(np.packbits(data[:usable],bitorder="little").tobytes())
                remainder = data[usable:].copy()
            else:
                chunks.append(plane.astype("<u2" if bits==16 else "u1",copy=False).tobytes())
    if len(remainder):
        chunks.append(np.packbits(remainder,bitorder="little").tobytes())
    return b"".join(chunks)


def _previous(writer, previous, masks, coordinate, properties):
    if previous is None:
        _require(not any(m.grid.ref.parser=="DICOM SEG" for m in masks), "original")
        return
    _require(isinstance(previous,SegDocument) and previous.reference==coordinate
             and len(previous.masks)==len(masks) and previous.original is not None,"original")
    writer.reference(previous.ref)
    doc = previous.original
    _require(doc.value(0x00080018)==previous.ref.key and doc.value(0x0020000D)==writer.info.study
             and doc.value(0x0020000E)!=writer.info.series,"identity")
    for entry in doc.items(0x00620002):
        key = entry.value(0x00620004)
        prop = properties.get(key)
        _require(isinstance(prop,SegmentProperty) and
                 (_read_code(entry,0x00620003),_read_code(entry,0x0062000F),
                  entry.value(0x00620009,""),entry.value(0x00620020,"")) ==
                 (prop.category,prop.property_type,prop.algorithm_name,prop.tracking_id),"property")
    # 只声明已重建的分割语义。标注扩展、设备和其他模块不从原件自动继承。
    writer.losses.extend(("replaced/instance-metadata","omitted/other-attributes"))
    for old,new in zip(previous.masks,masks):
        a,b = old.grid.ref,new.grid.ref
        _require((a.token,a.key,a.fields)==(b.token,b.key,b.fields) and b.revision>=a.revision
                 and (old.kind,old.segments,old.maximum,old.fraction,old.background)==(
                     new.kind,new.segments,new.maximum,new.fraction,new.background)
                 and np.array_equal(old.grid.geometry.affine,new.grid.geometry.affine)
                 and old.samples.shape == new.samples.shape, "original")
        if not np.array_equal(old.samples,new.samples):
            _require(b.revision > a.revision, "revision")
            writer.losses.append("replaced/pixels")


def encode_seg(masks, source_frames, context, *, properties, organization_uid, label,
               description="", creator="", original=None, authorized=False, limits=None, cancel=None):
    """按各层对应的实际原帧写出。保留整数段值、分数分母和原有重叠，不猜测变换。"""
    writer = _Writer(context,authorized,limits,cancel)
    if isinstance(masks,Segmentation):
        masks = (masks,)
    _require(isinstance(masks,(tuple,list)) and 0 < len(masks) <= writer.limits.max_frames
             and all(isinstance(m,Segmentation) for m in masks), "mask")
    masks = tuple(masks)
    first = masks[0]
    normal, spacing, orientation, dz = _orientation(first)
    kind = first.kind
    labeled = kind=="label"
    _require(not labeled or len(masks)==1, "mask")
    coordinate = _identifier(first.grid.dimensions.get("reference"))
    org = _identifier(organization_uid)
    _require(org != coordinate and all(uid not in (context.instance,context.series,context.study,
             context.implementation) for uid in (coordinate,org)), "identity")
    depth, h, w = first.samples.shape
    count = depth*len(masks)
    _require(count <= writer.limits.max_frames and max(h,w) <= 65535, "limit")
    parts = tuple(s for m in masks for s in m.segments)
    numbers = tuple(s.number for s in parts)
    _require(isinstance(properties,Mapping) and set(properties)==set(numbers),"property")
    if labeled:
        _require(first.background is None or first.background in numbers, "background")
        bits = 16 if max(numbers)>255 or first.samples.dtype.itemsize>1 else 8
    else:
        _require(numbers==tuple(range(1,len(masks)+1)), "numbering")
        bits = 1 if kind=="binary" else 8
    size = writer.limits.product(count,h,w,itemsize=max(1,bits//8))
    _require((size+7)//8 <= writer.limits.max_bytes if bits==1 else size<=writer.limits.max_bytes,
             "limit")
    _previous(writer,original,masks,coordinate,properties)
    planes, referenced = _sources(writer,source_frames,first.samples.shape,first,normal,coordinate)
    groups = []
    for mask in masks:
        _require(isinstance(mask.grid,Volume) and mask.grid.dimensions.get("reference")==coordinate
                 and not mask.grid.dimensions.get("lossy")
                 and mask.samples.shape==first.samples.shape and mask.kind==kind
                 and first.maximum==mask.maximum and first.fraction==mask.fraction
                 and np.array_equal(mask.grid.geometry.affine,first.grid.geometry.affine)
                 and mask.grid.geometry.space=="LPS" and mask.grid.geometry.unit=="mm"
                 and mask.grid.geometry.calibrated and not mask.grid.dimensions.get("unknown_depth"),
                 "geometry")
        writer.reference(mask.grid.ref)
        links = mask.grid.dimensions.get("source_frames")
        if links is not None:
            _require(len(links)==depth,"scope")
        else:
            _require(original is None,"scope")
        for i,(point,target) in enumerate(planes):
            writer.cancel.check()
            if links is not None:
                _require(links[i]==((target.key,target.frames),),"scope")
            groups.append(_plane(i,point,target,None if labeled else mask.segments[0].number))
    storage = _SEG+("7" if labeled else "4")
    rows = writer.common(storage,"SEG")+_content(label,description,creator)+_dimensions(org,labeled)
    shared = [(0x00289110,"SQ",[[(0x00280030,"DS",spacing),(0x00180088,"DS",dz)]]),
              (0x00209116,"SQ",[[(0x00200037,"DS",orientation)]])]
    rows += [(0x00080008,"CS",("DERIVED","PRIMARY")),(0x00080023,"DA",context.date),
             (0x00080033,"TM",context.time),(0x00081090,"LO",_string(context.model,"LO")),
             (0x00181000,"LO",_string(context.serial,"LO")),(0x00181020,"LO",_string(context.software,"LO")),
             (0x00081115,"SQ",referenced),(0x00200052,"UI",coordinate),
             (0x00201040,"LO",""),(0x00280002,"US",1),(0x00280004,"CS","MONOCHROME2"),
             (0x00280008,"IS",count),(0x00280010,"US",h),(0x00280011,"US",w),
             (0x00280100,"US",bits),(0x00280101,"US",bits),(0x00280102,"US",bits-1),
             (0x00280103,"US",0),(0x00282110,"CS","00"),
             (0x00620001,"CS","LABELMAP" if labeled else kind.upper()),
             (0x00620002,"SQ",[_segment(s,properties[s.number]) for s in parts]),
             (0x52009229,"SQ",[shared]),(0x52009230,"SQ",groups)]
    if kind == "fractional":
        rows += [(0x0062000E,"US",first.maximum),(0x00620010,"CS",first.fraction)]
    elif labeled:
        rows.append((0x00620013,"CS","NO"))
        if first.background is not None:
            rows.append((0x00280120,"US",first.background))
    rows.append((0x7FE00010,"OW" if bits==16 else "OB",_pack(masks,bits,writer)))
    result,doc = writer.finish("F22.05",storage,rows)
    check = read_seg(doc,first.grid.ref.token,cancel=writer.cancel)
    _require(check.reference==coordinate and len(check.masks)==len(masks), "roundtrip")
    for got, expected in zip(check.masks,masks):
        writer.cancel.check()
        _require((got.kind,got.segments,got.maximum,got.fraction,got.background)==(
                     kind,expected.segments,first.maximum,first.fraction,expected.background)
                 and np.array_equal(got.samples,expected.samples)
                 and np.allclose(got.grid.geometry.affine,expected.grid.geometry.affine,atol=1.e-7,rtol=0),
                 "roundtrip")
    return result
