# -*- coding: utf-8 -*-
"""经 Qt 无障碍接口检查自绘输入控件、焦点顺序、动作和对象寿命。"""

from __future__ import annotations

import gc
import os
from pathlib import Path
import sys
from unittest.mock import patch
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QAccessible, QAccessibleActionInterface, QAccessibleValueChangeEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from InstructionX_UIKit import DensityManager, ThemeManager, set_accessible
from InstructionX_UIKit.components import Rating, SegmentedControl
from InstructionX_UIKit.components import rating as rating_module
from InstructionX_UIKit.desktop import FocusManager
from tests.perf.qt_window_check import checked_callbacks


def dispose(root):
    root.close()
    root.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def check_rating(app):
    root = QWidget()
    layout = QVBoxLayout(root)
    first = QPushButton("之前", root)
    rating = Rating(count=7, value=2.5, allow_half=True, parent=root)
    last = QPushButton("之后", root)
    for widget in (first, rating, last):
        layout.addWidget(widget)
    focus = FocusManager(root)
    focus.set_focus_order((first, rating, last))
    set_accessible(rating, "满意度", "共七星")
    root.show()
    QTest.qWait(40)
    try:
        first.setFocus()
        QTest.keyClick(first, Qt.Key_Tab)
        assert rating.hasFocus() and focus.current_widget is rating
        assert not rating._input.lineEdit().hasSelectedText()
        group = QAccessible.queryAccessibleInterface(rating)
        assert group.childCount() == 1
        control = group.child(0)
        assert control.role() == QAccessible.SpinBox
        assert control.state().focusable and control.state().focused
        assert control.text(QAccessible.Name) == "满意度"
        assert control.text(QAccessible.Description) == "共七星"
        value = control.valueInterface()
        assert value.minimumValue() == 0 and value.maximumValue() == 7
        assert value.currentValue() == 2.5 and value.minimumStepSize() == 0.5

        seen = []
        rating.valueChanged.connect(seen.append)
        QTest.keyClick(app.focusWidget(), Qt.Key_Right)
        assert seen == [3] and value.currentValue() == 3
        QTest.keyClick(app.focusWidget(), Qt.Key_Tab)
        assert last.hasFocus() and focus.focus_previous()
        assert focus.current_widget is rating
        for raw in (4.7, 4.4, 4.5, 6.6, 6.4):
            value.setCurrentValue(raw)
            assert rating.value() == value.currentValue() == round(raw * 2) / 2
        assert seen == [3, 4.5, 6.5], seen
        rating.set_allow_half(False)
        assert value.minimumStepSize() == 1 and value.currentValue() == 6
        rating.set_read_only(True)
        assert control.state().readOnly
        value.setCurrentValue(5)
        assert rating.value() == value.currentValue() == 6
        rating.set_value(5)
        assert value.currentValue() == 5
        rating.set_read_only(False)
        rating.setDisabled(True)
        value.setCurrentValue(0)
        assert value.currentValue() == rating.value() == 5 and control.state().disabled
        assert seen == [3, 4.5, 6.5, 6, 5], seen
        rating.setEnabled(True)
        set_accessible(rating, "复核", "整星")
        assert control.text(QAccessible.Name) == "复核"
        assert control.text(QAccessible.Description) == "整星"
        density = DensityManager(root)
        for mode in ("touch", "compact", "standard"):
            density.apply(mode)
            root.adjustSize()
            QTest.qWait(20)
            assert control.rect() == group.rect()
            assert not control.state().invisible
    finally:
        focus.close()
        dispose(root)


def check_rating_notifications(app):
    """清零、满分和只读边界只通知真实变化，读屏对象为当前焦点控件。"""
    root = QWidget()
    layout = QVBoxLayout(root)
    first = QPushButton("之前", root)
    rating = Rating(value=3.5, allow_half=True, parent=root)
    layout.addWidget(first)
    layout.addWidget(rating)
    root.show()
    QTest.qWait(40)
    events = []

    def record(event):
        assert isinstance(event, QAccessibleValueChangeEvent)
        events.append((event.object(), event.value()))

    try:
        first.setFocus()
        QTest.keyClick(first, Qt.Key_Tab)
        target = app.focusWidget()
        assert target is rating._input and not target.lineEdit().hasSelectedText()
        with patch.object(rating_module, "QAccessible") as api:
            api.isActive.return_value = True
            api.updateAccessibility.side_effect = record
            for key in (Qt.Key_Right, Qt.Key_Home, Qt.Key_Home, Qt.Key_End, Qt.Key_End):
                QTest.keyClick(target, key)
            rating.set_read_only(True)
            QTest.keyClick(target, Qt.Key_Left)
            assert rating.value() == 5
            first.setFocus()
            rating.set_value(3)
            api.isActive.return_value = False
            rating.setFocus()
            rating.set_value(2)
        assert events == [(target, 4), (target, 0), (target, 5)], events
    finally:
        dispose(root)


