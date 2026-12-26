# -*- coding: utf-8 -*-
"""三维首帧共享体素范围，避免为显示域筛选分配整份浮点体副本。"""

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
from unittest.mock import patch
from dataclasses import replace

from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render import sections
from InstructionX_UIKit.medical._render.device import Resources
from InstructionX_UIKit.medical.fusion import _window

ref = m.DocumentRef(m.SourceToken("sample", 0), "value")
g = m.Geometry(np.diag([.5, .6, 1., 1.]), "LPS", "mm", "affine")
rng = np.random.default_rng(73)
x = rng.normal(size=(7, 29, 19)).astype(np.float32)
finite = m.Volume(ref, x, g, slope=-.17, intercept=22)
x.ravel()[:97] = np.nan
x[6, 0, 6] = np.inf
x[1, 8, 0] = -np.inf
holes = m.Volume(ref, x, g, slope=-.17, intercept=22)
empty = m.Volume(ref, np.full(x.shape, np.nan, np.float32), g)
integer = m.Volume(ref, np.full(x.shape, -3, np.int16), g)
for doc in (integer, finite, holes):
    a = doc.voxels[np.isfinite(doc.voxels)].astype(float)*doc.slope+doc.intercept
    want = (a.min()+a.max())*.5, max(1.e-6, a.max()-a.min())
    with patch.object(sections, "_RANGE_CHUNK", 29):
        grid = sections.Grid(doc)
        assert grid.window() == _window(doc) == want
        assert grid.limits()[2] == (doc is not holes)
    for cls in (m.VolumeView, m.MprView):
        w = cls()
        with patch.object(sections, "sample_range", wraps=sections.sample_range) as stats:
            w.set_document(doc)
            for i in range(4):
                if isinstance(w, m.VolumeView):
                    w.set_camera(angles=(i*2., -21., i*4))
                else:
                    w.set_preview(angles=(i*2., -21., i*4))
                scene = w._layer()
                assert w._grid.window() == want
                assert Resources._encoding(scene) == (0 if doc is integer else 3 if doc is finite else 4)
            assert stats.call_count == 1
            assert Resources._encoding(replace(scene, source=holes)) == 4
        w.clear()
        dispose(w)
print("通过 整数、全有限、非有限与负标度的数据域，纹理格式和多视口独立换源")


def rejected(fn, code):
    try:
        fn()
    except m.MedicalError as err:
        assert err.code == code
    else:
        raise AssertionError(code)


for fn in (sections.Grid(empty).window, lambda: _window(empty)):
    rejected(fn, "volume.empty")
v = m.VolumeView(max_bytes=finite.voxels.nbytes+4096)
v.set_document(finite)
rejected(lambda: v.set_document(holes), "volume.budget")
assert v.volume is None
dispose(v)
print("通过 无有效体素时拒绝显示和浮点缺测时保留掩膜预算")
