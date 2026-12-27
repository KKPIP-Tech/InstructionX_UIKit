# -*- coding: utf-8 -*-
"""仅检查宿主传入的本地 DICOMweb 响应，不使用任何网络客户端。"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from email.message import Message
from hashlib import sha256
import re

from ._json import parse_json
from .dicom import read_dicom, read_dicom_frame
from .models import DocumentRef, frozen
from .source import CancelToken, MedicalError, SourceSet


_TYPES = {"QIDO-RS": {"query"}, "STOW-RS": {"receipt"},
          "WADO-RS": {"metadata", "instance", "frame", "rendered", "bulk"}}
_UID = re.compile(r"[0-9]+(?:\.[0-9]+)*")
_PATH = re.compile(r"/instances/([0-9.]+)(?:/frames/([1-9]\d*))?(?=[/?#]|$)")
_LABELS = ("content-type", "content-length", "content-id", "warning")


@dataclass(frozen=True, slots=True)
class DicomPart:
    """一项本地资源。ref 标识响应中的项目，instance 和 frame 负责跨响应定位。"""

    ref: DocumentRef
    service: str
    kind: str
    instance: str = ""
    storage: str = ""
    frame: int | None = None
    http: int | None = None
    status: str = ""
    reason: int | None = None
    span: tuple = ()
    headers: object = field(default_factory=dict)
    tags: object = field(default_factory=dict)
    preview: str = ""
    digest: bytes = field(default=b"", repr=False)
    sequence: str = ""
    ordinal: int = 0

    def __post_init__(self):
        if (not isinstance(self.ref, DocumentRef) or self.kind not in _TYPES.get(self.service, ())
                or self.frame is not None and (type(self.frame) is not int or self.frame < 1)
                or self.http is not None and (type(self.http) is not int or not 100 <= self.http <= 599)
                or self.reason is not None and (type(self.reason) is not int or not 0 <= self.reason <= 65535)
                or self.status not in ("", "stored", "warning", "failed")
                or (self.kind == "receipt") != bool(self.status)
                or self.span and (len(self.span) != 2 or not 0 <= self.span[0] <= self.span[1])
                or not isinstance(self.preview, str) or len(self.preview) > 4096):
            raise MedicalError("web.part")
        for uid in (self.instance, self.storage):
            if uid and (len(uid) > 64 or not _UID.fullmatch(uid)):
                raise MedicalError("web.uid")
        object.__setattr__(self, "headers", frozen(self.headers))
        object.__setattr__(self, "tags", frozen(self.tags))
        object.__setattr__(self, "span", tuple(self.span))
        object.__setattr__(self, "digest", bytes(self.digest))

    def frame_ref(self):
        """仅返回已知原帧的身份。渲染图、批量帧和不明来源不推断原始像素。"""
        if self.kind != "frame" or not (self.instance and self.frame):
            return None
        return replace(self.ref, key=self.instance, parser="DICOM", fields=(self.frame,))


def _values(obj, key, vr):
    attr = obj.child(key)
    if not attr:
        return ()
    actual, values = attr.child("vr"), attr.child("Value")
    if (attr.kind != "object" or actual is None or actual.value != vr
            or values is not None and values.kind != "array"):
        raise MedicalError("web.attribute")
    return values.children if values else ()


def _single(obj, key, vr="UI"):
    values = _values(obj, key, vr)
    if not values:
        return None
    item, expected = values[0], "number" if vr == "US" else "string"
    if len(values) != 1 or item.kind != expected or len(item.value) > 256:
        raise MedicalError("web.attribute")
    if vr == "US":
        if not item.value.isdecimal() or len(item.value) > 5:
            raise MedicalError("web.reason")
        return int(item.value)
    return item.value


def _receipts(root):
    if root.kind != "object":
        raise MedicalError("web.response")
    for sequence in ("00081199", "00081198", "0008119A"):
        failed = sequence != "00081199"
        for i, item in enumerate(_values(root, sequence, "SQ"), 1):
            reason = _single(item, "00081197" if failed else "00081196", "US")
            uid = _single(item, "00081155")
            storage = _single(item, "00081150")
            if (item.kind != "object" or failed and reason is None
                    or sequence != "0008119A" and not (uid and storage)
                    or item.child("00081196" if failed else "00081197")):
                raise MedicalError("web.receipt")
            state = "failed" if failed else "warning" if reason is not None else "stored"
            yield item, dict(kind="receipt", instance=uid or "", storage=storage or "",
                             status=state, reason=reason, sequence=sequence, ordinal=i)


def _metadata(root, service, allowed):
    if root.kind != "array":
        raise MedicalError("web.response")
    for item in root.children:
        if item.kind != "object":
            raise MedicalError("web.attribute")
        tags = {}
        for attr in item.children:
            vr = attr.child("vr")
            if (not re.fullmatch("[A-F0-9]{8}", attr.key) or not vr
                    or not re.fullmatch("[A-Z]{2}", vr.value)):
                raise MedicalError("web.tag")
            if attr.key in allowed:
                values = _values(item, attr.key, vr.value)
                tags[attr.key] = tuple(v.value for v in values if v.kind not in ("array", "object"))
        yield item, dict(kind="query" if service == "QIDO-RS" else "metadata",
                         instance=_single(item, "00080018") or "",
                         storage=_single(item, "00080016") or "", tags=tags)


def _media(value):
    if not isinstance(value, str) or len(value) > 2048 or "\r" in value or "\n" in value:
        raise MedicalError("web.type")
    msg = Message()
    msg["Content-Type"] = value
    return msg.get_content_type(), msg.get_boundary()


def _parts(raw, content_type, max_parts):
    media, boundary = _media(content_type)
    if media != "multipart/related":
        yield {"content-type":content_type}, 0, len(raw)
        return
    if not boundary or not re.fullmatch(r"[0-9A-Za-z'()+_,./:=? -]{1,70}", boundary):
        raise MedicalError("web.boundary")
    marker = b"--"+boundary.encode("ascii")
    delim = re.compile(rb"\r\n"+re.escape(marker)+rb"(?=\r\n|--(?:\r\n|\Z))")
    if not raw.startswith(marker):
        raise MedicalError("web.boundary")
    pos = len(marker)
    for _ in range(max_parts):
        if raw[pos:pos+2] != b"\r\n":
            raise MedicalError("web.boundary")
        end = raw.find(b"\r\n\r\n", pos+2, pos+16384)
        if end < 0:
            raise MedicalError("web.headers")
        fields = {}
        for line in raw[pos+2:end].split(b"\r\n"):
            key, sep, value = line.partition(b":")
            name = key.decode("latin1").lower()
            if (not sep or not re.fullmatch(r"[a-z0-9-]+", name) or name in fields
                    or any(c not in range(32, 127) and c != 9 for c in value)):
                raise MedicalError("web.headers")
            fields[name] = value.strip().decode("ascii")
        m = delim.search(raw, end+4)
        if not m or "content-type" not in fields:
            raise MedicalError("web.boundary")
        if (fields.get("content-transfer-encoding","binary").lower() != "binary"
                or "content-length" in fields and fields["content-length"] != str(m.start()-end-4)):
            raise MedicalError("web.length")
        yield fields, end+4, m.start()
        pos = m.end()
        if raw[pos:pos+2] == b"--":
            if raw[pos+2:] not in (b"", b"\r\n"):
                raise MedicalError("web.boundary")
            return
    raise MedicalError("web.limit")


def read_dicomweb(source, ref, service, *, content_type="application/dicom+json", http=None,
                  location="", headers=None, tags=(), preview=False, purpose="", cancel=None):
    """按明确声明的事务读取。仅返回允许的标签，原文预览需宿主显式授权且限制长度。"""
    if (service not in _TYPES or not isinstance(ref, DocumentRef)
            or purpose not in ("", "rendered", "frame", "instance", "bulk")):
        raise MedicalError("web.service")
    limits = source.limits
    cancel = cancel or CancelToken(limits.timeout_ms)
    if source.size() > limits.decoded_bytes:
        raise MedicalError("web.limit")
    allowed = frozenset(tags)
    meta = {str(k).lower(): str(v)[:2048] for k,v in (headers or {}).items()
            if str(k).lower() in _LABELS}
    meta["content-type"] = content_type
    media = _media(content_type)[0]
    items = []
    if media == "application/dicom+json":
        if purpose:
            raise MedicalError("web.type")
        root, raw = parse_json(source, cancel)
        entries = _receipts(root) if service == "STOW-RS" else _metadata(root, service, allowed)
        for i, (item, kwargs) in enumerate(entries):
            if not i % 256:
                cancel.check()
            left, right = item.span
            sample = raw[left:min(left+4096, right)].decode("utf8", "ignore") if preview else ""
            key = replace(ref, key=f"{ref.key}/{i}", parser=service)
            items.append(DicomPart(key, service, span=item.span, headers=meta, preview=sample,
                                   http=http, **kwargs))
        if service == "STOW-RS" and not items:
            raise MedicalError("web.receipt")
    elif service == "WADO-RS":
        raw = source.read(cancel=cancel)
        count = 0
        for i, (fields, begin, end) in enumerate(_parts(raw, content_type, limits.max_elements)):
            cancel.check()
            kind, _ = _media(fields["content-type"])
            path = fields.get("content-location", location).split("?",1)[0].split("#",1)[0]
            match = _PATH.search(path)
            instance, frame = match.groups() if match else ("", None)
            if frame and (len(frame)>9 or int(frame)>limits.max_frames):
                raise MedicalError("web.limit")
            number = int(frame) if frame else None
            payload = raw[begin:end]
            if (not payload or "content-encoding" in fields
                    or fields.get("content-transfer-encoding", "binary").lower() != "binary"):
                raise MedicalError("web.payload")
            storage, attrs = "", {}
            if purpose == "rendered" or re.search(r"/(?:rendered|thumbnail)/?$", path):
                category = "rendered"
            elif kind == "application/dicom":
                doc = read_dicom(SourceSet({"p":payload}, limits=limits), cancel=cancel)
                uid = doc.value(0x00080018, "")
                if not uid or instance and instance != uid or number:
                    raise MedicalError("web.identity")
                instance, storage = uid, doc.value(0x00080016, "")
                category = "instance"
                count += len(doc.elements)
                if count > limits.max_elements:
                    raise MedicalError("web.limit")
                for tag in allowed:
                    if not re.fullmatch("[0-9A-F]{8}", tag):
                        raise MedicalError("web.tag")
                    n = int(tag,16)
                    if n in doc.elements:
                        attrs[tag] = doc.value(n)
            elif purpose == "bulk":
                category = "bulk"
            elif kind == "application/octet-stream" or purpose == "frame":
                category = "frame" if number and instance else "bulk"
            elif kind.startswith(("image/", "video/")):
                category = "rendered"
            else:
                category = "bulk"
            if purpose and purpose != category:
                raise MedicalError("web.type")
            shown = dict(meta)
            shown.update({k:v[:2048] for k,v in fields.items() if k in _LABELS})
            key = replace(ref, key=f"{ref.key}/{i}", parser=service)
            sample = payload[:1024].hex(" ") if preview else ""
            items.append(DicomPart(key, service, category, instance, storage, number, http,
                                   span=(begin,end), headers=shown, tags=attrs, preview=sample,
                                   digest=sha256(payload).digest()))
    else:
        raise MedicalError("web.type")
    cancel.check()
    return tuple(items)


def web_payload(source, part, *, cancel=None):
    """按原响应字节位置提取已核对的本地 WADO 载荷，不跟随地址。"""
    if part.service != "WADO-RS" or not part.digest or not part.span:
        raise MedicalError("web.payload")
    start, end = part.span
    if end-start > source.limits.decoded_bytes:
        raise MedicalError("web.limit")
    blob = source.read(offset=start, length=end-start, cancel=cancel)
    if sha256(blob).digest() != part.digest:
        raise MedicalError("web.changed")
    return SourceSet({"p":blob}, limits=source.limits)


def web_frame(source, part, *, index=0, cancel=None, codecs=None):
    """从完整 DICOM 实例提取已验证的原帧。独立帧解码所需元信息由宿主负责。"""
    if part.kind != "instance":
        raise MedicalError("web.original")
    doc = read_dicom(web_payload(source, part, cancel=cancel), cancel=cancel)
    if doc.value(0x00080018) != part.instance:
        raise MedicalError("web.identity")
    return read_dicom_frame(doc, part.ref.token, index=index, revision=part.ref.revision,
                            cancel=cancel, codecs=codecs)
