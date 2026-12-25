# -*- coding: utf-8 -*-
"""受控资源限制和重组顺序。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from tempfile import TemporaryDirectory
from InstructionX_UIKit.medical import SourceSet, Limits, CancelToken, MedicalError, PacketBuffer


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def main():
    source = SourceSet({"a/item": b"123", "a/body": b"456"}, limits=Limits(probe_bytes=1))
    assert source.prefix() == b"1" and source.read(source.related("body")) == b"456"
    rejects(lambda: source.read(offset=3, length=1), "truncated")
    for bad in ("..", "../a", "/q", "file://data", "A:\\q", "http://unknown"):
        rejects(lambda: source.related(bad), "resource_path")
    rejects(lambda: source.related("missing"), "missing_part")
    rejects(lambda: SourceSet({"a": b"1234"}, limits=Limits(max_bytes=2)), "limit")
    rejects(lambda: Limits().product(1 << 30, 20), "limit")
    stop = CancelToken()
    stop.cancel()
    rejects(lambda: source.read(cancel=stop), "cancelled")
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "a").write_bytes(b"abc")
        (base / "b").write_bytes(b"123")
        local = SourceSet.local(base / "a")
        assert local.read(local.related("b")) == b"123"
        assert len(SourceSet.local(base).names) == 2
    payload = bytes((3, 1, 7, 4, 2, 6, 8))
    for n in range(1, 8):
        buf = PacketBuffer(lambda b: b[0], capacity=8)
        buf.reset(1)
        packets = []
        for pos in range(0, len(payload), n):
            packets.extend(buf.push(payload[pos:pos+n], epoch=1))
        buf.finish()
        assert packets == [payload[:3], payload[3:]]
    buf.reset(2, first=31)
    assert not buf.push(payload[1:3], epoch=2, sequence=0, modulus=32)
    assert buf.push(payload[:1], epoch=2, sequence=31, modulus=32) == (payload[:3],)
    assert not buf.push(payload[:1], epoch=2, sequence=31, modulus=32)
    rejects(lambda: buf.push(payload, epoch=1), "stale")
    assert not buf.push(payload[3:4], epoch=2)
    rejects(buf.finish, "truncated")
    rejects(lambda: buf.push(bytes(9), epoch=2), "limit")
    print("[通过] 授权目录、截断、取消、限额、乱序、字节分片、回绕与切源")


if __name__ == "__main__":
    main()
