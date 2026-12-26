# -*- coding: utf-8 -*-
"""医学组合场景的真实窗口功能检查，未经外部呈现对齐，不作帧率证据。"""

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
from time import monotonic_ns
from threading import Event
import argparse
import json
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QGridLayout, QWidget, QScrollArea
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.components import Slider, DataGrid
from InstructionX_UIKit.medical.ecg import LEADS
from InstructionX_UIKit.medical._render.view import ink
from medical_soak import rss


parser = argparse.ArgumentParser()
parser.add_argument("--full",action="store_true")
parser.add_argument("--case",choices=("all","M1","M2","M3","M4","M5","M6","live"),default="all")
opt = parser.parse_args()
token = m.SourceToken("mixed",2)
geo = m.Geometry(np.eye(4),"LPS","mm","affine")


def record(key,**data):
    print(json.dumps(dict(case=key,rss=rss(),clock_ns=monotonic_ns(),**data)),flush=True)


def volume(size):
    return m.Volume(m.DocumentRef(token,"stack"),np.broadcast_to(
        np.arange(size,dtype=np.int16)[:,None,None],(size,)*3),geo)


def verify(name,*views):
    states = [w.render_info() for w in views]
    for w,info in zip(views,states):
        assert not info.get("failure"),(name,info)
        if app.platformName() not in ("offscreen","minimal"):
            assert w.backend in ("canvas","rhi"),info
        assert not w.grab().isNull()
    record(name,render=states)


def result_grid(host,count):
    model = m.ResultTableModel(host)
    model.set_columns([("name","项目"),("value","值"),("unit","单位")])
    model.set_document(token,(m.DisplayEvent(m.DocumentRef(token,str(i)),dict(
        name="N"+str(i),value=str(i),unit="u")) for i in range(count)))
    grid = DataGrid(parent=host)
    grid.set_model(model)
    grid.delegate = m.ResultCellDelegate(grid)
    return grid,model


