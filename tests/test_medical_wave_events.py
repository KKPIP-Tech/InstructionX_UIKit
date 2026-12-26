# -*- coding: utf-8 -*-
"""注记必须停留在原始通道和时间轴。"""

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


from struct import pack
import numpy as np
from InstructionX_UIKit.medical import (
    SourceSet, SourceToken, SignalBlock, SignalWindow, SignalEvent, MedicalError,
    read_wfdb, wfdb_annotations, WaveformView, EcgView, SignalCaliperLayer,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token=SourceToken("WF",4)
raw = np.zeros((1500,2), dtype="<i2")
raw[175,:] = 100,200
raw[200,:] = 200,400
atr = pack("<5H",1024+175,62<<10|1,61<<10|255,60<<10|3,63<<10|3)+b"raw\x00"
atr += pack("<3H", 2048+25, 62<<10|1, 0)
doc = read_wfdb(SourceSet({"a.hea":b"a 2 250 1500\na.dat 16 200/mV 16 0 0 300 0 I\na.dat 16 200/mV 16 0 0 600 0 II",
                          "a.dat":raw.tobytes(),"a.atr":atr}),token,annotations="a.atr",labels={1:"R",2:"S"})
assert doc.events == ((700000000,"R"),(800000000,"S"))
a,b = doc.annotations
assert (a.channel, a.sequence, a.subtype, a.number, a.auxiliary)==("II",175,-1,3,b"raw")
assert b.channel=="II" and b.subtype==0 and b.number==3 and not b.auxiliary
out = wfdb_annotations(pack("<5H",1025,62<<10|1,1025,1026,0),250,channels=("I","II"))
assert all(x.channel=="II" for x in out)
resolution = b"## time resolution: 1000"
special = pack("<HH",22<<10,63<<10|len(resolution))+resolution+pack("<HH", 1024+500,0)
assert wfdb_annotations(special,250)[0].time_ns==500000000
rejects(lambda: wfdb_annotations(atr,250,channels=("I",)), "wfdb.channel")
rejects(lambda: wfdb_annotations(atr,250,max_events=1), "limit")
rejects(lambda: wfdb_annotations(atr[:-8],250), "truncated")
rejects(lambda: wfdb_annotations(pack("<HH",62<<10,0),250), "wfdb.annotation")

for widget in (WaveformView,EcgView):
    w=widget()
    found=[]
    w.event_selected.connect(found.append)
    w.set_window(2.)
    w.set_document(doc)
    expose(w,1000,564)
    assert not w.render_info()["failure"]
    if widget is EcgView:
        assert not w._event_hits
        assert w.seek_event(0)
        settle()
    assert len(w._event_hits)==2 and all(c=="II" for _,_,c in w._event_hits)
    rect,idx,key=w._event_hits[-1]
    QTest.mouseClick(w,Qt.LeftButton,pos=rect.center().toPoint())
    assert found[-1]["index"]==idx and found[-1]["sample"].channel.key=="II"
    w.seek(3_000_000_000)
    settle()
    assert not w._event_hits
    assert w.seek_event(0)
    settle()
    assert found[-1]["sample"].sequence == 175 and found[-1]["sample"].value==1.
    assert found[-1]["event"] is a
    assert w.sample_at("I", a.time_ns).value==.5
    assert not w.seek_event(-1)
    if widget is WaveformView:
        w.set_channels(["I"])
        settle()
        assert not w._event_hits
        w.set_channels([])
        layer = SignalCaliperLayer(w)
        settle()
        assert all(c=="II" for _,_,c in w._event_hits)
    w.set_document(SignalWindow(doc.blocks,annotations=(SignalEvent(7*10**9,"A","I"),)))
    assert w.seek_event(0) and found[-1]["sample"] is None
    w.clear()
    settle()
    assert not w._event_hits and not w.seek_event(0)
    dispose(w)
print("通过 WFDB 事件原始时基、通道、辅助字段、双视口选择、定位与换源",app.platformName())
