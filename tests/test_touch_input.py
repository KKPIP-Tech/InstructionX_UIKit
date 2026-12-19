# -*- coding: utf-8 -*-
"""以 Qt 合成触屏验证实际命中、操作结果和密度往返。"""

from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QObject, QParallelAnimationGroup, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget

from InstructionX_UIKit import DENSITY_PROFILES, DensityManager, ThemeManager
from InstructionX_UIKit.components import Rating, SegmentedControl, Slider
from tests.perf.qt_window_check import checked_callbacks


class TouchProbe(QObject):
    """在 Qt 将触摸序列分派给控件之前计数，排除直接调用槽函数的情况。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.starts = self.moves = self.ends = self.extra_fingers = 0
        self.device = QTest.createTouchDevice()
        parent.windowHandle().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.TouchBegin:
            if event.pointCount() == 1:
                self.starts += 1
            else:
                self.extra_fingers += 1
        elif event.type() == QEvent.TouchUpdate:
            self.moves += 1
        elif event.type() == QEvent.TouchEnd:
            self.ends += 1
        return False

    def tap(self, widget, point):
        root = self.parent()
        assert widget.rect().contains(point), (widget, point, widget.rect())
        dest = widget.mapTo(root, point)
        assert root.rect().contains(dest)
        before = (self.starts, self.ends)
        QTest.touchEvent(root, self.device).press(0, dest, root).commit()
        QTest.qWait(10)
        QTest.touchEvent(root, self.device).release(0, dest, root).commit()
        QTest.qWait(10)
        assert (self.starts, self.ends) == (before[0] + 1, before[1] + 1)

    def drag_slider(self, widget, points):
        root = self.parent()
        sequence = QTest.touchEvent(root, self.device)
        before = (self.starts, self.moves, self.ends)
        log = []
        for i, point in enumerate(points):
            assert widget.rect().contains(point)
            target = widget.mapTo(root, point)
            action = sequence.press if i == 0 else sequence.move
            if i == len(points) - 1:
                action = sequence.release
            action(0, target, root).commit()
            QTest.qWait(5)
            log.append((widget.value(), widget.isSliderDown()))
        assert (self.starts, self.moves, self.ends) == (
            before[0] + 1, before[1] + len(points) - 2, before[2] + 1)
        assert [down for _, down in log] == [True] * (len(points) - 1) + [False]
        return [value for value, _ in log]


def check_sliders(root, probe, density, horizontal, vertical):
    for slider in (horizontal, vertical):
        along_x = slider is horizontal
        assert (slider.height() if along_x else slider.width()) == 44
        slider.setTracking(True)
        slider.setRange(0, 100)
        for rtl in (False, True):
            slider.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            for reverse in (False, True):
                slider.setInvertedAppearance(reverse)
                inverted = reverse != rtl if along_x else not reverse
                for edge in (1, 42):
                    slider.setValue(100 if inverted else 0)
                    points = [QPoint(t, edge) if along_x else QPoint(edge, t)
                              for t in (6, 44, 88, 132, 176, 213, 219)]
                    values = probe.drag_slider(slider, points)
                    if inverted:
                        values = [100 - value for value in values]
                    assert values[0] == 0 and values[-1] == 100
                    assert values == sorted(values) and len(set(values)) >= 6, values
        slider.setLayoutDirection(Qt.LeftToRight)
        slider.setInvertedAppearance(False)

    slider = horizontal
    slider.setRange(0, 100000)
    for value in (0, 1, 437, 4499, 8045, 15271, 48419, 100000):
        slider.setValue(value)
        opt = QStyleOptionSlider()
        slider.initStyleOption(opt)
        handle = slider.style().subControlRect(
            QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, slider)
        probe.tap(slider, QPoint(handle.center().x(), 2))
        assert slider.value() == value
    slider.setRange(0, 100)
    slider.setValue(0)
    slider.setTracking(False)
    changes = []
    connection = slider.valueChanged.connect(changes.append)
    try:
        values = probe.drag_slider(slider, [QPoint(t, 1) for t in (42, 80, 120, 150, 201, 219)])
        assert changes == [100] and values == [0, 0, 0, 0, 0, 100]
    finally:
        slider.disconnect(connection)
    probe.tap(slider, QPoint(109, 42))
    assert slider.value() == 50

    def at(pixel):
        return slider.mapTo(root, QPoint(pixel, 1))

    for action in ("hide", "disable", "cancel", "compact"):
        slider.setValue(20)
        seq = QTest.touchEvent(root, probe.device)
        seq.press(0, at(48), root).commit()
        seq.move(0, at(178), root).commit()
        QTest.qWait(10)
        assert slider.isSliderDown() and slider.value() == 20 and slider.sliderPosition() > 65
        if action == "hide":
            slider.hide()
        elif action == "disable":
            slider.setDisabled(True)
        elif action == "compact":
            density.apply("compact")
        else:
            QApplication.sendEvent(slider, QEvent(QEvent.TouchCancel))
        assert not slider.isSliderDown() and slider.value() == slider.sliderPosition() == 20
        seq.release(0, at(217), root).commit()
        slider.setEnabled(True)
        slider.show()
        density.apply("touch")
        root.adjustSize()
        QTest.qWait(15)

    slider.setTracking(True)
    slider.setValue(50)
    seq = QTest.touchEvent(root, probe.device)
    # 第二指编号更小，部分 Qt 版本会在加入时再次产生多点 TouchBegin。
    seq.press(8, at(109), root).commit()
    seq.stationary(8).press(2, at(64), root).commit()
    seq.move(8, at(142), root).move(2, at(34), root).commit()
    assert slider.isSliderDown() and slider.value() > 50
    seq.release(8, at(142), root).stationary(2).commit()
    old = slider.value()
    assert not slider.isSliderDown()
    seq.move(2, at(165), root).commit()
    seq.release(2, at(214), root).commit()
    assert old == slider.value() and not slider.isSliderDown()
    density.apply("standard")
    root.adjustSize()
    QApplication.processEvents()
    assert not slider.testAttribute(Qt.WA_AcceptTouchEvents)
    assert slider.height() == vertical.width() == 28
    slider.setValue(0)
    QTest.mousePress(slider, Qt.LeftButton, pos=QPoint(6, 14))
    QTest.mouseMove(slider, QPoint(120, 14))
    QTest.mouseRelease(slider, Qt.LeftButton, pos=QPoint(120, 14))
    assert 45 < slider.value() < 65
    density.apply("touch")
    root.adjustSize()
    QTest.qWait(20)


def check_segments(control, probe, density):
    assert min(control._item_widths()) >= DENSITY_PROFILES["touch"].hit_target
    changes = []
    link = control.currentChanged.connect(changes.append)
    try:
        control.set_current(0, animate=False, emit=False)
        for index in (1, 2, 0):
            rect = control._item_rects()[index]
            probe.tap(control, QPoint(int(rect.left()) + 1, 1))
            assert control.current() == index
            probe.tap(control, QPoint(int(rect.right()) - 1, control.height() - 1))
            assert control.current() == index
        control.set_item_enabled(1, False)
        probe.tap(control, control._item_rects()[1].center().toPoint())
        assert control.current() == 0 and changes == [1, 2, 0], changes
        control.set_item_enabled(1, True)
        control.set_current(2)
        for key in ("compact", "standard", "touch", "standard", "compact", "touch"):
            density.apply(key)
            QTest.qWait(10)
            assert control.sizeHint().height() == control.height()
            assert control._thumb_target(2) == (control._thumb_x, control._thumb_w)
        QTest.qWait(240)
        assert control._thumb_target(2) == (control._thumb_x, control._thumb_w)
        assert len(control.findChildren(QParallelAnimationGroup)) == 1
    finally:
        control.disconnect(link)


def check_rating(rating, probe, density):
    side = DENSITY_PROFILES["touch"].hit_target
    assert rating.sizeHint().toTuple() == (5 * side, side)
    rating.set_read_only(False)
    for half in (False, True):
        rating.set_allow_half(half)
        for index in range(5):
            for edge in (1, side - 1):
                probe.tap(rating, QPoint(side * index + edge, edge))
                expected = index + (0.5 if half and edge < side / 2 else 1)
                assert rating.value() == expected, (index, expected, rating.value())
        rating.set_star_size(14)
        assert rating.height() == side and rating.sizeHint().width() == 5 * side
    rating.set_read_only(True)
    probe.tap(rating, QPoint(2, 4))
    assert rating.value() == 5
    density.apply("standard")
    QApplication.processEvents()
    assert rating.height() == DENSITY_PROFILES["standard"].control_height
    assert rating.sizeHint().width() == 5 * rating.star_size() + 4 * rating._gap
    rating.set_star_size(None)
    density.apply("touch")
    QApplication.processEvents()


def main():
    app = QApplication.instance() or QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    root = QWidget()
    root.setAttribute(Qt.WA_ShowWithoutActivating)
    layout = QVBoxLayout(root)
    segments = SegmentedControl(["甲", "乙", "丙"], parent=root)
    layout.addWidget(segments)
    rating = Rating(parent=root)
    layout.addWidget(rating)
    horizontal = Slider(parent=root)
    vertical = Slider(Qt.Vertical, parent=root)
    horizontal.setFixedWidth(220)
    vertical.setFixedHeight(220)
    for slider in (horizontal, vertical):
        slider.set_tip_enabled(False)
        layout.addWidget(slider)
    density = DensityManager(root)
    density.apply("touch")
    root.show()
    QTest.qWait(65)
    probe = TouchProbe(root)
    try:
        for name in ("light", "dark"):
            theme.set_mode(name)
            QTest.qWait(25)
            check_segments(segments, probe, density)
            check_rating(rating, probe, density)
            check_sliders(root, probe, density, horizontal, vertical)
        assert probe.starts == probe.ends
        print(f"[通过] 亮暗主题分段、评分、滑块双向拖动与中断，共 {probe.starts} 次 Qt 合成触摸")
    finally:
        root.close()
        root.deleteLater()
        app.processEvents()
    return 0


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
