# -*- coding: utf-8 -*-
"""窄模板共用的显式小端编码与输出。原对象、身份和新目标由调用方控制。"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from math import isfinite
import os
from pathlib import Path
import re
from struct import pack, error as StructError
from tempfile import NamedTemporaryFile

from ..extensions import Encoded
from ..models import DocumentRef
from ..reports import ReportCode
from ..source import CancelToken, Limits, MedicalError, SourceSet
from .dataset import EXPLICIT, _LONG, read_dicom
from .manufacturing import _uid


def _require(valid, reason):
    if not valid:
        raise MedicalError("export."+reason,"encode")


def _identifier(value):
    _require(_uid(value) and value.split(".")[0] in ("0","1","2")
             and (value.startswith("2.") or int(value.split(".")[1]) <= 39), "uid")
    return value


def _string(value, vr, *, empty=False):
    _require(isinstance(value,str) and (empty or value) and value == value.strip()
             and "\\" not in value and not any(ord(c)<32 or ord(c)==127 for c in value), "text")
    if not value:
        return value
    maximum = {"CS":16, "LO":64, "SH":16, "UI":64, "IS":12, "DS":16, "PN":64,
               "DA":8, "TM":16, "ST":1024, "UT":65534}.get(vr,65534)
    _require(len(value) <= maximum,"text")
    if vr == "CS":
        _require(re.fullmatch(r"[A-Z0-9_ ]+",value), "text")
    if vr == "UI":
        _identifier(value)
    if vr == "IS":
        _require(re.fullmatch(r"[+-]?[0-9]+",value) and -(1<<31) <= int(value) < 1<<31, "number")
    if vr == "DS":
        _require(re.fullmatch(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",value)
                 and isfinite(float(value)), "number")
        try:
            _require(float(value) != 0 or not Decimal(value), "number")
        except InvalidOperation:
            raise MedicalError("export.number","encode") from None
    return value


def _decimal(value):
    """优先保留原文。几何只允许在 16 字节 DS 以内精确往返的数字。"""
    if isinstance(value,str):
        return _string(value,"DS")
    if isinstance(value,bool):
        raise MedicalError("export.number","encode")
    try:
        n = float(value)
    except (TypeError,ValueError,OverflowError):
        raise MedicalError("export.number","encode") from None
    _require(isfinite(n),"number")
    if n == int(n) and len(str(int(n))) <= 16:
        return str(int(n))
    for digits in range(17,0,-1):
        raw = format(n,f".{digits}g")
        if len(raw)<=16 and float(raw)==n:
            return raw
    raise MedicalError("export.precision","encode")


@dataclass(frozen=True, slots=True, kw_only=True)
class DicomOutput:
    """宿主指定的新实例上下文。所有可识别字段默认留空，不扫描或继承原病人信息。"""

    study: str
    series: str
    instance: str
    implementation: str
    series_number: int
    instance_number: int
    date: str
    time: str
    manufacturer: str
    model: str = ""
    serial: str = ""
    software: str = ""
    patient_id: str = field(default="",repr=False)
    patient_name: str = field(default="",repr=False)
    birth_date: str = field(default="",repr=False)
    sex: str = field(default="",repr=False)
    study_date: str = ""
    study_time: str = ""
    accession: str = field(default="",repr=False)
    study_id: str = field(default="",repr=False)
    referring: str = field(default="",repr=False)

    def __post_init__(self):
        ids = tuple(_identifier(v) for v in (self.study,self.series,self.instance,self.implementation))
        _require(len(set(ids)) == 4,"identity")
        for n in (self.series_number,self.instance_number):
            _require(type(n) is int and -(1<<31) <= n < 1<<31, "number")
        for value in (self.date,self.time):
            _require(isinstance(value,str) and value,"date")
        for value in (self.date,self.study_date,self.birth_date):
            if value != "":
                _require(isinstance(value,str) and re.fullmatch("[0-9]{8}",value),"date")
                try:
                    datetime.strptime(value,"%Y%m%d")
                except ValueError:
                    raise MedicalError("export.date","encode") from None
        for value in (self.time,self.study_time):
            if value != "":
                _require(isinstance(value,str) and re.fullmatch(
                    r"(?:[01][0-9]|2[0-3])[0-5][0-9][0-5][0-9](?:\.[0-9]{1,6})?",value), "date")
        _require(self.sex in ("","M","F","O"),"text")
        _string(self.manufacturer,"LO")


@dataclass(frozen=True, slots=True)
class DicomExport(Encoded):
    """新实例编码、确切来源和损失清单。输出必须再次授权并确认影响。"""

    payload: bytes = field(repr=False)
    profile: str = ""
    instance: str = ""

    @property
    def digest(self):
        return sha256(self.payload).hexdigest()

    def write_new(self, path, *, authorized=False, accept_losses=(), cancel=None):
        """只向同目录下的新目标原子交付，冲突或取消时清理临时文件。"""
        _require(authorized is True, "permission")
        _require(set(accept_losses) == set(self.losses),"losses")
        cancel = cancel or CancelToken()
        cancel.check()
        dest = Path(path)
        _require(dest.name not in ("",".","..") and ":" not in dest.name, "target")
        try:
            with NamedTemporaryFile(dir=dest.parent, prefix=".uikit-", delete_on_close=False) as handle:
                for offset in range(0,len(self.payload),1<<20):
                    cancel.check()
                    handle.write(self.payload[offset:offset+(1<<20)])
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                cancel.check()
                # 硬链接原子创建，已有文件、目录或符号链接均不会被覆盖。
                os.link(handle.name,dest)
        except FileExistsError:
            raise MedicalError("export.exists","write") from None
        except (OSError,ValueError) as exc:
            if isinstance(exc,MedicalError):
                raise
            raise MedicalError("export.target","write") from None
        return self.digest


def _tag(t):
    return pack("<HH",t>>16,t&65535)


def _item(tag, vr, data):
    if len(data)%2:
        data += b"\0" if vr in ("OB","OW","UI") else b" "
    _require(len(data) <= (0xfffffffe if vr in _LONG else 65534),"length")
    size = b"\0\0"+pack("<I",len(data)) if vr in _LONG else pack("<H",len(data))
    return _tag(tag)+vr.encode("ascii")+size+data


class _Writer:
    """显式长度序列，预算与取消对嵌套项目同样生效。"""

    def __init__(self, context, authorized, limits, cancel):
        _require(authorized is True, "permission")
        _require(isinstance(context,DicomOutput), "context")
        self.limits = limits or Limits()
        self.cancel = cancel or CancelToken(self.limits.timeout_ms)
        self.cancel.check()
        self.info = context
        self.remaining = self.limits.max_elements
        self.sources = []
        self.losses = []

    def reference(self, ref):
        _require(isinstance(ref,DocumentRef) and ref.key not in (
            self.info.instance,self.info.series,self.info.implementation), "identity")
        self.sources.append(ref)

    def _data(self, vr, value, depth):
        if vr == "SQ":
            chunks, size = [],0
            for record in value:
                body = self.dataset(record,depth+1)
                size += 8+len(body)
                _require(size <= self.limits.max_bytes, "limit")
                chunks.extend((_tag(0xfffee000),pack("<I",len(body)),body))
            return b"".join(chunks)
        if vr in ("OB","OW"):
            _require(isinstance(value,bytes),"binary")
            return value
        values = value if isinstance(value,(list,tuple)) else (value,)
        _require(0 < len(values) <= self.limits.max_elements,"limit")
        if vr == "AT":
            return b"".join(_tag(t) for t in values)
        code = {"US":"H","UL":"I","SL":"i","FL":"f","FD":"d"}.get(vr)
        if code:
            try:
                _require(all(isfinite(v) and type(v) is not bool for v in values),"number")
                return pack("<"+str(len(values))+code,*values)
            except (StructError,OverflowError,ValueError,TypeError):
                raise MedicalError("export.number","encode") from None
        def text(v):
            if vr == "DS":
                return _decimal(v)
            if vr == "IS" and type(v) is int:
                v = str(v)
            return _string(v,vr,empty=len(values)==1)
        try:
            return "\\".join(map(text,values)).encode("utf8")
        except UnicodeError:
            raise MedicalError("export.text","encode") from None

    def dataset(self, rows, depth=0):
        _require(depth <= self.limits.max_depth,"limit")
        chunks, size, seen = [],0,set()
        for tag,vr,value in sorted(rows,key=lambda row:row[0]):
            self.cancel.check()
            self.remaining -= 1
            _require(self.remaining >= 0,"limit")
            _require(tag not in seen, "duplicate")
            seen.add(tag)
            data = self._data(vr,value,depth)
            size += len(data)+8+(4 if vr in _LONG else 0)+len(data)%2
            _require(size <= self.limits.max_bytes, "limit")
            chunks.append(_item(tag,vr,data))
        return b"".join(chunks)

    def common(self, storage, modality):
        x = self.info
        _require(storage not in (x.study,x.series,x.instance,x.implementation),"identity")
        return [
            (0x00080005,"CS","ISO_IR 192"),(0x00080016,"UI",storage),(0x00080018,"UI",x.instance),
            (0x00080020,"DA",x.study_date),(0x00080030,"TM",x.study_time),
            (0x00080050,"SH",x.accession),(0x00080060,"CS",modality),(0x00080070,"LO",x.manufacturer),
            (0x00080090,"PN",x.referring),(0x00100010,"PN",x.patient_name),(0x00100020,"LO",x.patient_id),
            (0x00100030,"DA",x.birth_date),(0x00100040,"CS",x.sex),(0x0020000D,"UI",x.study),
            (0x0020000E,"UI",x.series),(0x00200010,"SH",x.study_id),
            (0x00200011,"IS",x.series_number),(0x00200013,"IS",x.instance_number),
        ]

    def finish(self, profile, storage, body):
        header = self.dataset([(0x00020001,"OB",b"\0\1"),(0x00020002,"UI",storage),
                               (0x00020003,"UI",self.info.instance),(0x00020010,"UI",EXPLICIT),
                               (0x00020012,"UI",self.info.implementation)])
        body = self.dataset(body)
        _require(144+len(header)+len(body) <= self.limits.max_bytes,"limit")
        payload = bytes(128)+b"DICM"+_item(0x00020000,"UL",pack("<I",len(header)))+header+body
        result = DicomExport(payload,tuple(dict.fromkeys(self.sources)),tuple(dict.fromkeys(self.losses)),
                             profile,self.info.instance)
        doc = read_dicom(SourceSet({"output":payload},limits=self.limits),cancel=self.cancel)
        _require(doc.value(0x00080018) == self.info.instance and doc.value(0x00080016) == storage,"identity")
        return result,doc


def _code(code: ReportCode):
    _require(isinstance(code,ReportCode) and code.value and code.scheme and code.meaning,"code")
    rows = [(0x00080100,"SH",code.value),(0x00080102,"SH",code.scheme),(0x00080104,"LO",code.meaning)]
    if code.version:
        rows.append((0x00080103,"SH",code.version))
    return rows


def _source(target):
    rows = [(0x00081150,"UI",_identifier(target.storage)),(0x00081155,"UI",_identifier(target.key))]
    if target.frames:
        rows.append((0x00081160,"IS",target.frames))
    if target.segments:
        rows.append((0x0062000B,"US",target.segments))
    return rows

def _image_target(writer, frame):
    """验证当前帧作用域与调用者选择的检查。引用不能跨修订或跨帧补配。"""
    from ..documents import FrameRef
    from ..reports import ReportTarget

    _require(isinstance(frame, FrameRef), "image")
    data = frame.dimensions
    n, count = data.get("frame"), data.get("frames")
    _require(type(n) is int and type(count) is int and 1 <= n <= count
             and frame.ref.fields == (n,) and frame.ref.parser == "DICOM","frame")
    _require(data.get("study") == writer.info.study, "study")
    series = _identifier(data.get("series"))
    _require(series not in (writer.info.series,writer.info.instance,frame.ref.key,writer.info.study),
             "identity")
    writer.reference(frame.ref)
    return series,ReportTarget(_identifier(frame.ref.key), _identifier(data.get("storage")),
                               (n,) if count > 1 else ())


def _image_group(series, targets, tag=0x00081140):
    return [(0x0020000E,"UI",series),(tag,"SQ",[_source(t) for t in targets])]


def _content(label, description, creator):
    return [(0x00700080,"CS",_string(label,"CS")),(0x00700081,"LO",description),
            (0x00700084,"PN",creator)]


def _untouched(writer, original, supported):
    """列出本模板没有保留的原始标签。只带标签路径，不把任何字段内容写入诊断。"""
    def walk(node, path):
        writer.cancel.check()
        for tag, elem in node.elements.items():
            if tag >> 16 == 2:
                continue
            here = path+f"{tag:08X}"
            if tag not in supported:
                writer.losses.append("omitted/"+here)
            elif elem.items:
                for i, part in enumerate(elem.items):
                    walk(part,here+f"/{i+1}/")
    walk(original,"")
