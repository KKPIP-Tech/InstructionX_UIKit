# -*- coding: utf-8 -*-
"""仅将受限 ZIP 的相对条目作为内存资源。无临时解包、网络或执行入口。"""

from dataclasses import replace
from io import BytesIO
from stat import S_IFMT, S_IFREG
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
from zlib import error as ZlibError

from .source import CancelToken, MedicalError, SourceSet, resource_key


def media_sources(source, *, name=None, cancel=None, max_ratio=256):
    """展开单层 ZIP 并按预算校验。交给 dicom_index 时复用包内目录和缺件报告。"""
    if not isinstance(source, SourceSet) or type(max_ratio) is not int or max_ratio < 1:
        raise MedicalError("media.options")
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    limits = source.limits
    raw = source.read(name, cancel=cancel)
    files, size, seen = {}, 0, set()
    try:
        with ZipFile(BytesIO(raw)) as archive:
            if len(archive.filelist) > limits.max_files:
                raise MedicalError("limit")
            for info in archive.infolist():
                cancel.check()
                original = info.orig_filename
                key = resource_key(original[:-1] if info.is_dir() else original)
                if key.count("/") >= limits.max_depth or key.casefold() in seen:
                    raise MedicalError("media.path")
                seen.add(key.casefold())
                if info.is_dir():
                    continue
                if (info.flag_bits & 1 or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                        or S_IFMT(info.external_attr >> 16) not in (0, S_IFREG)):
                    raise MedicalError("media.member")
                size += info.file_size
                if (size > limits.decoded_bytes or info.file_size > max_ratio*info.compress_size):
                    raise MedicalError("limit")
                value = bytearray()
                with archive.open(info) as file:
                    while chunk := file.read(1 << 18):
                        cancel.check()
                        value.extend(chunk)
                        if len(value) > info.file_size:
                            raise MedicalError("limit")
                if len(value) != info.file_size:
                    raise MedicalError("truncated")
                files[key] = bytes(value)
    except MedicalError:
        raise
    except (BadZipFile, OSError, RuntimeError, ValueError, EOFError, ZlibError):
        raise MedicalError("media.archive") from None
    if not files:
        raise MedicalError("media.empty")
    if sum(key.rsplit("/", 1)[-1].upper() == "DICOMDIR" for key in files) > 1:
        raise MedicalError("media.ambiguous")
    cancel.check()
    return SourceSet(files, limits=replace(limits, max_bytes=limits.decoded_bytes))
