# -*- coding: utf-8 -*-
"""按实际像素检查数值、填充长度、方向和中间帧。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import math

from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QProgressBar, QSlider, QStyle, QStyleOptionSlider, QToolTip, QWidget,
)

from InstructionX_UIKit import components as C
from InstructionX_UIKit.theme import T, ThemeManager, set_property
from tests.perf.qt_window_check import checked_callbacks


def check_progress(host):
    primary = QColor(T("color.primary")).rgb()
    for size in ("sm", "md", "lg"):
        bar = C.ProgressBar(size=size, parent=host)
        bar.show()
        for width in (42, 68, 200, 346):
            bar.resize(width, bar.height())
            for reverse in (False, True):
                bar.setInvertedAppearance(reverse)
                counts = []
                for value in range(101):
                    bar.setValue(value)
                    image = bar.grab().toImage()
                    row = image.height() // 2
                    ink = [x for x in range(image.width()) if image.pixelColor(x, row).rgb() == primary]
                    counts.append(len(ink))
                    if value == 50:
                        middle = ink
                assert counts[0] == 0 and counts[-1] > 0
                assert counts == sorted(counts), (size, width, reverse, counts)
                assert max(abs(counts[-1] * i / 100 - n) for i, n in enumerate(counts)) < 2.5
                if reverse:
                    assert middle[-1] == ink[-1]
                else:
                    assert middle[0] == ink[0]
        bar.hide()
    print("[通过] 三档进度条四种宽度正反向逐点测量，百分比位数变化不后退")


def check_circle(host):
    for width, stroke in ((60, 4), (80, 6), (110, 8)):
        circle = C.CircleProgress(width=width, stroke=stroke, parent=host)
        circle.show()
        for value in range(0, 101, 5):
            circle.set_value(value)
            image = circle.grab().toImage()
            center = image.width() / 2
            radius = (width - stroke) * image.devicePixelRatio() / 2
            for step in range(5, 100, 5):
                if abs(step - value) < 5:
                    continue
                angle = math.tau * step / 100
                point = QPoint(int(center + radius * math.sin(angle)),
                               int(center - radius * math.cos(angle)))
                color = image.pixelColor(point)
                token = "color.primary" if step < value else "color.bg.muted"
                expected = QColor(T(token))
                assert max(abs(a - b) for a, b in zip(color.getRgb(), expected.getRgb())) <= 2, (
                    width, step, value, color)
        circle.hide()
    print("[通过] 三种环形进度条从十二点顺时针推进，检查已填和未填弧段")


def check_slider(host):
    for size in ("sm", "md", "lg", None):
        for vertical in (False, True):
            for direction in (Qt.LeftToRight, Qt.RightToLeft):
                for reverse in (False, True):
                    orientation = Qt.Vertical if vertical else Qt.Horizontal
                    if size:
                        sl = C.Slider(size=size, parent=host)
                        sl.setFixedWidth(230)
                        thickness = sl.height()
                        sl.show()
                        sl.setOrientation(orientation)
                        assert sorted([sl.width(), sl.height()]) == [thickness, 230]
                    else:
                        sl = QSlider(orientation, parent=host)
                        sl.resize(28, 230) if vertical else sl.resize(230, 28)
                    sl.setRange(-25, 75)
                    sl.setLayoutDirection(direction)
                    sl.setInvertedAppearance(reverse)
                    sl.show()
                    flipped = bool(vertical or direction == Qt.RightToLeft) != reverse
                    for enabled in (True, False):
                        sl.setEnabled(enabled)
                        for percent in (0, 25, 50, 75, 100):
                            sl.setValue(percent - 25)
                            opt = QStyleOptionSlider()
                            sl.initStyleOption(opt)
                            knob = sl.style().subControlRect(
                                QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, sl)
                            axis = knob.center().y() if vertical else knob.center().x()
                            span = 230 - (knob.height() if vertical else knob.width())
                            expected = 115 + (50 - percent if flipped else percent - 50) * span / 100
                            assert abs(axis - expected) <= 1.5, (axis, expected)
                            image = sl.grab().toImage()
                            dpr = image.devicePixelRatio()
                            for pos in range(12, 222, 8):
                                if abs(pos - axis) < 15:
                                    continue
                                x, y = (sl.width() // 2, pos) if vertical else (pos, sl.height() // 2)
                                token = "color.bg.muted"
                                if (pos < axis) != flipped:
                                    token = "color.primary" if enabled else "color.text.disabled"
                                got = image.pixelColor(round(x * dpr), round(y * dpr))
                                assert got == QColor(T(token)), (
                                    size, vertical, direction, reverse, enabled, percent, pos, got, token)
                    sl.hide()
    print("[通过] 滑块切换方向、反向、禁用及双向排版，手柄两侧逐段核对")

def check_tracking(host):
    slider = C.Slider(value=10, parent=host)
    slider.resize(240, slider.height())
    slider.setTracking(False)
    slider.show()
    opt = QStyleOptionSlider()
    slider.initStyleOption(opt)
    start = slider.style().subControlRect(
        QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, slider).center()
    end = QPoint(180, start.y())
    QTest.mousePress(slider, Qt.LeftButton, pos=start)
    QTest.mouseMove(slider, end)
    assert slider.value() == 10 and slider.sliderPosition() > 65
    assert QToolTip.text() == str(slider.sliderPosition())
    QTest.mouseRelease(slider, Qt.LeftButton, pos=end)
    assert slider.value() == slider.sliderPosition() > 65
    slider.hide()
    print("[通过] 关闭跟踪时按手柄实时位置提示，松手才提交数值")


def check_native_progress(host):
    original = QProgressBar(host)
    original.resize(240, 28)
    original.show()
    original.setValue(25)
    for enabled in (True, False, True):
        original.setEnabled(enabled)
        image = original.grab().toImage()
        y = image.height() // 2
        fill = "color.primary" if enabled else "color.text.disabled"
        track = "color.text.disabled" if enabled else "color.bg.muted"
        assert image.pixelColor(image.width() // 8, y) == QColor(T(fill))
        assert image.pixelColor(image.width() * 7 // 8, y) == QColor(T(track))
    original.setValue(100)
    frame = original.grab().toImage()
    assert frame.pixelColor(frame.width() - 3, frame.height() // 2) == QColor(T("color.primary"))
    original.hide()
    for rtl in (False, True):
        for text in (True, False):
            bar = QProgressBar(host)
            bar.setFormat("%p%")
            bar.setTextVisible(text)
            set_property(bar, "uikProgressInfo", "outside")
            bar.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            bar.resize(240, 28)
            bar.show()
            for enabled in (True, False):
                bar.setEnabled(enabled)
                fill = QColor(T("color.primary" if enabled else "color.text.disabled"))
                for value in (0, 10, 45, 50, 55, 90, 100):
                    bar.setValue(value)
                    image = bar.grab().toImage()
                    dpr = image.devicePixelRatio()
                    split = round((240 - (T("space.12") if text else 0)) * dpr)
                    row = [image.pixelColor(x, image.height() // 2) for x in range(split)]
                    assert abs(row.count(fill) - split * value / 100) < 3, (rtl, enabled, value)
                    if value <= 90:
                        assert QColor(T("color.bg.muted")) in row
                    if text and enabled:
                        ink = QColor(T("color.text.primary"))
                        pixels = [image.pixelColor(x, y) for x in range(split, image.width())
                                  for y in range(image.height())]
                        assert min(abs(c.lightness() - ink.lightness()) for c in pixels) < 50
            bar.hide()
    print("[通过] 原生进度条启用与禁用配色、低值填充和独立百分比文字")


def move_over(widget, point):
    # 原生平台的 QTest.mouseMove 可能合并消息或先发 Enter。
    # 定向投递局部坐标，逐个检查悬停边界，不移动系统光标。
    event = QMouseEvent(QEvent.MouseMove, point.toPointF(), widget.mapToGlobal(point).toPointF(),
                        Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    QApplication.sendEvent(widget, event)


def check_rating(host):
    for size in ("sm", "md", "lg"):
        rating = C.Rating(value=1, allow_half=True, size=size, parent=host)
        rating.resize(rating.sizeHint())
        rating.show()
        QApplication.processEvents()
        events = []
        rating.valueChanged.connect(events.append)
        star, cell = rating.star_size(), rating.star_size() + rating._gap
        mid = rating.height() // 2
        for i in range(5):
            assert rating._value_at(i * cell) == i + 0.5
            assert rating._value_at(i * cell + star / 2) == i + 1
        for k in range(rating.width()):
            assert rating._value_at(k) <= rating._value_at(k + 1)
        point = QPoint(4 * cell + star // 4, mid)
        move_over(rating, QPoint(1, mid))
        move_over(rating, point)
        assert rating._hover == 4.5
        rating.set_value(2.5, animate=False)
        assert rating._hover is None and rating._display == rating.value() == 2.5
        move_over(rating, point + QPoint(1, 0))
        assert rating._hover == 4.5
        QTest.mouseClick(rating, Qt.LeftButton, pos=point)
        QApplication.sendEvent(rating, QEvent(QEvent.Leave))
        assert rating._display == rating.value() == 4.5
        assert events == [2.5, 4.5]

        rating.set_value(1)
        rating._anim.setCurrentTime(rating._anim.duration() // 3)
        previous = rating._display
        assert 1 < previous < 4.5
        rating.set_value(5)
        assert rating._display == previous
        rating.set_value(5, animate=False)
        assert rating._display == 5 and rating._anim.state() == QAbstractAnimation.Stopped
        assert events == [2.5, 4.5, 1, 5]
        move_over(rating, point + QPoint(2, 0))
        rating.set_allow_half(False)
        assert rating._hover is None
        rating.set_value(2)
        rating.setDisabled(True)
        assert rating._display == 2 and rating._hover is None
        image = rating.grab().toImage()
        dpr = image.devicePixelRatio()
        for i in range(5):
            pixel = image.pixelColor(round((cell * i + star / 2) * dpr), round(mid * dpr))
            assert pixel == QColor(T("color.text.disabled" if i < 2 else "color.border"))
        rating.setEnabled(True)
        move_over(rating, point)
        rating.set_read_only(True)
        QTest.mouseClick(rating, Qt.LeftButton, pos=point)
        assert rating._hover is None and rating.value() == 2
        rating.set_read_only(False)
        move_over(rating, QPoint(2, mid))
        rating.set_value(4)
        assert rating._display == 1
        rating.hide()
        assert rating._display == rating.value() == 4 and rating._hover is None
    print("[通过] 评分半星边界、悬停时改值、点选移开、动画中断和禁用读数")


def check_switch(host):
    for size in ("sm", "md", "lg"):
        switch = C.Switch(size=size, parent=host)
        switch.show()
        QApplication.processEvents()
        seen = []
        switch.toggled.connect(seen.append)

        def knob():
            image = switch.grab().toImage()
            y = image.height() // 2
            xs = [x for x in range(4, image.width() - 4)
                  if image.pixelColor(x, y) == QColor(T("color.on.primary"))]
            assert xs
            # 焦点线在外沿，取连续手柄的中位数。
            return xs[len(xs) // 2] / image.devicePixelRatio()

        left = knob()
        QTest.mouseClick(switch, Qt.LeftButton)
        positions = []
        for percent in range(0, 95, 5):
            switch._anim.setCurrentTime(switch._anim.duration() * percent // 100)
            positions.append(knob())
        assert positions == sorted(positions) and len(set(positions)) > 5
        assert abs(positions[-1] - (switch.width() - left)) < 2
        switch.toggle()
        switch._anim.setCurrentTime(switch._anim.duration() // 3)
        previous = knob()
        switch.toggle()
        assert abs(knob() - previous) < 1
        with QSignalBlocker(switch):
            for operation in (lambda: switch.setChecked(False), switch.toggle,
                              lambda: QTest.mouseClick(switch, Qt.LeftButton), switch.click):
                operation()
                assert switch._anim.state() == QAbstractAnimation.Stopped
                assert switch._pos == float(switch.isChecked())
                assert (knob() > switch.width() / 2) == switch.isChecked()
        assert seen == [True, False, True]
        switch.setCheckable(False)
        assert not switch.isChecked() and abs(left - knob()) < 1
        switch.setCheckable(True)
        switch.toggle()
        switch.hide()
        assert switch._pos == 1 and switch._anim.state() == QAbstractAnimation.Stopped
        switch.setChecked(False)
        assert switch._pos == 0
    print("[通过] 开关正向与中途反向的实际手柄位置，静默回填、切页和取消勾选")


def check_segments(host):
    control = C.SegmentedControl(["一", "二二", "第三个选项"], parent=host)
    control.resize(control.sizeHint())
    control.show()
    QApplication.processEvents()
    changes = []
    control.currentChanged.connect(changes.append)
    target = control._item_rects()[2].center().toPoint()
    QTest.mouseClick(control, Qt.LeftButton, pos=target)
    animation = control._anim_group
    animation.setCurrentTime(animation.duration() // 4)
    start = control._thumb_x, control._thumb_w
    assert control._thumb_target(0)[0] < start[0] < control._thumb_target(2)[0]
    assert control._thumb_target(0)[1] < start[1] < control._thumb_target(2)[1]
    QTest.mouseClick(control, Qt.LeftButton, pos=target)
    assert animation.state() == QAbstractAnimation.Running
    assert start == (control._thumb_x, control._thumb_w)
    control.set_current(0)
    assert start == (control._thumb_x, control._thumb_w)
    control.set_current(0, animate=False)
    assert animation.state() == QAbstractAnimation.Stopped
    assert control._thumb_target(0) == (control._thumb_x, control._thumb_w)
    control.set_item_enabled(1, False)
    QTest.keyClick(control, Qt.Key_Right)
    assert changes == [2, 0, 2]
    control.hide()
    assert animation.state() == QAbstractAnimation.Stopped
    assert control._thumb_target(2) == (control._thumb_x, control._thumb_w)
    control.set_current(0)
    control.show()
    assert control._thumb_target(0) == (control._thumb_x, control._thumb_w)
    control.hide()
    print("[通过] 分段滑块在重复选择、反向、显式终止和切页时保持位置与宽度")


def check_spin(host):
    from InstructionX_UIKit.components.spinner import _ARC, _STROKE

    for size in ("sm", "md", "lg"):
        button = C.Button(variant="primary", shape="circle", size=size, loading=True, parent=host)
        for widget in (button, C.Spinner(size=size, parent=host),
                       C.Spinner(size=size, tip="载入中", parent=host)):
            widget.resize(widget.sizeHint())
            widget.show()
            QApplication.processEvents()
            if widget is button:
                button._spin.pause()
                radius = button._arc_diameter() / 2
                color = QColor(T("color.on.primary"))
            else:
                widget.stop()
                radius = (_ARC[size] - _STROKE[size]) / 2
                color = QColor(T("color.primary"))
            cx, cy = widget.width() / 2, T(f"layout.control.h.{size}") / 2
            for deg in range(0, 360, 15):
                if widget is button:
                    button._spin.setCurrentTime(button._spin.duration() * deg // 360)
                else:
                    widget._angle = deg
                image = widget.grab().toImage()
                dpr = image.devicePixelRatio()
                for i in range(4):
                    angle = math.radians(45 + deg + 90 * i)
                    x = int((cx + math.cos(angle) * radius) * dpr)
                    y = int((cy + math.sin(angle) * radius) * dpr)
                    # 零度时缺口位于右下，以后每 90 度依次朝向左下、左上和右上。
                    distance = min(
                        sum(abs(a - b) for a, b in zip(image.pixelColor(x + dx, y + dy).getRgb(),
                                                       color.getRgb()))
                        for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                        if 0 <= x + dx < image.width() and 0 <= y + dy < image.height())
                    assert (distance < 90) == (i != 0), (widget, size, deg, i, distance)
            widget.hide()
    print("[通过] 三档加载按钮与带文案、无文案的指示器按同一圆心和方向旋转")


def main():
    app = QApplication.instance() or QApplication([])
    manager = ThemeManager.instance()
    manager.apply(app)
    host = QWidget()
    host.resize(480, 380)
    host.show()
    for mode in ("light", "dark"):
        manager.set_mode(mode)
        app.processEvents()
        check_progress(host)
        check_native_progress(host)
        check_circle(host)
        check_slider(host)
        check_tracking(host)
        check_rating(host)
        check_switch(host)
        check_segments(host)
        check_spin(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
