# -*- coding: utf-8 -*-
"""回波图像与鼠标反算采用相同波束边界。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit._instruments.drawing import delta, ink
from InstructionX_UIKit._instruments.echo import EchoGrid, PolarView
from InstructionX_UIKit._instruments.sonar import raster


def check_sonar_pixels():
    """整图对照独立公式，包含小视口、大输入、不规则索引和像素行尾填充。"""
    rng = np.random.default_rng(745)
    rgba = np.array([ink(role).rgba() for role in (
        "instrument.scope", "instrument.grid", "instrument.actual", "instrument.echo.2",
        "instrument.echo.3")], np.uint32)
    for dpr in (1, 1.25, 1.5, 2):
        for w, h in ((1, 1), (361, 29), (134, 237), (880, 353), (170, 3)):
            for shape in ((25, 36), (1, 1), (377, 640), (5, 88)):
                data = rng.integers(-1, 5, shape, dtype=np.int8)
                x = rng.integers(0, shape[1], w)
                y = rng.integers(0, shape[0], h)
                vx, vy = rng.random(w) > .2, rng.random(h) > .2
                target = QImage(w, h, QImage.Format_RGB32)
                target.setDevicePixelRatio(dpr)
                with QPainter(target) as painter:
                    raster(painter, QRectF(0, 0, w/dpr, h/dpr), dpr, data, x, y, valid_x=vx, valid_y=vy)
                out = np.frombuffer(target.constBits(), np.uint32).reshape(h, w)
                cells = data[np.ix_(y, x)]
                pattern = np.add.outer(np.arange(h), np.arange(w)) % round(8*dpr) < 1.6*dpr
                gap = np.where(pattern, ink("instrument.uncovered").rgba(), ink("bg.muted").rgba())
                expected = np.where((cells >= 0) & vx[None, :] & vy[:, None], rgba[cells], gap)
                assert np.array_equal(out, expected), (dpr, w, h, shape)
    print("[通过] 三类声呐共用栅格的 80 组全像素及掩码对照")


def main():
    app = QApplication([])
    check_sonar_pixels()
    frame = EchoGrid([[0, 1], [2, 3], [4, 0]], [[True, True]] * 3)
    for vertical in (False, True):
        view = PolarView(QPointF(140, 140), 110, 60, 90 if vertical else 0, False, -60, 60, vertical)
        for dpr in (1, 1.25, 1.5, 2):
            img = frame.image(view, QRectF(0, 0, 280, 280), dpr)
            assert img.pixelColor(0, 0).alpha() == 0
            for angle in (-55, 0, 40):
                for r in (15, 45):
                    expected = frame.at(view, angle, r)
                    point = view.project(angle, r)
                    a, d = view.inverse(point)
                    assert abs(delta(a, angle)) < 1e-6 and abs(d - r) < 1e-6
                    color = img.pixelColor(int(point.x()*dpr), int(point.y()*dpr))
                    assert color == ink("instrument." + (f"echo.{expected}" if expected else "scope"))
        assert frame.at(view, 0, 30) == 3 and frame.at(view, 0, 60) == 3
        assert frame.at(view, 0, 61) is None and frame.at(view, 61, 40) is None
    grid = EchoGrid(np.arange(4).reshape(4, 1), np.ones((4, 1), dtype=bool))
    disc = PolarView(QPointF(120, 120), 100, 6, 84)
    assert [grid.at(disc, angle, 3) for angle in (359, 0, 45, 90, 180, 270, 315)] == [0, 0, 1, 1, 2, 3, 0]
    mask = EchoGrid([[0, 1, 2]], [[True, False, False]], [["", "blocked", "missing"]])
    assert mask.has_blocked and mask.has_missing and not mask.has_echo
    assert mask.cells.tolist() == [[0, -2, -1]]
    for levels, valid in (([[0]], [[]]), ([], []), ([[2]], [[1]]), ([[-1]], [[True]])):
        with TestCase().assertRaises(ValueError):
            EchoGrid(levels, valid)
    print("[通过] 水平、垂直、全周回波，四档缩放双向投影和掩码")


if __name__ == "__main__":
    main()
