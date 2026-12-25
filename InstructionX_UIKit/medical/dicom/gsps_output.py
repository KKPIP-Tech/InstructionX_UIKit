# -*- coding: utf-8 -*-
"""单帧灰阶呈现状态写出。图形坐标沿用显示边缘坐标，不生成测量值。"""

from struct import pack, unpack

from ._output import (
    _Writer, _content, _image_group, _image_target, _require, _source, _string, _untouched,
)
from .presentation import PresentationState, _GSPS, read_gsps
from .report import _target


_GRAPHICS = frozenset(int(s,16) for s in (
    "00080005 00080016 00080018 00080060 00081115 00081140 00081150 00081155 00081160 "
    "0020000E 00281050 00281051 00281056 00283110 00480301 20500020 "
    "00700001 00700002 00700003 00700004 00700005 00700006 00700008 00700009 "
    "00700010 00700011 00700012 00700014 00700015 00700020 00700021 00700022 00700023 "
    "00700024 00700041 00700042 00700052 00700053 0070005A 00700060 00700062 "
    "00700100 00700101 00700102 00700103").split())


def _pair(value, writer):
    # FL 只容纳单精度，源值转换造成的可见误差必须显式列出。
    rounded = unpack("<ff",pack("<ff",*value))
    _require(all(abs(a-b) <= 1e-4 for a,b in zip(value,rounded)), "precision")
    if rounded != tuple(value):
        writer.losses.append("precision/float32")
    return rounded


def _annotation(obj, writer):
    if obj.kind == "TEXT":
        _require(not obj.filled and (obj.points or not obj.leader) and
                 (obj.bounds or obj.align=="LEFT"), "text")
        row = [(0x00700006,"ST",_string(obj.text,"ST"))]
        if obj.points:
            row += [(0x00700004,"CS",obj.units),(0x00700014,"FL",_pair(obj.points[0],writer)),
                    (0x00700015,"CS","Y" if obj.leader else "N")]
        if obj.bounds:
            low,high = obj.bounds
            _require(all(a < b for a,b in zip(low,high)), "bounds")
            row += [(0x00700003,"CS",obj.box_units),(0x00700010,"FL",_pair(low,writer)),
                    (0x00700011,"FL",_pair(high,writer)),(0x00700012,"CS",obj.align)]
        return 0x00700008,row
    n = len(obj.points)
    _require(n <= 8191 and n == {"POINT":1,"CIRCLE":2,"ELLIPSE":4}.get(obj.kind,n)
             and (n > 1 or obj.kind=="POINT"), "graphic")
    closed = obj.kind in ("ELLIPSE","CIRCLE") or n>1 and obj.points[0]==obj.points[-1]
    _require(not obj.filled or closed,"graphic")
    row = [(0x00700005,"CS",obj.units),(0x00700020,"US",2),(0x00700021,"US",n),
           (0x00700022,"FL",tuple(v for xy in obj.points for v in _pair(xy,writer))),
           (0x00700023,"CS",obj.kind)]
    if closed:
        row.append((0x00700024,"CS","Y" if obj.filled else "N"))
    return 0x00700009,row


def _prior(state, writer, frame, target):
    writer.reference(state.ref)
    doc = state.original
    if doc is None:
        return None
    _require(doc.value(0x00080018) == state.ref.key and
             doc.value(0x0020000D,writer.info.study) == writer.info.study, "identity")
    original = read_gsps(doc,state.ref.token,frame,cancel=writer.cancel)
    refs = [img for group in doc.items(0x00081115) for img in group.items(0x00081140)]
    _require(len(refs)==1 and _target(refs[0]) == target,"scope")
    _require(all(len(doc.items(t)) <= 1 for t in (0x0070005A,0x00283110)), "scope")
    for tag in (0x0070005A,0x00283110,0x00700001):
        for group in doc.items(tag):
            refs = group.items(0x00081140)
            _require(not refs or len(refs)==1 and _target(refs[0]) == target,"scope")
    if original.graphics != state.graphics:
        writer.losses.append("replaced/graphics")
    if (original.area,original.aspect,original.rotation,original.flip,original.window,original.inverse,
            original.mode,original.magnification) != (state.area,state.aspect,state.rotation,state.flip,
            state.window,state.inverse,state.mode,state.magnification):
        writer.losses.append("replaced/presentation")
    _untouched(writer,doc,_GRAPHICS)
    return doc.items(0x0070005A)[0]


