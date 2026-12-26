# -*- coding: utf-8 -*-
"""窗宽窗位拖动保留分布和子像素定位，换屏及换源时重绘。"""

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


from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage, QPainter

from InstructionX_UIKit.medical.window_level import WindowLevelEditor, ink


editor = WindowLevelEditor()
hist = editor._hist


def direct(p, bars, r):
    span = r.width()/len(bars)
    for i, height in enumerate(bars):
        if height > 0:
            h = r.height()*height*.94
            p.fillRect(QRectF(r.left()+i*span, r.bottom()-h, max(.7, span-.65), h),
                       ink("medical.check", .42))


def pixels(dpr=1., dx=0., dy=0., scale=1.):
    img = QImage(int(hist.width()*dpr+2), int(hist.height()*dpr+2),
                 QImage.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(ink("bg.base"))
    with QPainter(img) as p:
        p.setRenderHints(QPainter.Antialiasing)
        p.translate(dx/dpr, dy/dpr)
        p.scale(scale, scale)
        hist._draw(p)
    return np.frombuffer(img.constBits(), dtype=np.uint8).astype(int)


for bins in (10, 4096, 65536):
    src = np.sin(np.arange(bins)*.1)**2
    editor.set_histogram(src, (0., 100.), window=(42., 55.))
    assert hist._bar_cache is None and len(editor._counts) == bins
    hist.resize(430, 155)
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        for args in [(1.,), (1.25, .25, .5), (1.5, .5), (2.,)]:
            editor.set_window(42., 55.)
            first = pixels(*args)
            cache = hist._bar_cache
            assert cache is not None and cache.devicePixelRatio() == args[0]
            editor.set_window(60., 30.)
            second = pixels(*args)
            assert hist._bar_cache is cache and np.any(second != first)
            with patch.object(hist, "_bars", direct):
                ref = pixels(*args)
            # 透明中间层会多一次预乘取整，按 8 位通道核对峰值及全幅平均误差。
            error = np.abs(ref-second)
            assert error.max() <= 3 and error.mean() < .25, (bins, mode, args, error.max(), error.mean())
    old = hist._bar_cache
    hist.resize(468, 168)
    pixels(2.)
    assert hist._bar_cache is not old
    editor.set_histogram(src[::-1], (0., 100.))
    assert hist._bar_cache is None
    expected = pixels(1., .5, .5, .75)
    assert hist._bar_cache is None
    with patch.object(hist, "_bars", direct):
        assert np.array_equal(expected, pixels(1., .5, .5, .75))
    pixels()
    editor.clear()
    assert hist._bar_cache is None and hist._bar_key is None
dispose(editor)
print("窗宽窗位分布复用、双主题四种缩放、换源清理和变换回退通过")
