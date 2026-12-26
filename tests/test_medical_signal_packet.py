# -*- coding: utf-8 -*-
"""用独立数据验证波形包的异构字段、质量、原始定位和现有视口。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()


from dataclasses import replace
import numpy as np

from InstructionX_UIKit.medical import (
    DeviceAccess, Adapter, Limits, Manifest, Probe, SourceSet, SourceToken, DocumentRef,
    MedicalError, Registry, VendorIdentity, CancelToken,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token=SourceToken("source",12)
identity=VendorIdentity("test","m2","r2","edition")
ref=DocumentRef(token,"entry",3,"local.reader","map2")
reg=Registry()
def device(model, reader, source, *, capabilities=(), cap=1<<20, firmware="r2"):
    allowed=("read","decode","view")+tuple(capabilities)
    entry=Manifest(ref.parser,"2",model+".test",("edition",),model,allowed,
                   mapping=ref.mapping,proof="synthetic",license_ref="test",max_decoded=cap,
                   firmware=("r2",))
    probe=Probe(100,"edition",namespace="test",device_model="m2",firmware=firmware)
    reg.install(entry,lambda *_:probe,reader,approved=True,replace=True)
    return DeviceAccess(reg.open(source),entry,identity,token,allowed,allowed,allowed)
from struct import pack, unpack
from InstructionX_UIKit.medical import Channel, SampleField, PacketLayout, read_signal_packet, WaveformView


class Reader(Adapter):
    def read(self, source, selection, cancel):
        assert selection["operation"]=="signals"
        return source.read(offset=2,cancel=cancel)


expected=(10,-20,30,40)
a=b"A2"+b"".join(pack("<hhB",x//2+7,x,6 if i==3 else 0) for i,x in enumerate(expected))
b=b"B2"+b"".join(pack(">Bhi",6 if i==3 else 0,x*2,x*4-5) for i,x in enumerate(expected))
left=PacketLayout(5,(
    SampleField(Channel("a","u",2,7),0,"<i2"),
    SampleField(Channel("b","u",1),2,"<i2",4,"<u1")),250,ref.mapping)
right=PacketLayout(7,(
    SampleField(Channel("a","u",.25,-5),3,">i4"),
    SampleField(Channel("b","u",.5),1,">i2",0,">u1")),250,ref.mapping)

def grant(raw,**kw):
    return device("signals",Reader,SourceSet({"file":raw}),capabilities=("probe",),**kw)

def read(access,layout=left,**kw):
    return read_signal_packet(access,ref,layout,count=4,first_seq=95,first_ns=101,segment="s",**kw)

w=WaveformView()
expose(w,822,432)
for raw,layout in ((a,left),(b,right)):
    pkt=read(grant(raw),layout)
    w.set_document(pkt.block)
    settle()
    assert pkt.ref==ref
    for i,value in enumerate(expected):
        stamp=101+i*4000000
        sample=w.sample_at("a",stamp)
        assert (sample.time_ns,sample.sequence,sample.value,sample.revision)==(stamp,95+i,value,3)
        start,end=pkt.location("a",sample.sequence)
        assert int.from_bytes(raw[2+start:2+end],"little" if raw==a else "big",signed=True)==sample.raw
        other=w.sample_at("b",stamp)
        if i==3:
            assert other.value is None and other.quality==6
        else:
            assert other.value==value
    rejects(lambda:pkt.location("a",99),"vendor.sample")
w.clear()
dispose(w)
rejects(lambda:read(grant(a[:-1])),"vendor.packet_size")
rejects(lambda:read(grant(a,cap=19)),"limit")
rejects(lambda:read(grant(a),replace(left,mapping="old")),"vendor.sample")
rejects(lambda:read(grant(a),cancel=CancelToken(0)),"timeout")
rejects(lambda:read(replace(grant(a),verified=("read","decode","view"))),"unverified")
rejects(lambda:replace(right,stride=6),"vendor.sample")
rejects(lambda:replace(left,fields=[left.fields[0],replace(left.fields[1],offset=1)]),"vendor.sample")
rejects(lambda:replace(left.fields[0],dtype="=i4"),"vendor.sample")
mixed=PacketLayout(16,(SampleField(Channel("x"),0,"<u8"),SampleField(Channel("y"),8,"<f8")),1,ref.mapping)
rejects(lambda:read(grant(a),mixed),"vendor.precision")
print("两个波形包的端序、增益、通道顺序与原始字节不同，同一波形视口的时基、质量和物理值一致")
