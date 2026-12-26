# -*- coding: utf-8 -*-
"""验证牙位图与本地牙位来源隔离。"""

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
from tempfile import TemporaryDirectory
from demo.manual.examples import lessons
from InstructionX_UIKit.medical import DocumentRef, SourceToken, MedicalError, Odontogram
from InstructionX_UIKit.medical._teeth import STATES, FDI

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("grid", 1), "teeth")
w = Odontogram()
w.set_texts({"toothGrid": "可见牙位", "toothNear":"近中侧"})
w.set_document(ref, ["A", "B", "8", "10", "O", "P", "20"], system="Universal")
events = []
w.teeth_selected.connect(events.append)
expose(w, 1032, 540)
expected = "raster" if app.platformName() in ("offscreen", "minimal") else "canvas"
assert w.backend == expected, w.render_info()
assert w.accessibleName() == "可见牙位"
assert len(w._cells) == 32
w.set_view(marquee=True)
settle()
first = w._cells["55"].center().toPoint()
second = w._cells["54"].center().toPoint()
QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, first)
QTest.mouseMove(w, second+QPointF(0, 12).toPoint())
QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, second)
settle()
assert [k["code"] for k in events[-1]["teeth"]] == ["A", "B"]
assert w.selection()["active"] == "54"
mid = w._areas["focus"]["O"].boundingRect().center().toPoint()
QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, mid)
settle()
assert w.selection()["teeth"][1]["surfaces"] == ("O",)
assert "Universal B" in w.accessibleDescription()
saved = w.selection()
w.set_view(mirrored=True, numbering="source", roots=False)
settle()
assert w.selection() == saved and w._cells["55"].x() > w._cells["54"].x()
QTest.keyClick(w, Qt.Key_4)
settle()
assert set(w.selection()["teeth"][1]["surfaces"]) == {"O", "M"}
w.set_view(dentition="primary")
settle()
assert len(w._cells) == 20 and w.selection()["active"] == "54"
w.set_read_only(True)
saved = w.selection()
QTest.keyClick(w, Qt.Key_4)
QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, w._cells["51"].center().toPoint())
assert w.selection() == saved
w.set_read_only(False)
assert not w.update_teeth(ref, ["11"])
assert not w.update_teeth(replace(ref, token=SourceToken("new", 2)), ["11"])
w.set_view(dentition="mixed", roots=True, mirrored=False)
items = [dict(code=c, state=STATES[i%8]) for i, c in enumerate(FDI)]
assert w.update_teeth(replace(ref, revision=2), items)
assert not w.selection()["teeth"] and not ("Universal B" in w.accessibleDescription())
settle()
assert len(w._cells) == 52
rejects(lambda: w.set_selection({"17":["O"]}), "teeth.unavailable")
rejects(lambda: w.set_document(ref, ["12", "12"]), "teeth.duplicate")
rejects(lambda: w.set_document(ref, [dict(code="12", role="none.invalid")]), "teeth.color")
assert len(w._data) == 52
w.set_document(ref, [dict(code="14", areas={"O":"danger"}), "17", "26"])
w.set_selection({"14":["O"]})
theme.set_mode("dark")
for width in (900, 620, 396, 344):
    w.resize(width, 420)
    settle(90)
    assert w.backend == expected
    assert all(r.width() > 0 and r.right() <= w.width() for r, _ in w._buttons.values())
    assert not w.grab().isNull()
assert "second" in w._buttons
w.set_document(None)
settle()
assert not w._data and not w._areas and not w._selected
dispose(w)
lesson = lessons()["medical_odontogram"]
ns = {"__name__":"manual"}
exec(lesson.source(runnable=True), ns)
with TemporaryDirectory() as root:
    example = ns["medical_odontogram"](root=root)
    expose(example)
    assert not example.view.chart.reference
    dispose(example)
from tests.medical_dental import dental_archive
from time import monotonic, sleep
with dental_archive(ns) as (root, _):
    example = ns["medical_odontogram"](root=root)
    expose(example)
    until = monotonic()+15
    while example.task and monotonic() < until:
        sleep(.012)
        settle(15)
    rows = example.view.entries
    assert len(rows) == 1000, example.status.text()
    assert any(any(k[0] in "5678" for k in row[-1]) for row in rows)
    example.view.next_mixed.click()
    selected = rows[example.view.index.value()-1][3]
    assert any(k[0] in "5678" for k in selected) and any(k[0] in "1234" for k in selected)
    assert example.view.chart.reference and example.view.chart.reference.key == rows[example.view.index.value()-1][0]
    print("牙位表有效记录", sum(bool(row[-1]) for row in rows))
    dispose(example)
print("通过 牙位、五面、框选、镜像、键盘、窄屏、只读、失效回调、独立手册", expected)
