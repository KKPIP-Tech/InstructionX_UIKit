# -*- coding: utf-8 -*-
"""限定输出和分块时限的单成员解压。"""

import zlib

from .source import MedicalError


def inflate(source, name, cancel, *, gzip=False, offset=0, limit=None):
    limit = min(source.limits.decoded_bytes, limit) if limit is not None else source.limits.decoded_bytes
    dec = zlib.decompressobj(31 if gzip else 15)
    result = bytearray()
    size = source.size(name)
    try:
        while offset < size or dec.unconsumed_tail:
            cancel.check()
            chunk = dec.unconsumed_tail
            if not chunk:
                chunk = source.read(name, offset=offset, length=min(1 << 20, size-offset), cancel=cancel)
                offset += len(chunk)
            result.extend(dec.decompress(chunk, min((1 << 20), limit+1-len(result))))
            if len(result) > limit:
                raise MedicalError("limit")
            if dec.eof:
                if offset != size or dec.unused_data:
                    raise MedicalError("compressed.trailing")
                return result
    except zlib.error:
        raise MedicalError("compressed.invalid") from None
    raise MedicalError("truncated")
