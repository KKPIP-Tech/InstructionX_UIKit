# -*- coding: utf-8 -*-
"""验证有效区域、浮点图、彩色、反相和阈值窗的源精度与设备采样。"""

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
import numpy as np
from InstructionX_UIKit.medical import DocumentRef, SourceToken, FrameRef, frame_image
from InstructionX_UIKit.medical._render.view import View, ink
from InstructionX_UIKit.medical._render.layers import Plane
from InstructionX_UIKit.medical._render.device import shader


class Texture(View):
    _preferred = "rhi"
    layer = None

    def _layer(self):
        return self.layer


def compare(frame, window, invert=False):
    center, width = window
    w.layer = Plane(frame, center-.5, width-1, invert, background="medical.image")
    w._refresh()
    settle()
    reference = frame_image(frame, window=window, invert=invert)
    if native:
        assert w.backend == "rhi", w.render_info()
        image = w.grab().toImage()
    for i in range(3):
        x, y = (i+.5)/3, .5
        want = reference.pixelColor(i, 0)
        if want.alpha() == 0:
            want = ink("medical.image")
        elif not w.layer.color:
            assert abs(w.layer.display(x, y)*255-want.red()) < 1
        if native:
            got = image.pixelColor(int(x*image.width()), int(y*image.height()))
            delta = max(abs(a-b) for a, b in zip(got.getRgb(), want.getRgb()))
            assert delta <= 1, (got, want, frame.pixels.dtype)


native = app.platformName() not in ("minimal", "offscreen", "minimalegl")
assert shader("volume.frag").isValid() and shader("plane.frag").isValid()
w = Texture()
expose(w, 300, 78)
ref = DocumentRef(SourceToken("target", 0), "plane")
a = np.arange(-1, 2, dtype=np.int16).reshape(1, 3)
f = FrameRef(ref, a, valid=[[True, False, True]])
compare(f, (.5, 1))
compare(f, (0, 4), True)
if native:
    assert w._surface.state.upload_count == 1
compare(replace(f, pixels=a.astype(np.float32)*.25), (.5, 2))
compare(replace(f, pixels=a.astype(np.float32)*.25, valid=None), (.5, 2), True)
compare(replace(f, bits=8, pixels=np.eye(3, dtype=np.uint8)[None, ...]*255), (0, 2))
compare(replace(f, bits=8, pixels=np.eye(3, dtype=np.uint8)[None, ...]*255), (0, 2), True)
print("有效区域、阈值、浮点和彩色验证通过", app.platformName(), w.render_info())
dispose(w)
