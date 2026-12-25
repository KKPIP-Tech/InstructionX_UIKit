# -*- coding: utf-8 -*-
"""四轴选择、禁用组合、过期修订、矩阵和真实滑块响应。"""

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


from InstructionX_UIKit.medical import (
    DimensionSelector, DimensionIndex, DimensionAxis, DocumentRef, SourceToken, MedicalError,
)
from InstructionX_UIKit.i18n import set_language


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token = SourceToken("session", 1)
axes = [DimensionAxis(name, [str(i+1) for i in range(n)], title=name, spatial=name == "z")
        for name, n in zip(["time", "echo", "b", "z"], [40, 5, 4, 50])]
records = [(key, DocumentRef(token, "scan", fields=key))
           for i in range(40000) for key in [(i//1000, i//200 % 5, i//50 % 4, i % 50)]]
model = DimensionIndex(axes, records, revision=12)
w = DimensionSelector()
events = []
w.index_changed.connect(events.append)
expose(w, 486, 462)
w.set_document(model)
settle()
assert w.accepts(events[0]) and w.selection()["ref"] == records[0][1]
w._rows[1].control.set_current(2)
assert w.selection()["indices"]["echo"] == 2
w._rows[3].control.setValue(14)
assert w.selection()["ref"].fields == (0, 2, 0, 14)
w.set_matrix_axes("b", "echo")
settle()
assert w._axes == (2, 1)
row = next(r for r, coord in w._matrix.cells if coord == (0, 1, 1, 14))
QTest.mouseClick(w._matrix, Qt.LeftButton, pos=row.center().toPoint())
assert w.selection()["ref"].fields == (0, 1, 1, 14)
QTest.keyClick(w._matrix, Qt.Key_Right)
assert events[-1]["indices"]["echo"] == 2
for n in range(100):
    assert w.select((n % 40, n % 5, n % 4, n % 50))
assert w.select((0, 0, 0, 0))
assert not w.accepts(events[0])
wrong = {**events[-1], "revision": 7}
assert not w.accepts(wrong)
last = events[-1]
w.set_document(DimensionIndex(axes, records[:3]+[records[2]], revision=13))
assert not w.accepts(last)
assert not w.select((0, 0, 0, 2)) and not w.select((0, 1, 0, 1))
assert not w._rows[1].control._enabled[1]
w._rows[3].control.setValue(2)
assert w._rows[3].control.value() == 0
w.set_read_only(True)
assert not w._rows[3].control.isEnabled()
QTest.keyClick(w._matrix, Qt.Key_Down)
assert events[-1]["ref"].fields == (0, 0, 0, 0)
assert w.select((0, 0, 0, 1))
w.set_read_only(False)
rejects(lambda: w.set_matrix_axes("x", "y"), "dimension.axes")
for language, mode, width in (("en", "dark", 284), ("zh", "light", 468)):
    w.resize(width, 394)
    theme.set_mode(mode)
    set_language(language, root=w)
    settle()
    assert not w.grab().isNull()
    assert w._header.text() == ("Dimensions" if language == "en" else "多维索引")
w.set_texts({"dimTitle":"Scan"})
assert w._header.text() == "Scan"
w.set_document(DimensionIndex([axes[0]], {(0,):records[0][1]}))
assert w._combos[1].isHidden()
w.clear()
assert not w.accepts(events[-1]) and not w._rows and not w._matrix.cells
dispose(w)
print("通过 4 万组四维索引、矩阵、方向键、修订、冲突和返回原位的迟到响应")
from demo.manual.examples import lessons
from demo.manual.examples.medical import _openneuro
from tempfile import TemporaryDirectory
from time import monotonic, sleep
key = "medical_dimension_selector"
ns = {"__name__":"independent"}
exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)
with TemporaryDirectory() as root:
    example = ns[key](root=root)
    expose(example)
    assert example.view.selector.selection() is None
    dispose(example)
if _openneuro()["path"].exists():
    example = ns[key]()
    example.picker.setCurrentIndex(next(i for i, s in enumerate(example.samples) if s['key'] == 'ds006926'))
    expose(example, 928, 600)
    deadline = monotonic()+30
    while example.task and monotonic() < deadline:
        sleep(.02)
        settle(15)
    panel = example.view
    assert len(panel.study) == 3 and len(panel.selector._doc.records) == 24000
    assert panel.image.x() < panel.selector.x()
    for echo in (2, 1, 0):
        assert panel.selector.select((37, echo, 12))
        assert panel.image.frame.ref == panel.selector.selection()["ref"]
        assert panel.image.frame.timestamp_ns == 37*1_800_000_000
        assert (panel.image.frame.pixels == panel.study[echo][0].voxels[37, 12]).all()
    example.resize(488, 772)
    settle()
    assert panel.image.y() < panel.selector.y()
    dispose(example)
    print("通过 真实回波数据 24000 组和窄宽切换")
else:
    print("无外部数据，真实回波未验证")

from demo.manual.examples.medical import _mesoscale, _research_cache
from InstructionX_UIKit.medical import CancelToken
from hashlib import sha256
import gzip

with TemporaryDirectory() as root:
    folder = Path(root).resolve()
    raw = bytes(range(60))
    archive = gzip.compress(raw)
    (folder/"scan.gz").write_bytes(archive)

    def cached(limit=len(raw), digest=sha256(raw).hexdigest(), token=None):
        return _research_cache(folder, "scan.gz", len(archive), sha256(archive).hexdigest(),
                               limit, digest, token or CancelToken())

    for opts in ({"limit":12}, {"digest":"0"*64}):
        try:
            cached(**opts)
        except ValueError:
            pass
        else:
            raise AssertionError("损坏内容不得发布")
        assert not list(folder.rglob("*.partial")) and not list(folder.rglob("*.nii"))
    assert cached().read() == raw
    assert cached().read() == raw
    next(folder.rglob("*.nii")).write_bytes(raw[::-1])
    try:
        cached()
    except ValueError:
        pass
    else:
        raise AssertionError("损坏缓存不得发布")
    token = CancelToken()
    token.cancel()
    rejects(lambda: cached(token=token), "cancelled")

if _mesoscale()["path"].exists():
    example = ns[key]()
    expose(example, 928, 600)

    def wait_frame():
        deadline = monotonic()+30
        while (example.task or not example.view.image.frame) and monotonic() < deadline:
            sleep(.02)
            settle(15)
        assert example.view.image.frame is not None, example.status.text()

    wait_frame()
    panel = example.view
    assert len(panel.study) == 4 and len(panel.selector._doc.records) == 1024
    assert [axis.key for axis in panel.selector._doc.axes] == ["echo", "layer"]
    assert [round(item[1], 1) for item in panel.study] == [10.2, 15.1, 20., 24.9]
    for echo in (0, 2, 3, 1):
        for z in range(103, 120):
            panel.selector.select((echo, z))
        wait_frame()
        frame = panel.image.frame
        assert frame.ref == panel.selector.selection()["ref"] and frame.ref.fields == (119,)
        assert frame.timestamp_ns is None and frame.pixels.shape == (480, 360)
        assert frame.geometry.calibrated and frame.window[1] > 1
        assert (frame.pixels == panel.study[echo][0].frame(119).pixels).all()
    panel.selector.select((0, 55))
    example.hide()
    settle()
    example.show()
    wait_frame()
    assert panel.image.frame.ref.fields == (55,)
    dispose(example)
    print("通过 10.5 T 四回波原图、独立示例、快速切层和隐藏恢复")
else:
    print("缺少公开的四回波原件，未运行实样检查")
