# -*- coding: utf-8 -*-
"""本地原始 CBCT、独立脚本及原空间反查。"""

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


from tempfile import TemporaryDirectory
from time import monotonic, sleep
from demo.manual.examples import lessons
import numpy as np

key = "medical_curved"
text = lessons()[key].source(runnable=True)
scope = {"__name__":"sample"}
exec(compile(text,key,"exec"),scope)
with TemporaryDirectory() as directory:
    w = scope[key](root=directory)
    expose(w)
    assert w.picker.currentText() == "牙科 CBCT" and "img0001.nii.gz" in w.status.text()
    assert w.view.volume is None and "caption" not in w.sample
    assert not list(Path(directory).iterdir())
    dispose(w)
assert "bfa4fa7620532fecfc613b4a5679f7acf2104b53e773f66f77a705277352db41" in (ROOT/"THIRD-PARTY.md").read_text(encoding="utf-8")
print("通过 无本地影像、独立脚本和原件摘要")
if (ROOT/"data/medical/dentvoxel/v5/img0001.nii.gz").is_file() and app.platformName() != "offscreen":
    w = scope[key](root=ROOT)
    expose(w,962,624)
    deadline = monotonic()+30.
    while w.task and monotonic() < deadline:
        sleep(.01)
        settle(25)
    v = w.view
    assert v.volume and v.volume.voxels.shape == (344,440,440) and v.volume.unit != "HU"
    assert (v.volume.voxels.min(),v.volume.voxels.max()) == (-1000,15383)
    assert v.position()["section"] == 8 and len(v.path.points) == 16
    state = v.request_location()
    settle(260)
    np.testing.assert_allclose(state["voxel"],v.source_view.position()["index"],atol=1.e-7)
    assert v.source_view.volume is v.volume and v.source_view.backend == "rhi"
    v.dialog.reject()
    settle()
    assert v.dialog is None
    dispose(w)
    print("通过 440 × 440 × 344 原片、保留强度、原图一致性和关闭")
