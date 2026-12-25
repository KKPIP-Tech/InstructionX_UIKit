# -*- coding: utf-8 -*-
"""EDF 记录分段、时钟、量程与跨段测量。"""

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


import numpy as np
from InstructionX_UIKit.medical import (
    SourceSet, SourceToken, CancelToken, Limits, MedicalError, read_edf,
    edf_header, WaveformView, SignalCaliperLayer,
)
from InstructionX_UIKit.medical._signals import traces

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token = SourceToken("edf",9)


def file(kind="EDF+C", times=(0,1,2,3), *, declared=None, mark=True, label="B", unit="uV"):
    def field(x, n):
        data = str(x).encode()
        assert len(data) <= n
        return data.ljust(n)
    n=3 if kind else 2
    header = b"0       "+b"X".ljust(80)*2+b"01.01.1200.00.00"
    header += field(256*(n+1),8) + field(kind,44)+field(declared if declared is not None else len(times),8)
    header += field(1,8)+field(n,4)
    rows=[("A","","mV",-2,6,-200,200,"",250,""),
          (label,"",unit,12,-8,0,400,"",100,""),
          ("EDF Annotations","","",-1,1,-32768,32767,"",60,"")][:n]
    for seq, size in zip(zip(*rows),(16,80,8,8,8,8,8,80,8,32)):
        header += b"".join(field(v,size) for v in seq)
    data = bytearray(header)
    for i, t in enumerate(times):
        a=np.zeros(250,"<i2")
        a[0],a[-1]=-200,200
        b=np.zeros(100,"<i2")
        b[-1]=400
        data+=a.tobytes()+b.tobytes()
        if kind:
            raw=f"+{t}\x14\x14\x00".encode()
            if mark and (i==2 or t==3):
                raw += f"+{t}\x150.5\x14起点\x14E\x14\x00".encode()
            data+=raw.ljust(120,b"\x00")
    return bytes(data)


def read(data, **kwargs):
    return read_edf(SourceSet({"f":data}),token,**kwargs)


for name in ("", "EDF+C","EDF+D"):
    w=read(file(name, declared=-1))
    ts=traces(w)
    assert len(w.blocks)==2 and w.extent==(0,4*10**9)
    assert ts["A"].sample_at(2*10**9).sequence==500
    assert ts["B"].sample_at(2*10**9).sequence==200
    assert ts["A"].sample(0).value==-2 and ts["A"].sample(249).value==6
    assert ts["B"].sample(0).value==12 and ts["B"].sample(99).value==-8
    assert ts["B"].continuous(0,399)
    if name:
        assert w.events[:2]==((2*10**9,"起点"),(2*10**9,"E"))
        assert w.annotations[0].duration_ns==500000000
    else:
        assert not w.events
gapped = read(file("EDF+D",(0,3)))
assert gapped.gaps==((10**9,3*10**9,"gap"),)
assert gapped.events[0]==(3*10**9,"起点")
assert gapped.blocks[2].time_ns(250)==3*10**9
assert read(file(times=(.125,1.125))).start_ns==125000000
assert read(file(unit="")).blocks[1].channels[0].scale is None
assert read(file(label="A"), keys=("x","y")).blocks[1].channels[0].key=="y"
rejects(lambda:read(file(label="A")), "edf.channels")
rejects(lambda:read(file(times=(0,3))), "edf.clock")
rejects(lambda:read(file("EDF+D",(0,.5))), "edf.clock")
rejects(lambda:read(file().replace(b"+1\x14",b"++\x14",1)), "edf.time")
rejects(lambda:read(file().replace(b"+1\x14\x14",b"+1a\x14",1)), "edf.tal")
rejects(lambda:read(file()[:-1]),"truncated")
rejects(lambda:read(file()+b"\x00"),"edf.trailing")
rejects(lambda:read(file().replace(b"EDF Annotations",b"EDF Annotations".lower())), "edf.annotations")
rejects(lambda:read(file().replace(b"\xe8\xb5\xb7", b"\xff\xff\xff")), "edf.utf8")
rejects(lambda:read_edf(SourceSet({"f":file()},limits=Limits(decoded_bytes=1500)),token), "limit")
cancel=CancelToken()
cancel.cancel()
rejects(lambda: read(file(),cancel=cancel), "cancelled")

view=WaveformView()
view.set_window(4)
view.set_document(gapped)
layer=SignalCaliperLayer(view,channel="A",channels=("A","B"))
layer.set_mode("dual")
layer.set_cursor("A", "A",125)
layer.set_cursor("B", "A",375)
expose(view)
r=layer.interval()
assert r["reason"]=="acrossGap" and r["gap_ns"]==2*10**9 and r["delta_value"] is None
assert view.sample_at("A",2*10**9) is None and not view.render_info()["failure"]
assert view._event_hits
dispose(view)
print("通过 EDF 和 EDF+ 异频、正负标定、同刻注记、2 秒缺口和卡尺",app.platformName())
