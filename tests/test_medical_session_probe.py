# -*- coding: utf-8 -*-
"""适配器来源、版次、取消与插件撤销隔离。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from concurrent.futures import ThreadPoolExecutor
from threading import Event

from InstructionX_UIKit.medical import (
    CancelToken, Adapter, Limits, Manifest, MedicalError, Probe, Registry, SourceSet,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

entered, run, released = Event(), Event(), Event()


class Late:
    def close(self):
        released.set()


class Device(Adapter):
    def read(self, source, selection, cancel):
        if selection=="hold":
            entered.set()
            assert run.wait(3)
            return Late()
        cancel.check()
        return source.read(cancel=cancel)


catalog = Registry(limits=Limits(decoded_bytes=63))
entry = Manifest("local.reader","1","opaque",("23","24"),"encoded",("read",),
                 firmware=("4","5"),proof="standin",license_ref="fixture",max_decoded=96)
def probe(*_):
    return Probe(100,"24",firmware="5",namespace="fixture",device_model="m2")


catalog.install(entry,probe,Device,approved=True)
source=SourceSet({"doc":b"abc"},limits=Limits(decoded_bytes=120))
with catalog.open(source) as session, ThreadPoolExecutor(1) as pool:
    assert session.source is source and session.decoded_limit==63 and session.probe==probe()
    try:
        session.source=SourceSet({"doc":b"other"})
    except AttributeError:
        pass
    else:
        raise AssertionError("来源被替换")
    c=CancelToken()
    future=session.read_async(pool,"hold",cancel=c)
    assert entered.wait(2)
    c.cancel()
    run.set()
    rejects(future.result,"cancelled")
    assert released.is_set()
    rejects(lambda:session.read(cancel=c),"cancelled")
    assert session.read()==b"abc"
    rejects(lambda:session.read(cancel=CancelToken(0)),"timeout")
    catalog.disable(entry.plugin_id)
    rejects(session.read,"revoked")
rejects(lambda:Probe(100,23),"probe")
assert Probe(1,"v",required=["u"]).required==("u",)
print("插件实际识别版次、来源固定、单次取消、迟到结果回收与恢复通过")
