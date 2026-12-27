# -*- coding: utf-8 -*-
"""只在宿主许可的同包资源内解析漫反射、透明度及颜色贴图。"""

from io import BytesIO
from math import isfinite

from .source import MedicalError, resource_key


def _local(name):
    name = name.strip().replace("\\", "/")
    if len(name) >= 2 and name[0] == name[-1] == '"':
        name = name[1:-1]
    while name.startswith("./"):
        name = name[2:]
    if any(ord(c) < 32 for c in name):
        raise MedicalError("resource_path")
    return resource_key(name)


def _readable(error, issue):
    if error.code == "resource_path":
        return "blocked"
    if error.code in ("missing_part", "unreadable", "truncated"):
        return issue
    raise error


def _image(source, name, room, cancel):
    """只探测允许的内存位图。禁止以扩展名启动其他格式的读取器。"""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImageReader, QImage
    if source.size(name) > min(128 << 20, source.limits.decoded_bytes):
        raise MedicalError("limit")
    raw = source.read(name, cancel=cancel)
    kind = next((fmt for tag, fmt in ((b"\x89PNG\r\n\x1a\n", b"png"), (b"\xff\xd8\xff", b"jpeg"),
                                         (b"BM", b"bmp")) if raw.startswith(tag)), None)
    if kind is None:
        return None
    buffer = QBuffer()
    buffer.setData(raw)
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer, kind)
    reader.setAutoDetectImageFormat(False)
    reader.setAutoTransform(False)
    w, h = reader.size().toTuple()
    if min(w, h) < 1:
        return None
    if max(w, h) > 16384 or w*h*4 > room:
        raise MedicalError("limit")
    image = reader.read()
    if image.isNull() or image.size().toTuple() != (w, h):
        return None
    cancel.check()
    image = image.convertToFormat(QImage.Format_RGBA8888)
    return w, h, bytes(image.constBits())


def _library(data, key, wanted, table, issues, cancel):
    material = None
    for i, raw in enumerate(BytesIO(data)):
        if i % 256 == 0:
            cancel.check()
        if len(raw) > 65536:
            raise MedicalError("limit")
        try:
            row = raw.split(b"#", 1)[0].decode("utf-8-sig" if not i else "utf-8").split()
        except UnicodeError:
            issues.add("encoding")
            material = None
            continue
        if not row:
            continue
        op, values = row[0], row[1:]
        entry = " ".join(values)
        if op == "newmtl":
            material = None
            if entry not in wanted:
                continue
            if entry in table:
                table[entry] = None
                issues.add("duplicate")
            else:
                material = table[entry] = {"base": key}
            continue
        if material is None:
            continue
        if op == "map_Kd":
            if not entry or entry.startswith("-") or len(entry) > 4096:
                issues.add("map_options")
                material["invalid"] = True
            else:
                material["file"] = entry
        elif op in ("Kd", "d", "Tr"):
            try:
                data = tuple(map(float, values))
                if len(data) != (3 if op == "Kd" else 1) or not all(0 <= x <= 1 for x in data):
                    raise ValueError
                if op == "Kd":
                    material["rgb"] = data
                else:
                    material["alpha"] = 1.-data[0] if op == "Tr" else data[0]
            except ValueError:
                issues.add("coefficient")
                material["invalid"] = True
        elif op.startswith("map_") or op in ("bump", "disp", "decal", "refl"):
            issues.add("extra_channels")


def resolve(source, name, mesh, cancel):
    """返回只读文档可保存的纯值，纹理在解析线程中按引用去重和限容。"""
    refs = mesh.materials
    libraries = refs.get("libraries", ())
    groups = refs.get("groups", ())
    if not libraries and not groups or mesh.faces is None:
        return dict(refs)
    if len(groups) > 4096 or len(libraries) > 64:
        raise MedicalError("limit")
    spans = [(0, "")] + list(groups) + [(len(mesh.faces), "")]
    ranges = []
    slots = {}
    for (start, label), (stop, _) in zip(spans, spans[1:]):
        if stop <= start:
            continue
        slot = slots.setdefault(label, len(slots))
        if ranges and ranges[-1][2] == slot:
            begin = ranges[-1][0]
            ranges[-1] = (begin, stop-begin, slot)
        else:
            ranges.append((start, stop-start, slot))
    if len(slots) > 256:
        raise MedicalError("limit")
    table, issues = {}, set()
    seen = set()
    capacity = min(16 << 20, source.limits.decoded_bytes)
    for lib in libraries:
        try:
            key = source.related(_local(lib), relative_to=name)
            if key in seen:
                continue
            seen.add(key)
            capacity -= source.size(key)
            if capacity < 0:
                raise MedicalError("limit")
            _library(source.read(key, cancel=cancel), key, slots, table, issues, cancel)
        except MedicalError as err:
            issues.add(_readable(err, "library"))
    room = source.limits.decoded_bytes - sum(x.nbytes for x in (
        mesh.vertices, mesh.faces, mesh.source_vertices, mesh.normals, mesh.colors, mesh.uv) if x is not None)
    maps, lookup, paints = [], {}, []
    for label in slots:
        cancel.check()
        mat = table.get(label)
        if not mat:
            if label:
                issues.add("material")
            paints.append((None, -1))
            continue
        rgba = (*mat.get("rgb", (1., 1., 1.)), mat.get("alpha", 1.))
        index = -1
        if "file" in mat and not mat.get("invalid"):
            try:
                local = _local(mat["file"])
                if mesh.uv is None:
                    issues.add("uv")
                else:
                    key = source.related(local, relative_to=mat["base"])
                    if key not in lookup:
                        image = _image(source, key, room, cancel)
                        if not image:
                            issues.add("texture")
                            lookup[key] = -1
                        else:
                            room -= len(image[2])
                            lookup[key] = len(maps)
                            maps.append(image)
                    index = lookup[key]
            except MedicalError as err:
                issues.add(_readable(err, "texture"))
        if mat.get("invalid") or "file" in mat and index < 0:
            rgba = None
        elif "file" not in mat and "rgb" not in mat and "alpha" not in mat:
            rgba = None
            issues.add("material")
        paints.append((rgba, index))
    appearance = (tuple(ranges), tuple(paints), tuple(maps)) if any(c for c, _ in paints) else None
    return dict(refs, appearance=appearance, issues=sorted(issues), resolved=True)

def validate(mesh, appearance):
    """无论由解析器还是调用者构造，上传前确认每段索引和每张位图的边界。"""
    try:
        ranges, paints, maps = appearance
        if (mesh.faces is None or not 1 <= len(ranges) <= 4097
                or not 1 <= len(paints) <= 256 or len(maps) > 256):
            raise ValueError
        address = 0
        for start, length, index in ranges:
            if (any(type(i) is not int for i in (start, length, index)) or not 0 <= index < len(paints)
                    or address != start or length < 1):
                raise ValueError
            address += length
        if address != len(mesh.faces):
            raise ValueError
        for rgba, index in paints:
            if type(index) is not int or not -1 <= index < len(maps):
                raise ValueError
            if rgba is not None and (len(rgba) != 4 or any(not isfinite(v) or not 0 <= v <= 1 for v in rgba)):
                raise ValueError
            if index >= 0 and (rgba is None or mesh.uv is None):
                raise ValueError
        for w, h, raw in maps:
            if (type(w) is not int or type(h) is not int or not isinstance(raw, bytes)
                    or min(w, h) < 1 or max(w, h) > 16384 or w*h*4 != len(raw)):
                raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise MedicalError("mesh.materials") from None
