# -*- coding: utf-8 -*-
"""仪表几何、静态层和专业色在亮暗主题下的验证。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import DARK, LIGHT, ThemeManager
from InstructionX_UIKit._instruments.drawing import (
    StaticLayer, bearing_distance, clipped, delta, disc, ink, label, marker, polar, sector, ticks,
)


def main():
    app = QApplication([])
    c = QPointF(100, 100)
    for angle, target in enumerate([(100, 10), (190, 100), (100, 190), (10, 100)]):
        point = polar(c, 90, angle * 90)
        assert (point - QPointF(*target)).manhattanLength() < 1e-8
        a, r = bearing_distance(c, point)
        assert abs(delta(a, angle * 90)) < 1e-7 and abs(r - 90) < 1e-6
    assert delta(1, 359) == 2 and delta(359, 1) == -2 and delta(42, 84) == -42
    wedge = sector(c, 20, 75, 350, 20)
    assert wedge.contains(QPointF(100, 50)) and not wedge.contains(QPointF(100, 150))
    assert not wedge.contains(c)
    assert all(QColor(theme[key]).isValid() for theme in (LIGHT, DARK)
               for key in LIGHT if key.startswith("color.instrument."))
    w = QWidget()
    w.resize(200, 200)
    img = QImage(240, 240, QImage.Format_ARGB32)
    cache = StaticLayer()
    calls = []
    def paint(p):
        calls.append(1)
        p.fillRect(w.rect(), ink("bg.base"))
        ticks(p, c, 90, 0, 360, 60)
        marker(p, c, 0, 60)
        with clipped(p, wedge):
            p.fillRect(w.rect(), ink("instrument.actual"))
        assert not p.hasClipping()
        assert label(p, disc(c, 25), "359°") > 5
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        ThemeManager.instance().apply(app)
        with QPainter(img) as p:
            cache.draw(p, w, 0, paint)
            cache.draw(p, w, 0, paint)
            assert img.pixelColor(100, 50) == ink("instrument.actual")
        assert cache._pixmap.devicePixelRatio() == w.devicePixelRatioF()
    assert len(calls) == 2
    with QPainter(img) as p:
        w.resize(220, 220)
        cache.draw(p, w, 0, paint)
        w.setProperty("density", "touch")
        cache.draw(p, w, 0, paint)
        cache.draw(p, w, 1, paint)
        cache.clear()
        cache.draw(p, w, 1, paint)
    assert len(calls) == 6
    print("[通过] 四方位、跨北、扇区、明暗主题、尺寸、密度与缓存失效")


if __name__ == "__main__":
    main()
