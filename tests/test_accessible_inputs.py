# -*- coding: utf-8 -*-
"""经 Qt 无障碍接口检查自绘输入控件、焦点顺序、动作和对象寿命。"""

from __future__ import annotations

import gc
import os
from pathlib import Path
import sys
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from InstructionX_UIKit import DensityManager, ThemeManager, set_accessible
from InstructionX_UIKit.components import Rating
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
        check_lifetime()
    print("[通过] 评分无障碍数值、步长、只读、焦点顺序和销毁")


if __name__ == "__main__":
    main()
