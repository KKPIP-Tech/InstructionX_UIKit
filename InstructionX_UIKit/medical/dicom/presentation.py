# -*- coding: utf-8 -*-
"""选择单个目标帧的灰阶软拷贝呈现。图形不进入标注测量模型。"""

from dataclasses import dataclass, field
from math import isfinite

from ..documents import FrameRef
from ..models import DocumentRef
from ..source import CancelToken, MedicalError
from .dataset import _NATIVE
from .report import _target, _tuple, _points

_GSPS = "1.2.840.10008.5.1.4.1.1.11.1"


@dataclass(frozen=True, slots=True)
class DisplayGraphic:
    """只用于显示的图形或文本。坐标保留 DICOM 图像外边缘或显示区相对值。"""

    layer: str
    kind: str
    units: str
    points: tuple
    filled: bool = False
    text: str = ""
    box_units: str = ""
    bounds: tuple = ()
    align: str = "LEFT"
    leader: bool = False

    def __post_init__(self):
        if self.kind not in ("POINT", "POLYLINE", "CIRCLE", "ELLIPSE", "INTERPOLATED", "TEXT"):
            raise MedicalError("gsps.graphic")
        object.__setattr__(self, "points", tuple(tuple(p) for p in self.points))
        object.__setattr__(self, "bounds", tuple(tuple(p) for p in self.bounds))
        if self.kind == "TEXT":
            if (not self.text or len(self.points) > 1 or len(self.bounds) not in (0, 2)
                    or not (self.points or self.bounds) or self.align not in ("LEFT", "RIGHT", "CENTER")):
                raise MedicalError("gsps.text")
        elif self.bounds or self.text or len(self.points) < 1:
            raise MedicalError("gsps.graphic")
        for units, pts in ((self.units, self.points), (self.box_units, self.bounds)):
            if pts and (units not in ("PIXEL", "DISPLAY")
                        or any(len(pt) != 2 or not all(isfinite(v) and 0 <= v <= (
                            1 if units == "DISPLAY" else 1 << 24) for v in pt) for pt in pts)):
                raise MedicalError("gsps.units")


