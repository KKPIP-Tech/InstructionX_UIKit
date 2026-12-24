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
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit._instruments.drawing import delta, ink
from InstructionX_UIKit._instruments.echo import EchoGrid, PolarView


def main():
    app = QApplication([])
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
