# -*- coding: utf-8 -*-
"""逐帧检查自绘动画的方向、中断、目标切换和 Qt 动画对象释放。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QAbstractAnimation, QEvent, Qt, QVariantAnimation
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QWidget

from InstructionX_UIKit.anim import painted as P
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def check_scroll(host):
    first, second = QScrollArea(host), QScrollArea(host)
    for area in (first, second):
        area.verticalScrollBar().setRange(10, 110)
    bar = P.ScrollProgressBar(first, height=12, parent=host)
    bar.resize(200, 12)
    bar.show()
    a, b = first.verticalScrollBar(), second.verticalScrollBar()
    others = []
    a.valueChanged.connect(others.append)
    for _ in range(40):
        bar.attach(first)
        bar.attach(second)
        bar.attach(second)
    b.setValue(60)
    assert bar.value() == 0.5
    a.setValue(85)
    a.setRange(0, 400)
    assert bar.value() == 0.5 and others == [85]
    b.setRange(10, 210)
    assert bar.value() == 0.25
    b.setValue(210)
    assert bar.value() == 1.0
    second.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert bar._sb is None and bar.value() == 0
    bar.attach(first)
    assert bar.value() == 85 / 400
    for rtl in (False, True):
        bar.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        for percent in (0, 1, 2, 3, 5, 12, 25, 50, 100):
            a.setValue(4 * percent)
            image = bar.grab().toImage()
            target = QColor(T("color.primary"))
            track = QColor(T("color.bg.muted"))
            y = image.height() // 2
            colors = [image.pixelColor(x, y) for x in range(image.width())]
            if rtl:
                colors.reverse()
            ink = [x for x, color in enumerate(colors)
                   if abs(color.lightness() - target.lightness()) <
                   abs(color.lightness() - track.lightness())]
            assert abs(len(ink) - image.width() * percent / 100) <= 2, (percent, len(ink))
            if percent:
                assert ink and min(ink) <= 1
    bar.hide()
    print("[通过] 阅读进度条反复挂载、旧区域独立订阅、销毁和低百分比读数")


def check_handles(host):
    import gc
    from weakref import ref

    stripe = P.ProgressStriped(parent=host)
    number = P.NumberRollLabel(parent=host)
    check = P.CheckDraw(parent=host)
    flow = P.CoverFlow(["甲", "乙", "丙"], parent=host)
    for widget in (stripe, number, check, flow):
        widget.show()
    QApplication.processEvents()
    for widget, start in ((stripe, lambda: stripe.animateTo(84)),
                          (number, lambda: number.rollTo(160)),
                          (check, check.start)):
        refs = []
        for i in range(80):
            handle = start()
            refs.append(ref(handle))
            if i % 2:
                handle.setCurrentTime(handle.duration())
            else:
                handle.setCurrentTime(handle.duration() // 3)
                handle.stop()
            if i % 10 == 9:
                QApplication.processEvents()
                assert len(widget.findChildren(QVariantAnimation)) <= 1
        QApplication.processEvents()
        gc.collect()
        assert sum(item() is not None for item in refs) <= 1
        assert handle.state() == QAbstractAnimation.Stopped and not widget._uik_anims
    assert stripe.value() == 84 and number.value() == 160 and check.progress() == 1
    old = check.start()
    assert check.progress() == 0
    old.setCurrentTime(old.duration() // 3)
    check.setProgress(0.25)
    assert old.state() == QAbstractAnimation.Stopped and check.progress() == 0.25
    first = flow.slideTo(2)
    first.setCurrentTime(first.duration() // 4)
    assert flow.slideTo(0) is None
    first.stop()
    QApplication.processEvents()
    assert first.state() == QAbstractAnimation.Stopped
    second = flow.slideTo(0)
    assert second is not None
    second.setCurrentTime(second.duration())
    assert flow.currentIndex() == 0
    for widget in (stripe, number, check, flow):
        widget.hide()
        widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 进度条、数字和对勾各重放 80 次后旧动画已释放，轮播中断可再切换")


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.resize(640, 480)
    host.show()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        app.processEvents()
        check_scroll(host)
        check_handles(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
