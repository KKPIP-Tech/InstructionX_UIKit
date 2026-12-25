# -*- coding: utf-8 -*-
"""电极键、接触质量、输入寿命与用户选取。"""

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


from math import sin, cos, pi
from threading import Thread
from InstructionX_UIKit.medical import ElectrodeMap, Electrode, SourceToken, DocumentRef, DisplayEvent, MedicalError

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

now = [1000000000]
token = SourceToken("layout", 1)
w = ElectrodeMap(clock=lambda: now[0])
coords = (("Fp1", -.26, .80), ("Fp2", .26, .80),
          ("F7", -.68, .49), ("F3", -.39, .44), ("Fz", 0., .44), ("F4", .39, .44), ("F8", .68, .49),
          ("T7", -.84, 0.), ("C3", -.43, 0.), ("Cz", 0., 0.), ("C4", .43, 0.), ("T8", .84, 0.),
          ("P7", -.68, -.49), ("P3", -.39, -.44), ("Pz", 0., -.44), ("P4", .39, -.44), ("P8", .68, -.49),
          ("O1", -.26, -.8), ("O2", .26, -.8))
items = [Electrode(name, name, x, y) for name, x, y in coords]


def event(key, rev=0, **data):
    return DisplayEvent(DocumentRef(token, key, rev), data, now[0], now[0]+2000000000)


readings = [event(e.key, value=18.7, unit="kΩ", contact="poor" if e.key == "F4" else "good")
            for e in items if e.key != "P7"]
w.set_document(token, items, readings, selected="F4", subtitle="EEG", source="REF", caption="场景测试")
expose(w, 920, 524)
assert not w.render_info()["failure"]
print(w.render_info())
assert w.status()["contact"] == "poor" and w.contact_counts() == {"good":17,"poor":1,"unknown":1}
assert w.status("P7")["value"] is None
clicks = []
w.electrode_selected.connect(clicks.append)
QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, w._centers["Fp1"].toPoint())
assert clicks[-1]["key"] == "Fp1"
w.set_zoom(3)
w.select_electrode("F4", locate=True)
settle()
assert (w._area.center()-w._centers["F4"]).manhattanLength() < .1
QTest.keyClick(w, Qt.Key_Home)
QTest.keyClick(w, Qt.Key_Right)
assert w.selected == "F8" and w.zoom == 1
assert not w.apply_event(event("I", value=0, contact="poor"))
assert w.apply_event(event("F4", 1, value=0))
assert w.status("F4")["value"] == 0 and w.status("F4")["unit"] == ""
assert w.status("F4")["contact"] == "unknown"
assert w.apply_event(event("Cz", 2, value=40, unit="kΩ"))
assert w.status("Cz")["contact"] == "unknown"
rejects(lambda: w.apply_event(event("Cz", 3, contact="inferred")), "electrode.contact")
rejects(lambda: w.set_document(token, items+items), "electrode.key")
assert w.status("Cz")["ref"].revision == 2
w.set_display("impedance")
w.set_contact_visible(False)
w.freeze()
w.disconnect_source("F4")
now[0] += 2000000000
w._readings.check()
assert w.status("F4")["input"] == "offline" and w.status("F4")["value"] == 0
assert w.status("Cz")["input"] == "expired"
w.follow_latest()
assert w.status("F4")["value"] is None and w.status("Cz")["contact"] == "expired"
assert w.apply_event(event("F4", 2, value=2)) and w.status("Cz")["state"] == "expired"
old = w.bind_source()
items = [Electrode(str(i), str(i), .8*cos(i*pi/64), .8*sin(i*pi/64)) for i in range(128)]
token = SourceToken("layout", 2)
w.set_document(token, items)
assert not old(event("F4", 99, value=7))
send = w.bind_source()
def work():
    for i in range(32):
        for e in items:
            assert send(event(e.key, i, value=i, contact="good"))


thread = Thread(target=work)
thread.start()
thread.join()
settle()
assert len(w._centers) == 128 and all(w.status(e.key)["value"] == 31 for e in items)
assert w.status()["skipped"] == 128*31
w.hide()
assert not w._readings.timer.isActive()
now[0] += 3000000000
w.show()
settle()
assert w.contact_counts() == {"expired":128}
w.clear()
settle()
assert not send(event("1", 32)) and not w._centers and w.status() is None
dispose(w)
print("电极坐标、原始零值、独立失联及过期、冻结、键盘与 128 路连续更新通过")