def check_segments(app):
    root = QWidget()
    layout = QVBoxLayout(root)
    first = QPushButton("之前", root)
    control = SegmentedControl(["日", "周", "月"], current=1, parent=root)
    last = QPushButton("之后", root)
    for widget in (first, control, last):
        layout.addWidget(widget)
    focus = FocusManager(root)
    focus.set_focus_order((first, control, last))
    control.setAccessibleName("时间范围")
    root.show()
    QTest.qWait(40)
    group = QAccessible.queryAccessibleInterface(control)

    def toggle(index):
        item = group.child(index)
        assert item.role() == QAccessible.RadioButton
        item.actionInterface().doAction(QAccessibleActionInterface.toggleAction())
        app.processEvents()

    try:
        assert group.text(QAccessible.Name) == "时间范围" and group.childCount() == 3
        for i, label in enumerate(("日", "周", "月")):
            item = group.child(i)
            assert item.text(QAccessible.Name) == label
            assert bool(item.state().checked) == (i == 1)
        seen = []
        control.currentChanged.connect(seen.append)
        first.setFocus()
        QTest.keyClick(first, Qt.Key_Tab)
        assert control.hasFocus() and group.child(1).state().focused
        group.child(2).actionInterface().doAction(QAccessibleActionInterface.setFocusAction())
        assert group.child(2).state().focused and control.current() == 1
        QTest.keyClick(app.focusWidget(), Qt.Key_Space)
        assert seen == [2] and group.child(2).state().checked
        control.set_item_enabled(1, False)
        toggle(1)
        toggle(2)
        assert seen == [2] and group.child(1).state().disabled
        control.setDisabled(True)
        toggle(0)
        assert seen == [2]
        control.setEnabled(True)
        control.setFocus()
        toggle(0)
        assert seen == [2, 0] and group.child(0).state().focused
        control.set_item_enabled(0, False)
        assert control.hasFocus()
        QTest.keyClick(app.focusWidget(), Qt.Key_Right)
        assert control.current() == 2 and seen == [2, 0, 2]
        control.set_items(["第一项", "最后"], emit=False)
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        assert group.childCount() == 2 and group.child(0).state().checked
        assert control.hasFocus() and seen == [2, 0, 2]
        toggle(1)
        assert control.current_text() == "最后" and seen[-1] == 1

        density = DensityManager(root)
        for mode in ("touch", "standard", "compact"):
            density.apply(mode)
            root.adjustSize()
            QTest.qWait(20)
            for i, rect in enumerate(control._item_rects()):
                actual = group.child(i).rect()
                assert actual.width() == rect.width() and actual.height() == control.height()
                assert actual.left() - group.rect().left() == rect.x()
        for count in (0, 4, 1, 5, 2, 0, 3):
            first.setFocus()
            control.set_items([str(i) for i in range(count)], emit=False)
            control.add_item("追加")
            control.set_current(count, animate=False)
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            assert group.childCount() == count + 1
            QTest.keyClick(first, Qt.Key_Tab)
            assert group.child(count).state().focused and focus.current_widget is control
            QTest.keyClick(app.focusWidget(), Qt.Key_Tab)
            assert last.hasFocus()
            QTest.keyClick(last, Qt.Key_Tab, Qt.ShiftModifier)
            assert control.hasFocus()
            QTest.keyClick(app.focusWidget(), Qt.Key_Tab, Qt.ShiftModifier)
            assert first.hasFocus()
    finally:
        focus.close()
        dispose(root)


def check_lifetime():
    refs = []
    for i in range(60):
        widget = Rating()
        refs.append(weakref.ref(widget))
        child = QAccessible.queryAccessibleInterface(widget).child(0)
        child.valueInterface().setCurrentValue(2)
        widget.deleteLater()
        del child, widget
        if i % 10 == 9:
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    gc.collect()
    assert all(ref() is None for ref in refs)


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        for mode in ("light", "dark"):
            ThemeManager.instance().set_mode(mode)
            check_rating(app)
            check_rating_notifications(app)
            check_segments(app)
        check_lifetime()
    print("[通过] 评分与分段的无障碍接口、动作、禁用、焦点顺序和销毁")


if __name__ == "__main__":
    main()
