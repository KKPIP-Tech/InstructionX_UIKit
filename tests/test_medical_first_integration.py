# -*- coding: utf-8 -*-
"""等价输入、DICOM 信号与元素索引联动、同窗状态隔离。"""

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

import numpy as np
from InstructionX_UIKit import medical as m
from test_medical_dicom_wave import dataset

token = m.SourceToken("equivalence", 1)
channels = tuple(m.Channel(k, "mV", .5) for k in ("I", "II"))
raw = np.arange(80, dtype="<i2").reshape(40, 2)
quality = np.zeros_like(raw)
quality[19:24, 1] = 1
block = m.SignalBlock(token, channels, raw, 1000, quality=quality)
view = m.WaveformView()
expose(view, 752, 380)


def snapshot():
    settle()
    assert view.document.token == token
    data = tuple(tuple(series.sample(i) for i in range(40)) for series in view._series.values())
    assert len(data) == 2 and data[1][20].value is None and data[0][20].value == 20.
    return data


view.set_document(block)
base = snapshot()
mapping = m.SignalMapping((m.SignalColumn("a", channels[0]),
                           m.SignalColumn("b", channels[1], quality="q")), 1000)
with TemporaryDirectory() as directory:
    file = Path(directory)/"mechanical.csv"
    body = "".join(f"{a},{b},{q}\n" for (a, b), (_, q) in zip(raw, quality))
    file.write_text("a,b,q\n"+body, encoding="ascii")
    view.set_document(m.read_signal_csv(m.SourceSet.local(file), token, mapping))
    assert snapshot() == base


class Local(m.Adapter):
    def read(self, source, selection, cancel):
        data = source.read(cancel=cancel)
        if len(data) != 242 or not data.startswith(b"X1"):
            raise m.MedicalError("bad")
        values = np.frombuffer(data[2:], "<i2").reshape(-1, 3)
        return m.SignalBlock(token, channels, values[:, :2], 1000, quality=np.c_[np.zeros(40, dtype=np.int16), values[:, 2]])


registry = m.Registry()
adapter = m.Manifest("mechanical", "1", "wave", ("1",), "signals", ("read",),
                     proof="local", license_ref="local")
registry.install(adapter, lambda data, _: m.Probe(100, "1") if data[:2] == b"X1" else None, Local,
                 approved=True)
wire = b"X1"+np.c_[raw, quality[:, 1]].astype("<i2").tobytes()
with registry.open(m.SourceSet({"wave": wire})) as session:
    view.set_document(session.read())
    assert snapshot() == base

ingest = view.bind_source(token)
for i in range(0, 40, 10):
    assert ingest(m.SignalBlock(token, channels, raw[i:i+10], 1000, i, i*1_000_000, quality[i:i+10]))
    view._tick()
    assert view.document.blocks[-1].end_seq == i+10
assert snapshot() == base
view.freeze()
assert not ingest(block)
view.disconnect_source()
assert snapshot() == base and view.input_state == "offline"
new = m.SourceToken(token.source_id, 2)
ingest = view.bind_source(new)
assert not ingest(block) and ingest(replace(block, token=new))
view._tick()
assert view.document.token == new and view.stream_status()["counters"]["rejected"] == 1
dispose(view)
print("通过 同一波形的本地文件、已解码句柄、测试包、实时增量、冻结和换代")

# 同一复用组交给信号组件和元素查看器。默认隐藏原始值，明确允许的标签可见。
tree = m.DicomElementView()
wave = m.EcgView()
expose(tree)
expose(wave)
for implicit in (False, True):
    doc = m.read_dicom(dataset(implicit=implicit))
    tree.set_document(doc.field_tree([0x003A0005]))
    tree.find("003A,0005")
    wave.set_document(m.read_dicom_waveform(doc, token))
    settle(150)
    assert len(tree._results) == 1
    node = doc.items(0x54000100)[0]
    assert node.number(0x003A0005, integer=True) == len(wave._series) == 12
    assert wave._series["II"].sample(100).value == 105
    assert not any(item.value for item in node.field_tree().children)
dispose(tree)
dispose(wave)
print("通过 DICOM 波形复用组、隐式与显式元素树、同源导联数")

# 同时到达的状态变化分别跟踪版本。跳号只影响该单元，不互相冒用状态。
from PySide6.QtWidgets import QWidget, QGridLayout

board = QWidget()
grid = QGridLayout(board)
views = []
for i in range(128):
    tile = m.CallTile(board)
    grid.addWidget(tile, i//8, i%8)
    ref = m.DocumentRef(token, str(i), 1)
    tile.set_document(m.DisplayEvent(ref, dict(location=str(i), talk=dict(text="B"), call=dict(text="A"))))
    views.append(tile)
expose(board, 2600, 2848)
for n in (2, 3, 4):
    for i, tile in enumerate(views):
        if i == 17 and n == 3:
            continue
        ref = m.DocumentRef(token, str(i), n)
        ok = tile.apply_event(m.DisplayEvent(ref, dict(call=dict(text=str(n))), full=False))
        assert ok == (i != 17 or n < 4)
    settle()
for i, tile in enumerate(views):
    assert tile.displayed_state()["call"] == ("2" if i == 17 else "4")
assert views[17].source_status()["awaiting"] == 4
assert views[17].apply_event(m.DisplayEvent(m.DocumentRef(token, "17", 4),
                                            dict(location="17", talk=dict(text="B"), call=dict(text="4"))))
assert views[17].displayed_state()["call"] == "4"
dispose(board)
print("通过 128 个状态单元独立接收、跳号隔离和快照补齐")
