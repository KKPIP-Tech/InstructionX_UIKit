# -*- coding: utf-8 -*-
"""三十二片位联动、原始空间距离、页码、牙位和区域。"""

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
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, read_dicom, read_dicom_frame,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

def element(tag, vr, data, *, implicit=False):
    if vr in ("US", "SS", "UL") and type(data) is int:
        data = pack({"US": "<H", "SS": "<h", "UL": "<I"}[vr], data)
    if isinstance(data, str):
        data = data.encode()
    if len(data) % 2:
        data += b"\x00" if vr in ("UI", "OB") else b" "
    prefix = pack("<HH", tag >> 16, tag & 65535)
    if implicit:
        return prefix+pack("<I", len(data))+data
    size = (b"\0\0"+pack("<I", len(data)) if vr in ("SQ", "OW", "OB", "OV", "UN", "UT")
            else pack("<H", len(data)))
    return prefix+vr.encode()+size+data


def item(data):
    return pack("<HHI", 0xfffe, 0xe000, len(data)) + data


def part10(body, syntax="1.2.840.10008.1.2.1"):
    return bytes(128)+b"DICM"+element(0x00020010, "UI", syntax)+body




token = SourceToken("seg", 1)


from InstructionX_UIKit.medical import read_projection, projection_info


def projection(suffix=".3", modality="IO", *, n=0, implicit=False, calibration="FIDUCIAL",
               detector=".14\\.14", patient=".2\\.1", intent="FOR PRESENTATION", lossy=False):
    def e(tag, vr, v):
        return element(tag, vr, v, implicit=implicit)
    uid = "1.2.840.10008.5.1.4.1.1.1"+suffix
    data = e(0x00080016, "UI", uid)+e(0x00080018, "UI", f"1.2.99.{n}")+e(0x00080060, "CS", modality)
    if intent:
        data += e(0x00080068, "CS", intent)
    if detector:
        data += e(0x00181164, "DS", detector)
    if patient:
        data += e(0x00280030, "DS", patient)
    if calibration:
        data += e(0x00280A02, "CS", calibration)
    if lossy:
        data += e(0x00282110, "CS", "01")
    data += e(0x00200020, "CS", "L\\F")+e(0x00200062, "CS", "R")
    data += e(0x00280002, "US", 1)+e(0x00280004, "CS", "MONOCHROME2")
    data += e(0x00280010, "US", 128)+e(0x00280011, "US", 152)
    for offset, value in enumerate((16, 12, 11, 0)):
        data += e(0x00280100+offset, "US", value)
    y, x = np.indices((128, 152))
    data += e(0x7FE00010, "OW", ((2*x+4*y+n*3)%700).astype("<u2").tobytes())
    syntax = "1.2.840.10008.1.2"+("" if implicit else ".1")
    return read_dicom(SourceSet({"file": part10(data, syntax)}))

from InstructionX_UIKit.medical import DentalFilmGrid, DentalFilm, FrameRef
from InstructionX_UIKit.i18n import set_language
from tools.audit_components import audit_widget

frames = [read_projection(projection(n=i, calibration="GEOMETRY" if i%2 == 0 else ""), token)
          for i in range(32)]
items = [DentalFilm(str(i+1), f, ("14", "16") if i == 0 else ("32",),
                    arch="upper" if i%8<4 else "lower", side="left" if i%4>1 else "right",
                    patient_plane=True, regions=((28, 24, 71, 56),)) for i, f in enumerate(frames)]
v = DentalFilmGrid()
v.set_document(items)
expose(v, 933, 520)

from dataclasses import replace
assert not audit_widget(v, "DentalFilmGrid")
assert v.page_count == 4 and len(v._visible()) == 8 and len(v._planes) == 9
events, swaps, measurements, selected = [], [], [], []
v.measurement_changed.connect(measurements.append)
v.slot_activated.connect(events.append)
v.slots_changed.connect(swaps.append)
v.region_selected.connect(selected.append)
assert v.select_tooth("16")
v.set_orientation(90, True)
v.set_zoom(1.1)
assert all(z == 1.1 for z in v._zooms.values())
assert v.state()["tooth"] == "16" and v.current.frame is frames[0]
assert v.measure((20, 10), (40, 10))["value"] == 2.
assert v.measure((20, 10), (20, 30))["value"] == 4.
u = v.image_to_view(60, 50)
assert (v.view_to_image(u)-QPointF(60., 50.)).manhattanLength() < 1.e-6
QTest.mousePress(v, Qt.LeftButton, pos=u.toPoint())
QTest.mouseRelease(v, Qt.LeftButton, pos=v.image_to_view(80, 50).toPoint())
assert measurements and measurements[-1]["unit"] == "mm" and abs(measurements[-1]["value"]-2.) < .15
v.set_tool("region")
QTest.mouseClick(v, Qt.LeftButton, pos=u.toPoint())
assert selected[-1]["region"] == 0
a, b = [v.slot_rect(k).center().toPoint() for k in ("1", "4")]
QTest.mousePress(v, Qt.LeftButton, pos=a)
QTest.mouseMove(v, b)
settle()
QTest.mouseRelease(v, Qt.LeftButton, pos=b)
assert swaps and swaps[-1]["refs"] == (frames[3].ref, frames[0].ref)
assert v.current.mirror and v.current.key == "4" and v.current.frame is frames[0] and v.state()["tooth"] == "16"
QTest.mouseClick(v, Qt.LeftButton, pos=a)
assert events[-1]["key"] == "1" and events[-1]["ref"] == frames[3].ref
assert v.measure((20, 10), (40, 10))["unit"] == "px"
assert v.measure((20, 10), (40, 10))["value"] == 20.
assert replace(items[0], patient_plane=False).distance((0, 0), (0, 1)) == (1., "px", "")
v.set_linked(False)
v.set_zoom(2.)
assert v._zooms["4"] == 1.1
for i in range(4):
    v.set_page(i)
    settle(40)
    assert v.current.key == str(8*i+1)
v.set_layout(2)
assert v.page_count == 8 and v.state()["page"] == 6
v.set_read_only(True)
assert not v.swap("5", "6")
v.resize(383, 490)
set_language("en", root=v)
theme.set_mode("dark")
settle(60)
assert not v.render_info()["failure"] and not audit_widget(v, "DentalFilmGrid")
QTest.keyClick(v, Qt.Key_PageUp)
assert v.current.key == "21"
assert not v.select_tooth("17")
assert v.select_tooth("16") and v.current.key == "4"
v.set_document([items[0], replace(items[1], mode="panoramic")])
assert v.set_mode("panoramic") and v.current.frame is frames[1] and v.page_count == 1
rejects(lambda: v.set_document([items[0], items[0]]), "film.entries")
rejects(lambda: v.measure((-1, -1), (2, 2)), "film.point")
rejects(lambda: DentalFilm("X", replace(frames[0], dimensions={"intent":"FOR PROCESSING"})), "film.frame")
rejects(lambda: DentalFilm("X", replace(frames[0], dimensions={"detector_spacing":(1, 0)})), "film.spacing")
rejects(lambda: DentalFilm("X", frames[0], regions=((151, 3, 3, 10),)), "film.regions")
v.set_document([DentalFilm("empty", None)])
settle()
assert not v.current.frame and not v._planes and not v.render_info()["resident_bytes"]
v.clear()
settle()
assert not v.current and not v._films and not v._images and not v.render_info()["failure"]
if app.platformName() not in ("offscreen", "minimal", "minimalegl"):
    assert v.backend == "rhi"
dispose(v)
print("通过：三十二片位、翻页、镜像牙位、拖换、标尺、联动、选区和换源", app.platformName())