def encode_gsps(state, frame, context, *, label, description="", creator="", pixel_spacing=None,
                authorized=False, limits=None, cancel=None):
    """生成新的单帧 GSPS。相对像素比例不能伪装成毫米间距。"""
    writer = _Writer(context,authorized,limits,cancel)
    _require(isinstance(state,PresentationState), "presentation")
    state.validate(frame)
    _require(frame.photometric in ("MONOCHROME1","MONOCHROME2"), "image")
    series, target = _image_target(writer,frame)
    prior = _prior(state,writer,frame,target)
    if pixel_spacing is None:
        pixel_spacing = (0x00700101 in prior.elements if prior is not None else state.mode=="TRUE SIZE")
    _require(type(pixel_spacing) is bool, "spacing")
    if prior is not None:
        _require(pixel_spacing == (0x00700101 in prior.elements), "spacing")
    references = (0x00081140,"SQ",[_source(target)])
    area = [references,(0x00700052,"SL",state.area[:2]),(0x00700053,"SL",state.area[2:]),
            (0x00700100,"CS",state.mode)]
    if pixel_spacing:
        area.append((0x00700101,"DS",state.aspect))
    else:
        _require(state.mode!="TRUE SIZE" and all(float(v).is_integer() for v in state.aspect),"spacing")
        area.append((0x00700102,"IS",tuple(map(int,state.aspect))))
    if state.mode == "MAGNIFY":
        factor = _pair((state.magnification,0.),writer)[0]
        area.append((0x00700103,"FL",factor))
    else:
        _require(state.magnification == 1., "magnification")
    rows = writer.common(_GSPS,"PR")+_content(label,description,creator)
    rows += [(0x00081115,"SQ",[_image_group(series,[target])]),(0x00700082,"DA",context.date),
             (0x00700083,"TM",context.time),(0x00700041,"CS","Y" if state.flip else "N"),
             (0x00700042,"US",state.rotation),(0x0070005A,"SQ",[area]),
             (0x20500020,"CS","INVERSE" if state.inverse else "IDENTITY")]
    if frame.slope!=1 or frame.intercept!=0:
        rows.extend([(0x00281052,"DS",frame.intercept),(0x00281053,"DS",frame.slope),
                     (0x00281054,"LO",_string(frame.unit,"LO"))])
    if state.window:
        rows.append((0x00283110,"SQ",[[references,(0x00281050,"DS",state.window[0]),
                                      (0x00281051,"DS",state.window[1])]]))
    names, groups = [], []
    _require(len(state.graphics) <= writer.limits.max_elements, "limit")
    for obj in state.graphics:
        writer.cancel.check()
        name = _string(obj.layer,"CS")
        if not names or names[-1]!=name:
            _require(name not in names,"order")
            names.append(name)
        tag,record = _annotation(obj,writer)
        groups.append([references,(0x00700002,"CS",name),(tag,"SQ",[record])])
    if groups:
        layers = [[(0x00700002,"CS",name),(0x00700062,"IS",i)] for i,name in enumerate(names,1)]
        rows += [(0x00700001,"SQ",groups),(0x00700060,"SQ",layers)]
    result, doc = writer.finish("F23.03",_GSPS,rows)
    check = read_gsps(doc,state.ref.token,frame,cancel=writer.cancel)
    _require((check.area,check.aspect,check.window,check.rotation,check.flip,check.inverse,check.mode) ==
             (state.area,state.aspect,state.window,state.rotation,state.flip,state.inverse,state.mode)
             and len(check.graphics) == len(state.graphics), "roundtrip")
    return result
