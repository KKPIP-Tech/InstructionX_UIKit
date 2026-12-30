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


def check_sonar_edges():
    """非整数缩放下，开启抗锯齿也不能混入相邻像素或削弱最后一列、最后一行。"""
    from PySide6.QtCore import QRect
    from InstructionX_UIKit._instruments.sonar import Section

    values = np.array([[4]], dtype=np.int8)
    base = ink("bg.base").rgba()
    for dpr in (1., 1.25, 1.5, 1.75, 2.):
        for x, y, width, height in ((13, 48, 873, 393), (21, 48, 862, 393),
                                    (3, 3, 408, 290), (3, 2, 1, 1)):
            part = Section(QRect(x, y, width, height), values,
                           np.zeros(width, dtype=int), np.zeros(height, dtype=int))
            image = QImage(x+width+2, y+height+2, QImage.Format_RGB32)
            image.setDevicePixelRatio(dpr)
            image.fill(base)
            with QPainter(image) as p:
                p.setRenderHint(QPainter.Antialiasing)
                part.paint(p, dpr)
                assert p.testRenderHint(QPainter.Antialiasing)
            actual = np.frombuffer(image.constBits(), np.uint32).reshape(image.height(), image.width())
            expected = np.full_like(actual, base)
            expected[y:y+height, x:x+width] = ink(part.palette[4]).rgba()
            assert np.array_equal(actual, expected), (dpr, part.rect, np.count_nonzero(actual != expected))
    print("[通过] 五档缩放、非零位置与单像素声呐边缘的精确对照")


def check_sonar_pick():
    """按设备像素中心反查时深、前视与两舷矩阵。包括非等距轴和单侧缺失。"""
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import EchoSounder, ForwardSonar, SideScanSonar

    clock = datetime(2025, 1, 1, tzinfo=timezone.utc)
    times = [clock+timedelta(seconds=t) for t in (1, 2, 3, 8, 9, 10)]
    matrix = np.arange(24).reshape(4, 6) % 5
    depth = [1, 2, 5, 12]
    front, sound, both = ForwardSonar(), EchoSounder(), SideScanSonar()
    front.set_echo_frame(dict(sensor="RX", ahead=[1, 3, 4, 15, 16, 31], depth=depth,
                              covered=np.ones_like(matrix, bool), bins=matrix))
    sound.set_echo_frame(dict(sensor="RX", at=times, datum="TX", depth=depth, strength=matrix,
                              valid=[True, True, False, True, True, True]))
    sound.set_config(window_s=11)
    record = dict(times=times, port=matrix.T, starboard=matrix.T[:, :3], slant_range=17,
                  valid=np.ones((6, 2), bool))
    count = 0

    def samples(section):
        r = section.rect
        assert len(section.columns) == r.width() and len(section.rows) == r.height()
        for i in np.linspace(1, r.width()-2, 14, dtype=int):
            for j in np.linspace(1, r.height()-2, 9, dtype=int):
                p = QPointF((r.x()+int(i)+.5)/ratio, (r.y()+int(j)+.5)/ratio)
                yield p, int(section.columns[i]), int(section.rows[j])

    for w, h in ((953, 537), (440, 302), (391, 277)):
        for v in (front, sound, both):
            v.resize(w, h)
        for ratio in (1., 1.25, 1.5, 2.):
            for point, col, row in samples(front._scan.section(front._box(), ratio)):
                front._pick(point)
                assert front._selection == ((col, row) if min(col, row) >= 0 else (-1, -1))
                count += 1
            for point, col, row in samples(sound._scan.section(sound._box(), ratio, sound._window())):
                sound._inspect(point)
                sample = sound.selected_sample()
                assert sample == ((col, depth[row]) if min(col, row) >= 0 else None)
                count += 1
            for axis in ("down", "up"):
                both.set_config(time_axis=axis)
                for packet in (record, dict(record, starboard=None)):
                    both.set_echo_frame(packet)
                    for side in both._scan.sides:
                        both._switch(side)
                        box = both._boxes()[side]
                        section = both._scan.section(box, ratio, side, axis == "down", None)
                        for point, col, row in samples(section):
                            both._pick(point)
                            assert both._selection == (side, None if row < 0 else row, col)
                            count += 1
    print("[通过]", count, "组声呐物理像素、缺口和原始坐标拾取")


def main():
    app = QApplication([])
    check_sonar_pixels()
    check_sonar_edges()
    check_sonar_pick()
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
