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


def check_resume(host):
    for cls, args, method, params in (
        (P.CheckDraw, (), "start", ()), (P.ProgressStriped, (), "animateTo", (65,)),
        (P.NumberRollLabel, (), "rollTo", (65,)), (P.FlipCard, ("正", "反"), "flip", ()),
        (P.CubeRotator, ("正", "侧"), "rotate", ()), (P.CoverFlow, (["甲", "乙"],), "next", ()),
    ):
        widget = cls(*args, parent=host)
        handle = getattr(widget, method)(*params)
        assert handle.state() == QAbstractAnimation.Paused, cls
        widget.show()
        assert handle.state() == QAbstractAnimation.Running, cls
        stamp = handle.duration() * 2 // 5
        handle.setCurrentTime(stamp)
        widget.hide()
        assert handle.state() == QAbstractAnimation.Paused
        QApplication.processEvents()
        widget.show()
        assert widget._anim is handle and handle.state() == QAbstractAnimation.Running
        assert handle.currentTime() == stamp, cls
        if cls is P.CubeRotator:
            assert not widget._auto.isActive()
        handle.pause()
        if cls in (P.FlipCard, P.CubeRotator, P.CoverFlow):
            assert getattr(widget, method)(*params) is None
            assert widget._anim is handle
        widget.hide()
        widget.show()
        assert handle.state() == QAbstractAnimation.Paused
        handle.resume()
        handle.setCurrentTime(handle.duration())
        if cls is P.CheckDraw:
            assert widget.progress() == 1
        elif cls in (P.NumberRollLabel, P.ProgressStriped):
            assert widget.value() == 65
        elif cls is P.CubeRotator:
            assert widget.face() == 1
            widget.startAuto(900)
            widget.hide()
            assert not widget._auto.isActive()
            widget.show()
            assert widget._auto.isActive() and widget._auto.interval() == 900
            widget.hide()
            widget.stopAuto()
            widget.show()
            assert not widget._auto.isActive()
        elif cls is P.FlipCard:
            assert widget.isFlipped()
        else:
            assert widget.currentIndex() == 1
        widget.hide()
        widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 六种自绘动画保留原句柄、进度与显式暂停意图，手动旋转不触发自动轮播")


def check_timers(host):
    from PySide6.QtTest import QTest

    for cls in (P.SpinnerArc, P.BouncingDots, P.SkeletonShimmer, P.Shimmer, P.ProgressStriped,
                P.MarqueeLabel, P.FluidBackground, P.LetterStaggerLabel, P.HorizontalScrollStrip):
        widget = cls(parent=host)
        widget.start()
        assert not widget._ticker.isActive()
        widget.show()
        assert widget._ticker.isActive()
        widget.hide()
        assert not widget._ticker.isActive()
        widget.stop()
        widget.show()
        assert not widget._ticker.isActive()
        widget.hide()
        widget.deleteLater()

    for cls in (P.TypewriterLabel, P.TextDecodeLabel, P.LetterStaggerLabel):
        widget = cls("切换页面后仍继续原来的动画", parent=host)
        widget.show()
        widget.start()
        if cls is P.TypewriterLabel:
            widget._step()
            field = "_shown"
            assert widget._blink_timer.isActive()
        elif cls is P.TextDecodeLabel:
            widget._tick()
            field = "_elapsed"
        else:
            widget._advance(110, 16)
            field = "_elapsed"
        before = getattr(widget, field)
        assert before > 0
        widget.hide()
        assert not any(timer.isActive() for timer in widget._timers())
        QTest.qWait(40)
        widget.show()
        assert getattr(widget, field) == before
        widget.hide()
        widget.stop()
        widget.show()
        assert not any(timer.isActive() for timer in widget._timers())
        widget.hide()
        widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 动画节拍和逐字进度正确暂停，隐藏时停止不会在切回后自行启动")


