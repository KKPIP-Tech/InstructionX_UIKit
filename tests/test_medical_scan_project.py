# -*- coding: utf-8 -*-
"""独立适配器将模拟口扫项目交给现有网格视口。"""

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

from InstructionX_UIKit.medical import ScanMember, MeshView, read_mesh, read_scan_project

tri=b"v 0 0 0\nv 3 0 0\nv 0 4 0\nf 1 2 3\n"
data=b"SET2"+tri+tri
src=SourceSet({"doc":data})
space=dict(space="common",unit="mm",calibration="test",scale=2.)
pose=np.eye(4)
pose[0,3]=8.
a=ScanMember("A","doc",(4,4+len(tri)),registered=True,**space)
b=ScanMember("B","doc",(4+len(tri),len(data)),pose,registered=True,**space)
pose[0,3]=20
assert b.pose[0,3]==8.

class Reader(Adapter):
    def read(self, source, selection, cancel):
        x,y=selection["span"]
        wire=source.read(selection["resource"],offset=x,length=y-x,cancel=cancel)
        mesh=read_mesh(SourceSet({"triangle":wire}),token,format="obj",partition=selection["partition"],
                       **space,cancel=cancel)
        return replace(mesh,ref=ref)

class Wrong(Reader):
    def read(self,*args):
        return replace(super().read(*args),scale=1.)

def grant(reader=Reader,**kw):
    return device("mesh",reader,src,capabilities=["geometry"],**kw)

access=grant()
project=read_scan_project(access,ref,[a,b])
assert project.registered==("A","B") and np.array_equal(project.poses["B"],b.pose)
w=MeshView()
expose(w,850,526)
w.set_document(project.meshes,poses=project.poses,registered=project.registered)
settle()
assert w.can_measure_between("A","B")
p=w.pick(w.project("B",(1.,1.,0.)))
assert p and p["partition"]=="B" and np.allclose(p["world"],(10.,2.,0.),atol=1.e-4)
w.set_document(None)
assert not w.partitions()
dispose(w)
rejects(lambda:read_scan_project(access,ref,[a,a]),"mesh.partition")
rejects(lambda:read_scan_project(access,ref,[a,replace(b,space="other")]),"mesh.partition")
rejects(lambda:read_scan_project(access,ref,[replace(b,span=(1,len(data)+1))]),"truncated")
rejects(lambda:read_scan_project(access,ref,[replace(b,resource="other")]),"missing_part")
rejects(lambda:replace(a,resource="../part"),"resource_path")
rejects(lambda:replace(a,pose=np.diag([-1,1,1,1])),"mesh.transform")
rejects(lambda:read_scan_project(replace(access,granted=["read","decode","view"]),ref,[a]),"restricted")
rejects(lambda:read_scan_project(access,replace(ref,revision=4),[a]),"vendor.reference")
rejects(lambda:read_scan_project(grant(Wrong),ref,[a]),"vendor.reference")
rejects(lambda:read_scan_project(grant(cap=124),ref,[a,b]),"limit")
rejects(lambda:grant(firmware="new"),"unsupported_version")
print("口扫工程清单、配准、比例、空间拾取、撤回及错误资源与单位拦截通过")
