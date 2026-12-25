# -*- coding: utf-8 -*-
"""仅查看获授权的采集摘要和预览，不允许原始采集用于空间量测。"""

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
from InstructionX_UIKit.medical import (
    AcquisitionInspection, inspect_acquisition, VendorFieldView, ImageViewport, VendorDocument,
    VendorField, Geometry, FrameRef,
)
source=SourceSet({"a":b"fixture"})
actions=("read","summary","view","preview")
seen=[]

class Summary(Adapter):
    def read(self, source, sel, cancel):
        seen.append(sel)
        assert sel["operation"]=="summary" and sel["fields"]==("one",)
        fields=VendorDocument(ref,identity,ref.mapping,
                              (VendorField("one","local",(1,4),"ixt",revealed=True),))
        # 故意传入不应放行的标定和可量测标志，检查预览会移除它们。
        preview=FrameRef(ref,np.arange(4096,dtype=np.uint16).reshape(64,64),
                         Geometry(np.eye(4),"test","unit","geo"),
                         dict(quantitative=True,verified_uses=("geometry","probe")),unit="u")
        return fields,preview if sel["preview"] else None


def grant(kind,reader=Summary,**kw):
    entry=Manifest(ref.parser,"2",kind,("edition",),"acquisition",actions,firmware=("r2",),
                   mapping=ref.mapping,proof="test",license_ref="synthetic",**kw)
    p=Probe(100,"edition",firmware="r2",namespace="test",device_model="m2")
    reg.install(entry,lambda *_:p,reader,approved=True,replace=True)
    return DeviceAccess(reg.open(source),entry,identity,token,actions,actions,actions)


def inspect(access,kind):
    return inspect_acquisition(access,ref,kind,fields=("one",),preview=True)


fields=VendorFieldView()
image=ImageViewport()
fields.preview_changed.connect(image.set_document)
expose(fields,810,442)
expose(image,744,441)
for kind in ("lab.mr.raw","lab.ct.views"):
    access=grant(kind)
    gen=fields.authorize(token,ref.mapping,allow_copy=True)
    result=inspect(access,kind)
    assert fields.set_inspection(result,generation=gen)
    settle()
    assert image.frame is result.preview and not result.issue
    assert image.frame.probe(2,3) is None and image.probe_at(image.image_to_view(2,3)) is None
    assert not image.frame.allows("geometry") and not image.frame.geometry.calibrated
    assert not image.frame.allows("statistics") and image.frame.unit==""
    assert fields.current_field.key=="one" and fields.copy_text(generation=gen)
    limited=inspect(replace(access,granted=["read","summary","view"]),kind)
    assert not seen[-1]["preview"] and limited.issue=="restricted"
    assert fields.set_inspection(limited,generation=gen) and fields._notice.isVisible()
    assert image.frame is None and fields.current_field is not None
    assert fields.set_inspection(result,generation=gen)
    fields.set_filter("ixt")
    count=len(seen)
    blocked=inspect(None,kind)
    assert blocked.issue=="restricted" and not blocked.summary and not blocked.preview
    assert inspect(replace(access,verified=["read","view"]),kind).issue=="unverified"
    assert len(seen)==count
    assert fields.set_inspection(blocked,generation=gen)
    assert not fields.set_inspection(result,generation=gen)
    assert image.frame is None and not fields.current_field and not fields._query.text()
    assert fields.copy_text(generation=gen)==""
    rejects(lambda:inspect(access,"lab.other"),"unsupported_version")
    reg.disable(ref.parser)
    rejects(lambda:inspect(access,kind),"revoked")
    rejects(lambda:inspect(grant(kind,max_decoded=128),kind),"limit")

class Extra(Summary):
    def read(self,*args):
        doc,preview=super().read(*args)
        return replace(doc,rows=doc.rows+(VendorField("other","x",()),)),preview

rejects(lambda:inspect(grant(kind,Extra),kind),"vendor.reference")
fields.set_texts({"vfUnavailable":"测试受限"})
fields.show_restriction("unsupported")
assert fields._info.text()=="测试受限"
dispose(fields)
dispose(image)
print("MR 与 CT 的授权摘要、只读预览、无授权零读取、撤销联动、未映射语法与越权字段通过")
