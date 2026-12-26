# -*- coding: utf-8 -*-
"""授权仪器消息接入字段视口和既有结果表。"""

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
                   dictionary="D1",mapping=ref.mapping,proof="synthetic",license_ref="test",max_decoded=cap,
                   firmware=("r2",))
    probe=Probe(100,"edition",namespace="test",device_model="m2",firmware=firmware)
    reg.install(entry,lambda *_:probe,reader,approved=True,replace=True)
    return DeviceAccess(reg.open(source),entry,identity,token,allowed,allowed,allowed)
from InstructionX_UIKit.medical import (
    InstrumentValue, MedicalError, VendorRule, VendorDictionary, read_instrument_results,
    VendorFieldView, ResultTableModel,
)

dic=VendorDictionary(identity,"D1",[
    VendorRule("x","X","in","out",scale="2"),
    VendorRule("y","Y","in","neg",scale="-1"),
    VendorRule("z","Z","s"),
    VendorRule("word","W",codes={"t":"text"}),
])
cases=[
    ("x"," < 1,25","in","valid"), ("y","≥2","in","valid"),
    ("z",">0.4","s","valid"), ("word","t","","valid"),
    ("x","9","bad","valid"),("x","4","in","invalid"),
    ("new","8","in","valid"),("x","~1","in","valid"),("x","0,0","in","valid"),
]
buf=bytearray()
samples={}
for i,(code,raw,unit,quality) in enumerate(cases):
    k=str(i)
    buf.extend((k+"|"+code+"|").encode())
    start=len(buf)
    buf.extend(raw.encode())
    samples[k]=InstrumentValue(k,code,(start,len(buf)),raw,unit,"H","done",quality)
    buf.extend(("|"+unit+"|H\r").encode())
source=SourceSet({"message":bytes(buf)})


class Message(Adapter):
    def read(self,source,selection,cancel):
        assert selection["dictionary"]=="D1" and selection["operation"]=="fields"
        return ref,tuple(samples[k] for k in selection["keys"])


access=device("instrument.results",Message,source,capabilities=("fields",))
keys=tuple(samples)
def read(keys=keys,access=access,dictionary=dic):
    return read_instrument_results(access,ref,dictionary,keys=keys,decimal=",")


doc=read()
assert [e.values["value"] for e in doc.events]==["<2.50","≤-2",">0.4","text","","","","","0.0"]
assert [e.quality for e in doc.events][4:8]==["invalid","invalid","unknown","invalid"]
model=ResultTableModel()
model.set_columns([("value","读数"),("flag","标志"),("unit","单位")])
model.set_document(token,doc.events)
assert model.index(0,0).data()=="<2.50" and model.index(0,1).data()=="H" and model.index(1,2).data()=="neg"
assert model.index(4,1).data()==model.index(4,2).data()==""
view=VendorFieldView()
generation=view.authorize(token,"D1")
expose(view,920,480)
assert view.set_document(doc.fields,generation=generation,selected="0")
settle()
assert doc.fields.rows[0].raw==" < 1,25" and doc.fields.rows[0].value=="<2.50"
assert doc.fields.rows[4].kind=="conflict"
assert doc.events[0].ref.fields==(ref.key,"D1",samples["0"].span)
view.revoke()
assert not view.set_document(doc.fields,generation=generation)
dispose(view)
assert read(["2"]).fields.rows[0].raw==">0.4"
rejects(lambda:read(["0","0"]),"vendor.value")
rejects(lambda:read(dictionary=replace(dic,revision="D0")),"vendor.dictionary")
rejects(lambda:read(access=replace(access,granted=["read","view"])),"restricted")
samples["0"]=replace(samples["0"],raw="1,25")
rejects(read,"vendor.reference")
rejects(lambda:read(access=device("instrument.results",Message,source,capabilities=("fields",),cap=2),
                    keys=["1"]),"limit")
print("仪器消息比较符、负比例、质量、原文字节、字典、行授权、字段视口与结果表通过")