def check_minimize(host):
    from PySide6.QtTest import QTest
    from tests.perf.qt_window_check import wait_for_scene

    stripe = P.ProgressStriped(value=2, parent=host)
    stripe.show()
    handle = stripe.animateTo(80, 10000)
    handle.setCurrentTime(2800)
    host.showMinimized()
    wait_for_scene(lambda: handle.state() == QAbstractAnimation.Paused, "窗口最小化后暂停")
    position = handle.currentTime()
    assert not stripe._ticker.isActive()
    QTest.qWait(50)
    assert position == handle.currentTime()
    host.showNormal()
    wait_for_scene(lambda: stripe._ticker.isActive() and handle.currentTime() > position,
                   "窗口恢复后继续动画")
    stripe.hide()
    stripe.deleteLater()
    print("[通过] 最小化时计时和进度一起暂停，窗口还原后继续")


def check_projection(host):
    from math import radians, sin
    for distance in (125, 520):
        card = P.FlipCard("问题", "答案", persp=distance, parent=host)
        card.resize(287, 177)
        card.show()
        cx, cy = card.width() / 2, card.height() / 2
        for a in (15, 45, 65, 82, 98, 115, 135, 165, 195, 255, 285, 345):
            card._set_angle(a)
            frame = card.grab().toImage()
            dpr = frame.devicePixelRatio()
            bg = frame.pixelColor(0, 0)
            mid = int(cy * dpr)
            # 原实现绕左上角转，接近侧棱时中心整条竖线都会变成底色。
            assert frame.pixelColor(int(cx * dpr), mid) != bg, (a, distance)
            xs = [x for x in range(frame.width()) if frame.pixelColor(x, mid) != bg]
            assert min(xs) > 0 and max(xs) < frame.width() - 1
            if sin(radians(a * 2)) > 0:
                assert cx * dpr - min(xs) >= max(xs) - cx * dpr - 1
            else:
                assert cx * dpr - min(xs) <= max(xs) - cx * dpr + 2
        card.hide()
        card.deleteLater()
    flow = P.CoverFlow(["甲", "乙", "丙", "丁", "戊"], parent=host)
    flow.resize(540, 284)
    flow.show()
    motion = flow.slideTo(2)
    for time in (0.2, 0.4, 0.6, 0.8, 1.0):
        motion.setCurrentTime(round(time * motion.duration()))
        frame = flow.grab().toImage()
        bg = QColor(T("color.bg.base"))
        dpr = frame.devicePixelRatio()
        for i in range(5):
            x = round((270 + (i - flow._pos) * 540 * 0.34 * 0.74) * dpr)
            if not 0 <= x < frame.width():
                continue
            ys = [y for y in range(frame.height()) if frame.pixelColor(x, y) != bg]
            assert ys and min(ys) > 0 and max(ys) < frame.height() - 1
            assert abs(min(ys) + max(ys) + 1 - 284 * dpr) <= 3, (i, time)
    flow.hide()
    flow.deleteLater()
    print("[通过] 翻转卡片和立体轮播中间帧居中，轮播近远两侧无上下裁剪")


