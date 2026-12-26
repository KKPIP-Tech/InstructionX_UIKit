# -*- coding: utf-8 -*-
"""原始样本卡尺、跨路缺测、错源拦截和独立结构化回读。"""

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

import json
import numpy as np
from InstructionX_UIKit.medical import (
    WaveformView, EcgView, SignalCaliperLayer, SourceToken, Channel, SignalBlock,
    MedicalError, decode_annotations, encode_annotations,
)
def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



cols = (Channel("I", "mV", .005), Channel("II", "mV", .005), Channel("T", "K", 1.))
raw = np.zeros((500, 3), np.int16)
raw[50, 1], raw[175, 1] = -100, 100
q = np.zeros_like(raw)
q[250:290, 1] = 1
token = SourceToken("test", 7)
block = SignalBlock(token, cols, raw, 500, quality=q, segment="a")
for cls in (WaveformView, EcgView):
    w = cls()
    w.set_window(1)
    w.set_document(block)
    layer = SignalCaliperLayer(w, channel="II")
    expose(w, 1000, 562)
    layer.set_cursor("A", "II", 50)
    layer.set_cursor("B", "II", 175)
    result = layer.interval()
    assert result["delta_ns"] == 250000000 and result["delta_value"] == 1.
    assert result["unit"] == "mV"
    saved = layer.export_json()
    decoded = json.loads(saved)
    anchor = decoded["items"][0]["anchors"][0]
    assert anchor["channel"] == "II" and anchor["sequence"] == 50 and anchor["stamp"] == 100000000
    assert encode_annotations(decode_annotations(saved)) == saved
    layer.set_cursor("A", "II", 235)
    layer.set_cursor("B", "II", 320)
    result = layer.interval()
    assert result["reason"] == "acrossGap" and result["gap_ns"] == 80000000
    assert result["delta_value"] is result["delta_ns"] is None
    layer.set_cursor("B", "II", 240)
    assert layer.undo() and layer.interval()["gap_ns"] == 80000000
    layer.import_json(saved)
    assert layer.export_json() == saved
    layer.set_cursor("B", "T", 175)
    assert layer.interval()["delta_value"] is None and layer.interval()["delta_ns"] == 250000000
    layer.set_cursor("B", "II", 175)
    QTest.keyClick(w, Qt.Key_A)
    QTest.keyClick(w, Qt.Key_Right, Qt.ShiftModifier)
    assert layer.interval()["a"].sequence == 60
    QTest.keyClick(w, Qt.Key_Left)
    assert layer.interval()["a"].sequence == 59
    settle()
    lane = w._plots[1]
    QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, QPointF(lane.x(200000000), lane.zero).toPoint())
    assert abs(layer.interval()["a"].sequence-100) <= 1
    assert not w.render_info()["failure"]
    layer.set_mode("single")
    assert layer.interval()["b"] is None
    layer.set_mode("dual")
    old = json.loads(saved)
    old["schema"] = 3
    rejects(lambda: layer.import_json(json.dumps(old).encode()), "annotation.version")
    old = json.loads(saved)
    old["items"][0]["anchors"][0]["unit"] = "V"
    rejects(lambda: layer.import_json(json.dumps(old).encode()), "annotation.anchor")
    w.set_document(SignalBlock(token, cols, raw, 500, quality=q, segment="b"))
    rejects(lambda: layer.import_json(saved), "annotation.anchor")
    w.set_document(SignalBlock(SourceToken("test", 8), cols, raw, 500))
    rejects(lambda: layer.import_json(saved), "annotation.source")
    w.bind_source(token)
    w.push_block(block)
    settle()
    w.freeze()
    w.disconnect_source()
    layer.set_cursor("A", "II", 235)
    layer.set_cursor("B", "II", 320)
    settle()
    assert layer.interval()["gap_ns"] == 80000000 and w.input_state == "offline"
    assert not w.grab().isNull() and not w.render_info()["failure"]
    layer.detach()
    dispose(w)
print("波形双卡尺和跨缺口、换版、错源、换段拒收通过")
