# -*- coding: utf-8 -*-
"""预算滑块组的拖动、限制、实际读数及信号一致性。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit.components.budget_slider import BudgetSliderGroup, BudgetSpec
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState
from tests.perf.qt_window_check import checked_callbacks


def check_drag(host):
    group = BudgetSliderGroup(specs=[BudgetSpec("甲", value=25), BudgetSpec("乙", value=50)],
                              cap=90, parent=host)
    group.resize(620, 315)
    group.show()
    QApplication.processEvents()
    slider = group.row(0).slider
    slider.setFocus()
    bounds, presses, releases = [], [], []
    group.limitReached.connect(bounds.append)
    slider.sliderPressed.connect(lambda: presses.append(True))
    slider.sliderReleased.connect(lambda: releases.append(True))

    def point(value, offset=0):
        return QPoint(round(slider._pos(value)) + offset, slider.height() // 2)

    for value in range(101):
        assert slider._value_at(slider._pos(value)) == value
    for offset in (6, -6):
        QTest.mousePress(slider, Qt.LeftButton, pos=point(25, offset))
        assert slider.isSliderDown() and slider.value() == 25
        QTest.mouseMove(slider, point(30, offset))
        assert slider.value() == 30
        QTest.mouseRelease(slider, Qt.LeftButton, pos=point(25, offset))
        assert not slider.isSliderDown() and slider.value() == 25
    QTest.mouseDClick(slider, Qt.RightButton, pos=point(10))
    assert slider.value() == 25
    QTest.mousePress(slider, Qt.LeftButton, pos=point(25))
    for value in range(25, 90):
        QTest.mouseMove(slider, point(value))
        assert group.values() == [min(40, value), 50]
        assert slider.wall_units() == 40
    QTest.mouseRelease(slider, Qt.LeftButton, pos=point(95))
    assert bounds == [0] and group.total == group.cap
    slider._anim.setCurrentTime(1)
    flash = slider.grab().toImage()
    slider._anim.setCurrentTime(slider._anim.duration())
    still = slider.grab().toImage()
    # 取手柄半径之外的已用轨道，确认预算用尽时闪光仍可见。
    p = point(40, -17)
    x, y = round(p.x() * still.devicePixelRatio()), round(p.y() * still.devicePixelRatio())
    assert flash.pixelColor(x, y) != still.pixelColor(x, y)
    for event in (QEvent.Hide, QEvent.EnabledChange, QEvent.WindowDeactivate, QEvent.UngrabMouse):
        QTest.mousePress(slider, Qt.LeftButton, pos=point(12))
        if event == QEvent.Hide:
            slider.hide()
        elif event == QEvent.EnabledChange:
            slider.setEnabled(False)
        else:
            QApplication.sendEvent(slider, QEvent(event))
        assert not slider.isSliderDown()
        slider.setEnabled(True)
        slider.show()
        QTest.mouseRelease(slider, Qt.LeftButton, pos=point(38))
        assert slider.value() == 12
    slider.setTracking(False)
    QTest.mousePress(slider, Qt.LeftButton, pos=point(24))
    assert slider.sliderPosition() == 24 and slider.value() == 12
    QTest.mouseMove(slider, point(85))
    assert slider.sliderPosition() == 40 and slider.value() == 12
    QApplication.sendEvent(slider, QEvent(QEvent.UngrabMouse))
    QTest.mouseRelease(slider, Qt.LeftButton, pos=point(34))
    assert slider.sliderPosition() == slider.value() == 12
    QTest.mouseClick(slider, Qt.LeftButton, pos=point(31))
    assert slider.sliderPosition() == slider.value() == 31
    assert presses == releases and len(presses) == 9
    group.hide()
    assert slider.get_pulse_level() == 0
    print("[通过] 预算滑块抓取偏移、预算墙、越界反馈、取消与松手提交")


def check_handle_shadow(host):
    group = BudgetSliderGroup(specs=[BudgetSpec("甲", value=40)], parent=host)
    group.resize(540, 180)
    group.show()
    QApplication.processEvents()
    slider = group.row(0).slider
    slider.clearFocus()
    tokens = TokenState.instance()
    spec = T("shadow.sm")
    try:
        for shadow in (spec, dict(blur=48, offset=(-11, 6), color=(10, 20, 35, 153))):
            tokens.set_token("shadow.sm", shadow)
            for pulse in (0, 1):
                slider.set_pulse_level(pulse)
                for value in (slider.minimum(), slider.maximum()):
                    image = QImage(slider.size() * 2, QImage.Format_ARGB32_Premultiplied)
                    image.setDevicePixelRatio(2)
                    image.fill(Qt.transparent)
                    x, y = slider._pos(value), slider.height() / 2
                    painter = QPainter(image)
                    painter.setRenderHint(QPainter.Antialiasing)
                    slider._paint_handle(painter, x, y)
                    painter.end()
                    col = round(x * 2)
                    edge = 0 if value == slider.minimum() else image.width() - 1
                    assert max(image.pixelColor(edge, i).alpha() for i in range(image.height())) <= 1
                    assert image.pixelColor(col, image.height() - 1).alpha() <= 1
                    if not pulse and shadow is spec:
                        start = round(y * 2) + slider._theme.handle_d + 2
                        fade = [image.pixelColor(col, i) for i in range(start, image.height())]
                        alpha = [c.alpha() for c in fade]
                        assert len(set(alpha)) >= 5 and alpha == sorted(alpha, reverse=True)
                        assert max(fade[0].getRgb()[:3]) < 64, "暗色手柄投影出现白边"
    finally:
        tokens.reset_token("shadow.sm")
        group.hide()
        group.deleteLater()
    print("[通过] 手柄投影向外渐隐，最大脉冲与大幅令牌偏移不切断端点")


def check_notifications(host):
    group = BudgetSliderGroup(specs=[BudgetSpec("甲", value=25), BudgetSpec("乙", value=50)],
                              cap=90, parent=host)
    group.show()
    slider = group.row(0).slider
    rows, values, budgets, limits = [], [], [], []
    group.valueChanged.connect(lambda i, value: rows.append((i, value)))
    group.valuesChanged.connect(values.append)
    group.budgetChanged.connect(lambda *args: budgets.append(args))
    group.limitReached.connect(limits.append)
    QTest.keyClick(slider, Qt.Key_Right)
    QTest.keyClick(slider, Qt.Key_Shift)
    assert rows == [(0, 26)] and values == [[26, 50]] and budgets == [(76, 90, 14)]
    QTest.keyClick(slider, Qt.Key_End)
    QTest.keyClick(slider, Qt.Key_End)
    assert group.values() == [40, 50] and rows[-1] == (0, 40)
    assert len(values) == len(budgets) == len(rows) == 2 and limits == [0, 0]
    group.set_values([85, 72])
    assert values[-1] == group.values() == [49, 41] and budgets[-1] == (90, 90, 0)
    assert rows[-2:] == [(0, 49), (1, 41)] and len(values) == 3
    group.set_values([49, 41])
    assert len(values) == len(budgets) == 3
    group.set_cap(28)
    assert group.total == 28 and budgets[-1] == (28, 28, 0)
    assert values[-1] == group.values() and len(values) == 4
    assert all(sum(items) <= 90 for items in values)
    before = group.values()
    try:
        group.set_values([8, float("nan")])
    except ValueError:
        pass
    else:
        raise AssertionError("未拒绝非法数值")
    assert group.values() == before
    group.valueChanged.connect(lambda *_: group.clear())
    group.set_values([7, 10])
    assert not group.rows
    slider.setValue(5)
    assert not group.rows and len(values) == 4
    group.hide()
    print("[通过] 键盘单次通知、批量回填和调整上限只公布最终值，回调中重建安全")


def check_precision(host):
    group = BudgetSliderGroup(specs=[BudgetSpec("甲", value=2),
                                     BudgetSpec("乙", value=3.4, decimals=1)],
                              cap=6, parent=host)
    group.show()
    assert group.summary.total_label.text() == "5.4"
    assert group.remaining == 0.6 and group.row(0).slider.wall_units() == 2
    group.set_value(0, 7)
    assert group.values() == [2, 3.4]
    group.set_value(1, 5)
    assert group.values() == [2, 4] and group.remaining == 0
    group.set_cap(0.95)
    assert group.total <= group.cap and group.summary.cap_label.text() == "/ 0.95"
    group.set_values([1, 0.4])
    assert group.values() == [0, 0.4]
    group.set_cap(0)
    assert group.total == 0 and not group.summary.bar._segments and group.summary.bar._tail == 0
    group.set_cap(None)
    group.set_specs([BudgetSpec("甲", value=2, minimum=1),
                     BudgetSpec("乙", minimum=0.5, value=5.3, decimals=1),
                     BudgetSpec("丙", minimum=0.1, value=1.2, decimals=2)])
    group.set_cap(5)
    before = group.values()
    try:
        group.set_cap(1.5)
    except ValueError:
        pass
    else:
        raise AssertionError("未拒绝低于所有下限之和的上限")
    assert group.values() == before and group.cap == 5
    from random import Random
    rng = Random(20261220)
    for _ in range(120):
        cap = rng.randrange(160, 5000) / 100
        group.set_cap(cap)
        group.set_values([rng.randint(1, 50), rng.randint(5, 600) / 10, rng.randint(10, 5000) / 100])
        assert group.total <= group.cap, (group.values(), group.cap)
        assert round(group.total + group.remaining, 2) == group.cap
        assert float(group.summary.total_label.text()) == group.total
        for row in group.rows:
            slider = row.slider
            assert slider.minimum() <= slider.value() <= slider.wall_units() <= slider.maximum()
            room = (slider.wall_units() - slider.value()) / slider._scale
            assert room <= group.remaining
            assert room + 1 / slider._scale > group.remaining or slider.wall_units() == slider.maximum()
        current = group.values()
        group.set_values(current)
        assert current == group.values()
    group.hide()
    print("[通过] 混合精度行、零上限、无解上限与 120 组固定种子分配和回填")


def check_rebuild(host):
    specs = [BudgetSpec("甲", value=25), BudgetSpec("乙", value=50)]
    group = BudgetSliderGroup(specs=specs, cap=90, parent=host)
    group.show()
    group.add_slider(BudgetSpec("丙", value=40))
    assert group.cap == group.total == 90
    assert all(spec.color is None for spec in specs)
    group.set_specs(specs)
    assert group.cap == 90 and group.total == 75
    original = group.row(1).row_color_hex
    manager = ThemeManager.instance()
    current = manager.mode
    manager.set_mode("light" if current == "dark" else "dark")
    QApplication.processEvents()
    assert group.row(1).row_color_hex != original
    assert group.row(1).slider._label_color.name() == group.row(1).row_color_hex
    manager.set_mode(current)
    for method in (group.add_slider, lambda spec: group.set_specs([spec])):
        try:
            method(BudgetSpec("新行", minimum=100))
        except ValueError:
            pass
        else:
            raise AssertionError("重建时允许累加的下限超过上限")
        assert group.cap == 90 and group.values() == [25, 50]
    group.set_cap(None)
    group.add_slider(BudgetSpec("丁", value=40))
    assert group.cap == 300 and group.total == 115
    group.hide()
    print("[通过] 追加、重建和换肤时的显式上限、自动上限和行颜色")


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.resize(660, 390)
    host.show()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        app.processEvents()
        check_drag(host)
        check_handle_shadow(host)
        check_notifications(host)
        check_precision(host)
        check_rebuild(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