def m1():
    n = 512 if opt.full else 48
    w = QWidget()
    body = QGridLayout(w)
    mpr = m.MprView(w)
    cross = m.CrosshairLayer(mpr)
    ray = m.VolumeView(w)
    body.addWidget(mpr,0,0)
    body.addWidget(ray,0,1)
    v = volume(n)
    mpr.set_document(v)
    ray.set_document(v)
    expose(w,1328,654)
    for z in (1,n//2,n-1,12):
        mpr.set_position((n//2,n//2,z),space="index")
        ray.set_camera(angles=(z/3,2,5))
        settle(45)
        assert mpr.sample_at()==z and ray.volume is v and cross is not None
    verify("M1",mpr,ray)
    record("M1-volume",dimension=n,bytes=v.voxels.nbytes)
    dispose(w)


def surface(key,n):
    x,y = np.meshgrid(np.linspace(0,1,2*n+1),np.linspace(0,1,n+1))
    uv = np.c_[x.ravel(),y.ravel()].astype("f4")
    z = .05*np.sin(x*9)*np.cos(y*7)
    points = np.c_[x.ravel()+key,y.ravel(),z.ravel()]
    idx = np.arange(x.size,dtype="u4").reshape(x.shape)[:-1,:-1].ravel()
    width = x.shape[1]
    faces = np.vstack([np.c_[idx,idx+1,idx+width],np.c_[idx+1,idx+width+1,idx+width]])
    return m.Mesh(m.DocumentRef(token,str(key)),points,faces,partition=str(key),uv=uv)


def m2():
    n = 500 if opt.full else 18
    side = 4096 if opt.full else 128
    mesh = m.MeshView()
    layer = m.SurfaceMeasureLayer(mesh,mode="point")
    pieces = [surface(k,n) for k in (0,1)]
    mesh.set_document(pieces,registered=("0","1"))
    for i in (0,1):
        tex=QImage(side,side,QImage.Format_RGBA8888)
        tex.fill(ink("medical.teal" if i else "medical.amber"))
        mesh.set_texture(str(i),tex)
    del tex
    expose(mesh,974,536)
    for j in range(200):
        layer.add("point",[dict(partition=str(j%2),face=j*11953%len(pieces[0].faces),barycentric=(.4,.3,.3))])
    assert len(layer.annotations())==200
    for angle in (10,-10,0):
        mesh.set_camera(angles=(angle,3,5))
        settle(40)
    verify("M2",mesh)
    record("M2-content",faces=sum(len(p.faces) for p in pieces),textures=[side,side],anchors=len(layer.annotations()))
    dispose(mesh)


def m3():
    w = QWidget()
    layout = QGridLayout(w)
    views = [m.EcgView(w),m.WaveformView(w)]
    count = 10000
    for i,view in enumerate(views):
        channels = tuple(m.Channel(k,"mV",.01) for k in (LEADS if i==0 else [f"C{j}" for j in range(16)]))
        raw = (np.arange(count*len(channels),dtype=np.int32).reshape(count,-1)%201).astype(np.int16)
        flags = np.zeros_like(raw)
        flags[3500:3820,8]=1
        flags[6600:6920,1]=1
        view.set_document(m.SignalBlock(token,channels,raw,1000,quality=flags))
        view.set_window(10)
        layout.addWidget(view,0,i)
    ecg=views[0]
    ruler=m.SignalCaliperLayer(ecg,channel="II")
    expose(w,1452,672)
    for name,start in (("II",6600),("V3",3500)):
        ruler.set_cursor("A",name,start-1)
        ruler.set_cursor("B",name,start+321)
        assert ruler.interval()["reason"]=="acrossGap"
        ecg.set_gain(5 if name=="II" else 10)
        settle()
    verify("M3",*views)
    dispose(w)


def m4():
    w=QWidget()
    layout=QGridLayout(w)
    table,model=result_grid(w,100000)
    layout.addWidget(table,0,0)
    scroll=QScrollArea(w)
    scroll.setWidgetResizable(True)
    box=QWidget(scroll)
    grid=QGridLayout(box)
    scroll.setWidget(box)
    layout.addWidget(scroll,0,1)
    tiles=[]
    for i in range(128):
        tile=m.BedTile(box) if i%2 else m.CallTile(box)
        values = (dict(room="R",label=str(i),occupancy=dict(text="in",tone="teal")) if i%2 else
                  dict(location="S",call=dict(text="in",tone="primary"),talk=dict(text="open")))
        item=m.DisplayEvent(m.DocumentRef(token,str(i),1),values)
        tile.set_document(item)
        grid.addWidget(tile,i//3,i%3)
        tiles.append((tile,item))
    expose(w,1398,700)
    for i,(tile,event) in enumerate(tiles):
        updated = dict(device="Q") if i%2 else dict(talk=dict(text="end"))
        assert tile.apply_event(m.DisplayEvent(replace(event.ref,revision=2),updated,full=False))
        assert not tile.apply_event(m.DisplayEvent(replace(event.ref,revision=4),updated,full=False))
        if i%2:
            assert tile.displayed_state()["last_known"]
        else:
            assert tile.displayed_state()["call"]=="in" and tile.displayed_state()["talk"]=="end"
        assert tile.apply_event(replace(event,ref=replace(event.ref,revision=4)))
        assert model.apply_event(m.DisplayEvent(m.DocumentRef(token,str(i),1),dict(value="u"),full=False))
    for i in (1,7000,99000,99999,42):
        table.setCurrentIndex(model.index_for(str(i),"value"))
        scroll.verticalScrollBar().setValue(int(scroll.verticalScrollBar().maximum()*i/99999))
        settle(25)
        assert table.currentIndex().data()==("u" if i<128 else str(i))
    assert model.rowCount()==100000
    record("M4",rows=model.rowCount(),tiles=len(tiles))
    dispose(w)


def m5():
    host=QWidget()
    body=QGridLayout(host)
    ortho,ray,image=m.MprView(host),m.VolumeView(host),m.ImageViewport(host)
    locator=m.CrosshairLayer(ortho)
    marks=m.AnnotationLayer(image)
    ecg=m.EcgView(host)
    caliper=m.SignalCaliperLayer(ecg,channel="II")
    table,model=result_grid(host,100000 if opt.full else 1500)
    slider=Slider(parent=host)
    for i,child in enumerate((ortho,ray,image,ecg,table,slider)):
        body.addWidget(child,i//3,i%3)
    n=512 if opt.full else 48
    v=volume(n)
    ortho.set_document(v)
    ray.set_document(v)
    image.set_document([m.FrameRef(m.DocumentRef(token,str(i)),v.voxels[i],geo) for i in range(32)])
    channels=tuple(m.Channel(k,"mV",.005) for k in LEADS)
    values=np.arange(120000,dtype=np.int32).reshape(-1,12)%249
    ecg.set_document(m.SignalBlock(token,channels,values,1000))
    ecg.set_window(10)
    caliper.set_cursor("A","II",260)
    caliper.set_cursor("B","II",650)
    slider.setRange(0,31)
    expose(host,1480,776)
    for i in (1,10,17,2):
        slider.setValue(i)
        ortho.set_position((4,5,i),space="index")
        ray.set_camera(angles=(i,15,-7))
        image.set_frame_index(i)
        key=marks.add("line",[(2,2),(2,2+i)])
        assert model.apply_event(m.DisplayEvent(m.DocumentRef(token,str(i),1),dict(value=str(i+2)),full=False))
        table.setCurrentIndex(model.index_for(str(i),"value"))
        ecg.set_gain(5 if i<12 else 10)
        caliper.set_cursor("A","II",260+i)
        settle(44)
        assert slider.value()==i==table.currentIndex().row() and table.currentIndex().data()==str(i+2)
        assert marks.measurement(key)["value"]==ortho.sample_at()==i==image.frame.pixels[0,0]
        assert ray.camera()["angles"][0]==i and locator is not None
        verify("M5",ortho,ray,image,ecg)
    dispose(host)


def m6():
    from concurrent.futures import ThreadPoolExecutor
    from struct import pack_into
    from tempfile import TemporaryDirectory
    from InstructionX_UIKit.medical._source import SourceGate
    host=QWidget()
    layout=QGridLayout(host)
    image=m.ImageViewport(host)
    slider=Slider(parent=host)
    slider.setRange(0,99)
    layout.addWidget(image,0,0)
    layout.addWidget(slider,1,0)
    expose(host,980,546)
    n=512 if opt.full else 96
    gate=SourceGate()
    delivered,discarded=[],[]
    with TemporaryDirectory() as d, ThreadPoolExecutor(2) as pool:
        header=bytearray(352)
        pack_into("<i",header,0,348)
        pack_into("<8h",header,40,3,n,n,n,1,1,1,1)
        pack_into("<2h",header,70,4,16)
        pack_into("<8f",header,76,1,1,1,1,0,0,0,0)
        pack_into("<f",header,108,352)
        pack_into("<B",header,123,2)
        pack_into("<h",header,252,1)
        pack_into("<4s",header,344,b"n+1\0")
        path=Path(d)/"cold.nii"
        with path.open("wb") as out:
            out.write(header)
            for i in range(n):
                out.write(np.full((n,n),i,dtype="<i2").tobytes())
        src=m.SourceSet.local(path)
        first=gate.bind("old")
        outdated=m.CancelToken()
        entered,release=Event(),Event()

        def slow():
            old=m.open_nifti(src,first,key="a",cancel=outdated)
            frame=old.frame(1,cancel=outdated)
            entered.set()
            assert release.wait(6)
            return frame

        old=pool.submit(slow)
        assert entered.wait(5)
        now=gate.bind("new")
        outdated.cancel()
        release.set()
        rejected=old.result(timeout=5)
        assert not gate.deliver(first,rejected,delivered.append,discarded.append)
        assert discarded==[rejected] and not delivered
        cancelled=pool.submit(m.read_nifti,src,first,cancel=outdated)
        try:
            cancelled.result(timeout=3)
        except m.MedicalError as exc:
            assert exc.code=="cancelled"
        else:
            raise AssertionError("旧工作未取消")
        start=monotonic_ns()
        def initial():
            return m.open_nifti(src,now,key="b").frame(n//2)
        preview=pool.submit(initial)
        whole=pool.submit(m.read_nifti,src,now,key="b")
        slider.setValue(21)
        app.processEvents()
        interactive=monotonic_ns()-start
        deadline=start+30_000_000_000
        while not preview.done() and monotonic_ns()<deadline:
            settle(4)
        assert gate.deliver(now,preview.result(timeout=5),image.set_document,discarded.append)
        settle(20)
        installed=monotonic_ns()-start
        assert image.frame.ref.token==now and image.frame.pixels[0,0]==n//2
        while not whole.done() and monotonic_ns()<deadline:
            slider.setValue((slider.value()+1)%100)
            settle(4)
        v=whole.result(timeout=5)
        assert v.ref.token==now and v.voxels[-1,-1,-1]==n-1
        record("M6",first_interaction_ns=interactive,first_installed_ns=installed,
               whole_accepted_ns=monotonic_ns()-start,bytes=v.voxels.nbytes,discarded=len(discarded))
        verify("M6-frame",image)
        gate.close()
    dispose(host)

def live():
    host=QWidget()
    body=QGridLayout(host)
    clock=[1_000_000_000]
    image=m.ImageViewport(host)
    nav=m.FrameNavigator(host)
    electrode=m.ElectrodeMap(host,clock=lambda:clock[0])
    metric=m.MetricTile(host,clock=lambda:clock[0])
    marks=m.AnnotationLayer(image)
    for i,widget in enumerate((image,electrode,nav,metric)):
        body.addWidget(widget,i//2,i%2)
    def event(k,rev,**kwargs):
        return m.DisplayEvent(m.DocumentRef(token,k,rev),kwargs,clock[0],clock[0]+1_000_000_000)
    def point(i):
        return m.FramePoint(m.DocumentRef(token,str(i)),i,(i-1)*40_000_000,40_000_000)
    def frame(p):
        return m.FrameRef(p.ref,np.full((128,128),p.number,dtype=np.uint16),geo,timestamp_ns=p.timestamp_ns)
    def draw(req):
        image.set_document(frame(req["point"]))
        assert nav.present_frame(req["ticket"],image.frame.ref)
    nav.frame_requested.connect(draw)
    electrode.set_document(token,[m.Electrode("x","X",0.,0.)],
                           [event("x",1,value=0,unit="u",contact="good")])
    metric.set_source(token,"metric")
    assert metric.apply_event(event("metric",1,value=0,unit="u"))
    nav.set_document([point(1)],live=True,capacity=12)
    expose(host,1300,746)
    assert image.frame and image.frame.pixels[0,0]==1
    key=marks.add("line",[(3,5),(10,5)])
    nav.freeze()
    for i in range(2,11):
        if i!=5:
            assert nav.append_frames([point(i)])
        settle(40)
    assert marks.measurement(key)["value"]==7 and nav.state()["newest"].number==10
    nav.seek(5)
    assert nav.state()["cursor"]==5 and nav.state()["displayed"].number==1
    nav.follow_latest()
    assert not marks.measurement(key) and image.frame.pixels[0,0]==10
    assert electrode.status("x")["value"]==0 and metric.status()["value"]==0
    clock[0]+=1_100_000_000
    settle(100)
    for widget in (metric,electrode):
        widget._readings.check()
    assert metric.status()["state"]=="expired" and electrode.status("x")["state"]=="expired"
    assert electrode.apply_event(event("x",2,value=0,contact="good"))
    assert metric.apply_event(event("metric",2,value=1,unit="u"))
    assert metric.status()["value"]==1
    verify("L03-L05",image,nav,electrode)
    dispose(host)


for key,run in {"M1":m1,"M2":m2,"M3":m3,"M4":m4,"M5":m5,"M6":m6,"live":live}.items():
    if opt.case in ("all",key):
        run()
        record(key+"-done")