def check_cube(host):
    from PySide6.QtGui import QPainter

    class SolidPanel(QWidget):
        def paintEvent(self, event):
            painter = QPainter(self)
            painter.fillRect(self.rect(), self.color)
            painter.end()

    cube = P.CubeRotator(parent=host)
    colors = [QColor(T("color.primary")), QColor(T("color.success"))]
    for adopt, color in zip((cube.setFrontWidget, cube.setSideWidget), colors):
        panel = SolidPanel(cube)
        panel.color = color
        adopt(panel)
    cube.resize(301, 175)
    cube.show()
    for turn in range(2):
        motion = cube.rotate(duration=1000)
        previous = 0
        for percent in range(0, 101, 5):
            motion.setCurrentTime(10 * percent)
            frame = cube.grab().toImage()
            n = frame.width()
            y = frame.height() // 2
            row = [frame.pixelColor(x, y) for x in range(n)]
            first, second = row.count(colors[turn]), row.count(colors[1 - turn])
            assert second >= previous - 2 and first + second >= n - 4, (percent, first, second, n)
            if percent == 50:
                assert abs(first - second) <= 3 and row[n // 4] == colors[turn]
                assert row[n * 3 // 4] == colors[1 - turn]
            previous = second
        assert previous >= n - 2 and cube.face() == 1 - turn
    cube.hide()
    cube.deleteLater()
    print("[通过] 立方体往返时两面共用一条竖棱，中间帧各占一半")


def check_strip(host):
    from shiboken6 import isValid
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton

    def layout():
        for _ in range(6):
            QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    strip = P.HorizontalScrollStrip(["甲乙丙", "丁戊己", "庚辛壬", "癸"],
                                    step=0.5, autoplay=False, parent=host)
    strip.resize(170, 60)
    strip.show()
    layout()
    strip._paused = False
    sb = strip.horizontalScrollBar()
    first, duplicate = strip._chips[0], strip._copies[0]
    span = abs(duplicate.x() - first.x())
    assert 0 < span == strip._copy_span <= sb.maximum()
    for i in range(1, 13):
        strip._advance(0, 0)
        assert sb.value() == i // 2
    strip._step = 1.5
    for _ in range(span * 2):
        strip._advance(0, 0)
    assert sb.value() == 6
    sb.setValue(span - 1)
    strip._advance(0, 0)
    assert sb.value() == 0
    strip.resize(span + 48, 60)
    layout()
    assert sb.maximum() == 0 and not duplicate.isVisible()
    strip.resize(170, 60)
    layout()
    assert sb.maximum() >= span and duplicate.isVisible()
    strip.hide()
    strip.deleteLater()

    buttons = [QPushButton(str(i), host) for i in range(6)]
    for button in buttons:
        button.setFixedWidth(94)
    calls = []
    buttons[0].clicked.connect(lambda: calls.append(True))
    strip = P.HorizontalScrollStrip(buttons, step=1, autoplay=False, parent=host)
    strip.resize(200, 60)
    strip.show()
    layout()
    for i in range(4):
        strip.addItem(str(i))
        layout()
        assert all(isValid(w) and w.isVisible() for w in buttons)
        assert strip._layout.count() == strip.items()
    strip._paused = False
    sb = strip.horizontalScrollBar()
    last = sb.maximum()
    assert last > 0
    for _ in range(last):
        strip._advance(0, 0)
    assert sb.value() == last
    strip._advance(0, 0)
    assert sb.value() == 0
    QTest.mouseClick(buttons[0], Qt.LeftButton)
    assert calls == [True]
    strip.hide()
    strip.deleteLater()
    print("[通过] 横滚条带小数步进、循环边界、宽窄切换和原按钮事件")


def check_reveal(host):
    from PySide6.QtWidgets import QVBoxLayout

    def make_content():
        container = QWidget(host)
        layout = QVBoxLayout(container)
        labels = []
        for i in range(10):
            label = QLabel(str(i), container)
            label.setFixedHeight(48)
            layout.addWidget(label)
            labels.append(label)
        labels[1].hide()
        keep = labels[3].sizePolicy()
        keep.setRetainSizeWhenHidden(True)
        labels[3].setSizePolicy(keep)
        return container, labels

    def flush():
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QApplication.processEvents()

    content, labels = make_content()
    reveal = P.ScrollReveal(content, parent=host)
    reveal.resize(260, 168)
    reveal.show()
    flush()
    reveal.refresh()
    count = len(reveal._fades)
    assert 0 < count < len(labels)
    for _ in range(40):
        reveal.refresh()
    assert len(reveal._fades) == count == len(content.findChildren(P._SnapshotOverlay))
    labels[0].deleteLater()
    flush()
    reveal.refresh()
    assert labels[0] not in reveal._revealed
    reveal.verticalScrollBar().setValue(reveal.verticalScrollBar().maximum())
    content, labels = make_content()
    reveal.setContent(content)
    flush()
    reveal.refresh()
    assert all(c in labels for c in reveal._pre_hidden)
    reveal.verticalScrollBar().setValue(reveal.verticalScrollBar().maximum())
    for _, anim in list(reveal._fades.values()):
        anim.setCurrentTime(anim.duration())
    flush()
    assert not reveal._pre_hidden and not reveal._fades
    assert [i for i, label in enumerate(labels) if label.isHidden()] == [1]
    assert [i for i, label in enumerate(labels) if label.sizePolicy().retainSizeWhenHidden()] == [3]
    reveal.hide()
    reveal.deleteLater()
    print("[通过] 渐显不重复捕获自身，换页、删除和完成后恢复原布局与显隐")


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
        check_resume(host)
        check_timers(host)
        check_minimize(host)
        check_reveal(host)
        check_strip(host)
        check_cube(host)
        check_projection(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
