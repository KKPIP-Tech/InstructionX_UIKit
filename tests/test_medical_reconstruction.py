# -*- coding: utf-8 -*-
"""只交付经过独立空间和强度参考验证的重建体。"""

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
import subprocess
from concurrent.futures import ThreadPoolExecutor
from subprocess import Popen, PIPE, DEVNULL
from threading import Event
from InstructionX_UIKit.medical import (
    Volume, Geometry, VoxelReference, ReconstructionReference, MprView, IsolatedReader,
    verify_reconstruction, read_reconstructed_volume,
)

ops=("read","view","volume","geometry","probe","statistics")
matrix=np.array([[.5,0,.25,10],[0,2,0,-4],[0,0,3,2],[0,0,0,1]])
geo=Geometry(matrix,"LPS","mm","matrix1")
shape=(5,6,7)
points=[VoxelReference((0,0,0),(10,-4,2),-2.),
        VoxelReference((6,5,4),(14,6,14),416.),
        VoxelReference((3,4,2),(12,4,8),228.)]
# 单独进程模拟 SDK 交付已重建体，宿主参考点未送入。
program="""
import struct,sys,time
r=sys.stdin.buffer
n,=struct.unpack('<Q',r.read(8))
flag=r.read(n)
if flag==b'slow':time.sleep(4)
raw=struct.pack("<210h",*range(210))
sys.stdout.buffer.write(struct.pack('<Q',len(raw))+raw)
"""
began=Event()
children=[]
def launch():
    proc=Popen([sys.executable,"-I","-S","-c",program],stdin=PIPE,stdout=PIPE,stderr=DEVNULL,
               creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    began.set()
    children.append(proc)
    return proc


def unpack(raw,sel,cap):
    assert not {"points","geometry","value","world"}.intersection(sel)
    assert len(raw)==420<=cap and sel["source_id"]==token.source_id
    meta=dict(source_key=sel["key"],acquisition=sel["kind"],plugin_version="2",
              reconstruction=sel["version"],purpose=sel["purpose"],quantitative=True,
              device=("test","m2","r2","edition"))
    return Volume(replace(ref,key="volume"),np.frombuffer(raw,"<i2").reshape(shape),geo,"u",meta,
                  slope=2,intercept=-2)

def grant(kind,*,data=b"ok",isolation=True,timeout=5000,adapter=None):
    m=Manifest(ref.parser,"2",kind,("edition",),"acquisition",ops,firmware=("r2",),
               mapping=ref.mapping,proof="test",license_ref="test",max_decoded=450,isolated=isolation)
    p=Probe(100,"edition",firmware="r2",namespace="test",device_model="m2")
    def isolated(manifest):
        if adapter:
            return adapter()
        return IsolatedReader(manifest,launch=launch,pack_request=lambda src,sel,c:src.read(cancel=c),
                              unpack_result=unpack,timeout_ms=timeout)
    reg.install(m,lambda *_:p,Adapter,isolation=isolated,approved=True,replace=True)
    return DeviceAccess(reg.open(SourceSet({"test":data})),m,identity,token,ops,ops,ops)


w=MprView()
expose(w,872,518)
with ThreadPoolExecutor(1) as pool:
    def read(access):
        return pool.submit(read_reconstructed_volume,access,expected).result(timeout=6)
    for kind in ("acquisition.mr","acquisition.ct"):
        expected=ReconstructionReference(ref,identity,kind,"recon3","preview",shape,geo,"u",
                                         points,1.e-6,1.e-6)
        access=grant(kind)
        rejects(lambda:read_reconstructed_volume(access,expected),"worker_required")
        volume=read(access)
        w.set_document(volume)
        settle()
        for pt in points:
            assert w.sample_at(pt.world)==pt.value
        w.clear()
        assert w.volume is None and w.sample_at(points[1].world) is None
        def bad(v,code="vendor.reference"):
            rejects(lambda:verify_reconstruction(access,expected,v),code)
        for wrong in (dict(reconstruction="recon2"),dict(device=["a","m2","r2","edition"]),
                      dict(purpose="unknown"),dict(source_key="other"),dict(preview=True),dict(raw=True),
                      dict(lossy=True),dict(quantitative=False),dict(plugin_version="1")):
            bad(replace(volume,dimensions={**volume.dimensions,**wrong}))
        bad(replace(volume,ref=replace(ref,key="other",revision=5)))
        bad(replace(volume,geometry=replace(geo,space="RAS")),"volume.geometry")
        err=matrix.copy()
        err[0,0]+=5.e-7
        bad(replace(volume,geometry=replace(geo,affine=err)),"volume.geometry")
        bad(replace(volume,slope=1.),"vendor.voxel")
        rejects(lambda:replace(expected,points=()),"vendor.reference")
        rejects(lambda:replace(expected,points=[replace(points[1],world=(1,2,3))]),"vendor.voxel")
        rejects(lambda:read(replace(access,granted=["read","view"])),"restricted")
        rejects(lambda:read(grant(kind,isolation=False)),"isolation_required")
        rejects(lambda:read(grant(kind,adapter=Adapter)),"isolation_required")
    rejects(lambda:read(grant(kind,data=b"slow",timeout=120)),"timeout")
    slow=grant(kind,data=b"slow")
    began.clear()
    task=pool.submit(read_reconstructed_volume,slow,expected)
    assert began.wait(2)
    reg.disable(ref.parser)
    rejects(lambda:task.result(timeout=3),"revoked")
    assert read(grant(kind)).voxels.shape==shape
assert children and all(p.poll() is not None and p.stdout.closed and p.stdin.closed for p in children)
dispose(w)
print("隔离 SDK 替身 MR 与 CT 重建体、八角、体素、三平面取值、拒绝错版、超时与重装通过")
