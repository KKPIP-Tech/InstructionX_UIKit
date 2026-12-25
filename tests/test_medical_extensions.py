# -*- coding: utf-8 -*-
"""扩展协议的兼容、撤销和独立消费者验证。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import struct
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from InstructionX_UIKit.medical import (
    Adapter, Manifest, Probe, Registry, SourceSet, Encoded, MedicalError, Mesh, DocumentRef,
    SignalBlock, Channel, SourceToken,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def make_manifest(name="one", **kwargs):
    return replace(Manifest(name, "1", "stream", ("1",), "signals", ("read", "write"),
                            proof="test", license_ref="test"), **kwargs)


def match(data, hints):
    return Probe(100, "1")


def read_signal(block):
    return [block.channels[0].physical(int(v)) for v in block.raw[:, 0]]


class First(Adapter):
    def read(self, source, selection, cancel):
        return SignalBlock(SourceToken("k", 1), (Channel("a", "uV", 1),),
                           struct.unpack("<4h", source.read()), 50)

    def encode(self, document, profile):
        return Encoded(struct.pack("<4h", *map(int, read_signal(document))))


class Second(Adapter):
    def read(self, source, selection, cancel):
        return SignalBlock(SourceToken("k", 1), (Channel("a", "uV", 2),),
                           struct.unpack(">4h", source.read())[::-1], 50)


class Surface(Adapter):
    def read(self, source, selection, cancel):
        return Mesh(DocumentRef(SourceToken("m", 1), "face"), [struct.unpack("<3h", source.read())])


def main():
    registry = Registry()
    m = make_manifest()
    assert "api_major" in Manifest.json_schema()["properties"]
    rejects(lambda: Manifest.from_dict({"extra": 1}), "manifest")
    rejects(lambda: make_manifest(probe_limit=False), "manifest")
    rejects(lambda: registry.install(m, match, First), "restricted")
    for opt, expected in (({"api_major": 2}, "incompatible"), ({"api_minor": 1}, "incompatible"),
                          ({"required": ["other"]}, "incompatible"), ({"proof": ""}, "restricted"),
                          ({"isolated": True}, "isolation_required"), ({"example_only": True}, "restricted")):
        rejects(lambda: registry.install(replace(m, **opt), match, First, approved=True), expected)
    registry.install(m, match, First, approved=True)
    source = SourceSet({"raw": struct.pack("<4h", *range(2, 10, 2))})
    one = registry.open(source)
    document = one.read()
    assert read_signal(document) == [2, 4, 6, 8]
    assert struct.unpack("<4h", one.encode(document, "1").payload) == (2, 4, 6, 8)
    second = make_manifest("two", capabilities=("read",))
    registry.install(second, match, Second, approved=True)
    rejects(lambda: registry.open(source), "ambiguous")
    with registry.open(SourceSet({"raw": struct.pack(">4h", *range(4, 0, -1))}), choose="two") as two:
        assert read_signal(two.read()) == read_signal(document)
        rejects(lambda: two.encode(document, "1"), "unsupported")
    registry.install(m, match, First, approved=True, replace=True)
    rejects(one.read, "revoked")
    with registry.open(source, choose="one") as new:
        assert read_signal(new.read()) == read_signal(document)
    registry.install(make_manifest("mesh", model="geometry"), match, Surface, approved=True)
    with registry.open(SourceSet({"raw": bytes(6)}), choose="mesh") as mesh:
        assert not mesh.read().unit
    registry.disable("one")
    registry.disable("two")
    registry.disable("mesh")
    registry.install(m, lambda *_: Probe(1, "2"), First, approved=True)
    rejects(lambda: registry.open(source), "unsupported_version")
    assert registry.view_for(m) is None
    registry.bind_view(m.model, 2, read_signal)
    assert registry.view_for(m) is None
    registry.bind_view(m.model, 1, read_signal)
    assert registry.view_for(m)(document) == read_signal(document)
    assert registry.capabilities(m, granted=["read"], valid=["read"], verified=[], backend=[]) == {
        "read": "unverified", "write": "restricted"}
    run, stop = Event(), Event()

    class Slow(First):
        def read(self, *args):
            run.set()
            assert stop.wait(3)
            return super().read(*args)

    registry.install(m, match, Slow, approved=True, replace=True)
    with ThreadPoolExecutor(1) as pool:
        task = registry.open(source)
        pending = task.read_async(pool)
        assert run.wait(3)
        registry.disable("one")
        stop.set()
        rejects(pending.result, "revoked")
        task.close()
    print("[通过] 两种波形、网格、独立写出、歧义、授权、工厂和在途撤销")


if __name__ == "__main__":
    main()
