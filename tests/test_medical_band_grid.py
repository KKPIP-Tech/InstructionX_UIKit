# -*- coding: utf-8 -*-
"""标尺多列布局、动态换列、稳定键和完整读数。"""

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
from InstructionX_UIKit import medical as m

token = m.SourceToken("bands", 1)
intervals = (m.ReferenceInterval("x", "0.1", "0.3", "u", True, False),
             m.ReferenceInterval("y", "0.5", None, "u", None, None))
rows = [m.BandRow(m.DocumentRef(token, str(i)), f"原值 {i}", "0.30", "u", intervals, "0.30",
                  "提示", (0, 1)) for i in range(200)]
rows[0] = replace(rows[0], marker=None, raw="")
rows[1] = replace(rows[1], intervals=())
rows[2] = replace(rows[2], unit="other")
rows[3] = replace(rows[3], marker="3", raw="3")
rows[10] = replace(rows[10], raw="1"*100)
w = m.ReferenceBand()
w.set_document(rows)
assert w._columns == 1
for invalid in (None, 0, True, 2.3, -1):
    try:
        w.set_columns(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError(invalid)
w.set_columns(10)
w.set_heading("标尺")
hits = []
w.marker_activated.connect(hits.append)
expose(w, 2560, 1440)
assert w._count() == 10 and len(w._hits) == len(rows), len(w._hits)
assert all(w.rect().contains(r.toRect()) and r.height() >= 68 for r in w._hits.values())
assert w._hits["199"].right() == w.width() and not w.render_info()["failure"]
assert [w.location(str(i))["state"] for i in range(3)] == ["no_marker", "no_intervals", "unit_conflict"]
assert w.location("10")["raw"] == "1"*100
for i in (0, 8, 54, 121, 199, 63):
    QTest.mouseClick(w, Qt.LeftButton, pos=w._hits[str(i)].center().toPoint())
    assert hits[-1]["key"] == str(i)
for key, expected in ((Qt.Key_Down, 73), (Qt.Key_Left, 72), (Qt.Key_Up, 62),
                      (Qt.Key_Right, 63), (Qt.Key_Home, 0), (Qt.Key_End, 199)):
    QTest.keyClick(w, key)
    assert hits[-1]["key"] == str(expected)
w.resize(790, 412)
settle()
assert w._count() == 3 and "199" in w._hits
assert len(w._hits) < len(rows) and w._current == "199"
w.select_marker("0")
settle()
assert w._scroll == 0 and w._hits["0"].right() == w._hits["1"].left()
w.set_columns(2)
settle()
assert w._count() == 2 and w._current == "0"
theme.set_mode("dark")
settle()
w.resize(360, 412)
settle()
assert w._count() == 1 and "0" in w._hits
w.select_marker("199")
settle()
assert w._hits["199"].height() >= 105 and w._current == "199"
w.set_columns()
w.resize(850, 430)
settle()
assert w._count() == 1 and not w.render_info()["failure"]
w.clear()
assert not w._hits and w._current is None
dispose(w)
print("通过 二百条同时可见、缺失与冲突、鼠标和方向键、窄屏重排与双主题")