@dataclass(frozen=True, slots=True)
class PresentationState:
    """原始呈现引用、目标帧、显示区域及有序图文。拐角是变换前的一基像素地址。"""

    ref: DocumentRef
    target: DocumentRef
    area: tuple
    aspect: tuple
    rotation: int
    flip: bool
    window: tuple | None
    inverse: bool
    graphics: tuple = ()
    mode: str = "SCALE TO FIT"
    magnification: float = 1.
    original: object = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        for key in ("area", "aspect", "graphics"):
            object.__setattr__(self, key, tuple(getattr(self, key)))
        if self.window is not None:
            object.__setattr__(self, "window", tuple(self.window))
            if (len(self.window) != 2 or self.window[1] < 1 or not all(map(isfinite, self.window))):
                raise MedicalError("gsps.window")
        if (self.rotation not in (0, 90, 180, 270) or self.mode not in ("SCALE TO FIT", "MAGNIFY", "TRUE SIZE")
                or len(self.area) != 4 or not all(type(x) is int and abs(x) <= 1 << 24 for x in self.area)
                or len(self.aspect) != 2 or not all(isfinite(x) and x > 0 for x in self.aspect)
                or not 0 < self.magnification <= 65536 or type(self.flip) is not bool
                or type(self.inverse) is not bool or not all(isinstance(g, DisplayGraphic) for g in self.graphics)):
            raise MedicalError("gsps.transform")
        a, b, c, d = self.area
        dx, dy = ((c-a, d-b), (b-d, c-a), (a-c, b-d), (d-b, a-c))[self.rotation//90]
        if (-dx if self.flip else dx) < 0 or dy < 0:
            raise MedicalError("gsps.order")

    def validate(self, frame):
        """验证文档来源、目标帧版本与图形边界，失败不修改视口。"""
        if not isinstance(frame, FrameRef) or frame.ref != self.target or frame.pixels.ndim != 2:
            raise MedicalError("gsps.target")
        h, w = frame.pixels.shape
        for obj in self.graphics:
            for units, pts in ((obj.units, obj.points), (obj.box_units, obj.bounds)):
                if units == "PIXEL" and any(x > w or y > h for x, y in pts):
                    raise MedicalError("gsps.bounds")


def _matches(target, frame):
    n = frame.dimensions.get("frame", 1)
    return (not target.segments and target.key == frame.ref.key and target.storage == frame.dimensions.get("storage")
            and (not target.frames or n in target.frames)
            and (frame.ref.parser != "DICOM" or frame.ref.fields == (n,)))


def _applies(doc, frame):
    refs = doc.items(0x00081140)
    return 0x00081140 not in doc.elements or any(_matches(_target(r), frame) for r in refs)


def _pair(doc, tag, typ=float):
    v = _tuple(doc.value(tag))
    try:
        a, b = map(typ, v)
    except (TypeError, ValueError):
        raise MedicalError("gsps.pair") from None
    if not all(map(isfinite, (a, b))):
        raise MedicalError("gsps.pair")
    return a, b


def _flag(obj, tag, default=""):
    value = obj.value(tag, default)
    if value not in ("Y", "N"):
        raise MedicalError("gsps.flag")
    return value == "Y"


def _annotations(doc, frame, cancel):
    levels = {}
    for item in doc.items(0x00700060):
        name = item.value(0x00700002)
        if not name or name in levels:
            raise MedicalError("gsps.layer")
        levels[name] = item.number(0x00700062, integer=True)
        if levels[name] is None:
            raise MedicalError("gsps.layer")
    out = []
    for group in doc.items(0x00700001):
        if not _applies(group, frame):
            continue
        name = group.value(0x00700002)
        if name not in levels or group.items(0x00700209):
            raise MedicalError("gsps.layer")
        for obj in group.items(0x00700009):
            cancel.check()
            kind, points = _points(obj, 2)
            if (obj.number(0x00700020) != 2 or obj.number(0x00700021) != len(points)
                    or kind in ("POLYLINE", "INTERPOLATED") and len(points) < 2):
                raise MedicalError("gsps.graphic")
            closed = kind in ("CIRCLE", "ELLIPSE") or len(points) > 1 and points[0] == points[-1]
            filled = _flag(obj, 0x00700024, "" if closed else "N")
            if filled and not closed:
                raise MedicalError("gsps.fill")
            out.append(DisplayGraphic(name, kind, obj.value(0x00700005), points, filled))
        for obj in group.items(0x00700008):
            cancel.check()
            anchor = (_pair(obj, 0x00700014),) if 0x00700014 in obj.elements else ()
            bounds = ()
            if 0x00700010 in obj.elements or 0x00700011 in obj.elements:
                bounds = _pair(obj, 0x00700010), _pair(obj, 0x00700011)
            text = "\\".join(_tuple(obj.value(0x00700006)))
            out.append(DisplayGraphic(name, "TEXT", obj.value(0x00700004, ""), anchor,
                                      text=text, box_units=obj.value(0x00700003, ""), bounds=bounds,
                                      align=obj.value(0x00700012, "LEFT"),
                                      leader=_flag(obj, 0x00700015) if anchor else False))
    return tuple(sorted(out, key=lambda obj: levels[obj.layer]))


def read_gsps(document, token, frame, *, revision=0, cancel=None):
    """只读取匹配实例与帧的显示状态。支持 LINEAR 窗和几何变换，拒绝未实现的像素流水线。"""
    doc = document
    cancel = cancel or CancelToken(doc.source.limits.timeout_ms)
    cancel.check()
    uid = doc.value(0x00080018)
    if (doc.syntax not in _NATIVE or doc.value(0x00080016) != _GSPS or not uid
            or not isinstance(frame, FrameRef)):
        raise MedicalError("gsps.type")
    series = frame.dimensions.get("series")
    if not series or not any(group.value(0x0020000E) == series and _matches(_target(src), frame)
                             for group in doc.items(0x00081115) for src in group.items(0x00081140)):
        raise MedicalError("gsps.target")
    lut = doc.value(0x20500020)
    if (lut not in ("IDENTITY", "INVERSE") or any(k in doc.elements for k in (
            0x20500010, 0x00283000, 0x00181600, 0x00286100))):
        raise MedicalError("gsps.lut")
    if 0x00281052 in doc.elements or 0x00281053 in doc.elements:
        if (doc.number(0x00281052) != frame.intercept or doc.number(0x00281053) != frame.slope):
            raise MedicalError("gsps.modality")
    if (0x00700042 in doc.elements) != (0x00700041 in doc.elements):
        raise MedicalError("gsps.transform")
    angle = doc.number(0x00700042, 0, integer=True)
    flip = _flag(doc, 0x00700041, "N")
    areas = [a for a in doc.items(0x0070005A) if _applies(a, frame)]
    if len(areas) != 1 or areas[0].value(0x00480301, "FRAME") != "FRAME":
        raise MedicalError("gsps.area")
    obj = areas[0]
    area = _pair(obj, 0x00700052, int)+_pair(obj, 0x00700053, int)
    mode = obj.value(0x00700100)
    if 0x00700101 in obj.elements:
        aspect = _pair(obj, 0x00700101)
    elif mode != "TRUE SIZE":
        aspect = _pair(obj, 0x00700102, int)
    else:
        raise MedicalError("gsps.spacing")
    factor = obj.number(0x00700103) if mode == "MAGNIFY" else 1.
    voi = [v for v in doc.items(0x00283110) if _applies(v, frame)]
    window = None
    if voi:
        v = voi[0]
        if len(voi) > 1 or v.value(0x00281056, "LINEAR") != "LINEAR" or 0x00283010 in v.elements:
            raise MedicalError("gsps.voi")
        window = v.number(0x00281050), v.number(0x00281051)
        if None in window:
            raise MedicalError("gsps.window")
    if factor is None:
        raise MedicalError("gsps.spacing")
    state = PresentationState(DocumentRef(token, uid, revision, "DICOM GSPS"), frame.ref, area, aspect,
                              angle, flip, window, lut == "INVERSE", _annotations(doc, frame, cancel),
                              mode, factor, doc)
    state.validate(frame)
    return state
