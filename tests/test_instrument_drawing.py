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
from InstructionX_UIKit._instruments.base import Instrument
from InstructionX_UIKit._instruments.drawing import (
    StaticLayer, bearing_distance, clipped, delta, disc, ink, label, marker, polar, sector, ticks,
)


def check_opaque_edges(app):
    """预填对比底色，奇数逻辑宽高在分数缩放下也不能残留上帧像素。"""
    w = Instrument()
    w.setFocusPolicy(Qt.NoFocus)
    w.resize(361, 263)
    w.show()
    app.processEvents()
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        app.processEvents()
        for ratio in (1, 1.25, 1.5, 1.75, 2):
            width = int(w.width() * ratio + .5)
            height = int(w.height() * ratio + .5)
            img = QImage(width, height, QImage.Format_RGB32)
            img.setDevicePixelRatio(ratio)
            img.fill(ink("instrument.echo.2"))
            w.render(img)
            base = ink("bg.base")
            assert all(img.pixelColor(x, height-1) == base for x in range(width)), (mode, ratio)
            assert all(img.pixelColor(width-1, y) == base for y in range(height)), (mode, ratio)
    w.close()
    print("[通过] 双主题及五档缩放的不透明底色与末行末列")


def check_cached_scales(app):
    """同一字体在控件和静态图层绘制的刻度须完全一致，不能依赖桌面测试才发现差异。"""
    from unittest.mock import patch

    from shiboken6 import delete

    from demo.instruments.catalog import _ENTRIES
    from demo.manual.examples import lessons

    for code in ("A01", "A04", "A06", "M03", "M04", "B14"):
        with patch.dict(os.environ, UIKIT_INSTRUMENT_BACKEND="raster"):
            view = lessons()[_ENTRIES[code][0]].build()
        try:
            view.resize(937, 673)
            view.show()
            for mode in ("light", "dark"):
                ThemeManager.instance().set_mode(mode)
                app.processEvents()
                actual = view.grab().toImage()
                cached = view._static._pixmap
                assert cached is not None and not cached.isNull(), (code, mode)
                assert view.grab().toImage() == actual and view._static._pixmap is cached
                with patch.object(StaticLayer, "base", lambda self, p, owner, key, render: render(p)):
                    assert view.grab().toImage() == actual, (code, mode, view.devicePixelRatioF())
        finally:
            delete(view)
    print("[通过] 六种表盘两种主题的缓存刻度与直接绘制逐像素一致")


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
    check_opaque_edges(app)
    check_cached_scales(app)
    print("[通过] 四方位、跨北、扇区、明暗主题、尺寸、密度与缓存失效")


if __name__ == "__main__":
    main()
