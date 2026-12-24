# -*- coding: utf-8 -*-
"""地理图面正反投影、外部提供者和视口生命周期。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, accessibility_state, set_language
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import Reading
from demo.instruments.catalog import _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


from dataclasses import replace
from math import isclose

from PySide6.QtCore import QObject, QPointF, Signal
from PySide6.QtGui import QImage

from InstructionX_UIKit.components import MapTransform


def check_transform():
    for projection in ("Mercator","Equirectangular"):
        for angle in (0,90,180,270,359.7,-2):
            t = MapTransform("id", (44.,179.96), (571,332), 48, angle, projection)
            assert t.to_pixel(t.center)==QPointF(285.5,166)
            for point in ((44.05,-179.99),(43.92,179.80),t.center):
                xy = t.to_pixel(point)
                assert all(isclose(a,b,abs_tol=1.e-8) for a,b in zip(t.to_geo(xy),point))
            assert t.to_pixel((95,0)) is None and t.to_geo(QPointF(1.e12,1.e12)) is None
            assert replace(t,datum="x").to_pixel(t.center) is None
            assert replace(t,projection="x").to_geo(xy) is None
            for change in ({"center":(90,0)}, {"size":(0,12)}, {"meters_per_pixel":0},
                           {"bearing":float("nan")}, {"sampled_at":"12:25"}):
                with TestCase().assertRaises(ValueError):
                    replace(t,**change)
    t = MapTransform("id",(0,0),(200,200),480,90,"Mercator")
    assert t.to_pixel((0,.1)).y()<100 and t.to_pixel((.1,0)).x()<100
    print("[通过] 两种投影跨日期线、旋转正反解、大小和时刻边界")


def main():
    check_transform()


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
