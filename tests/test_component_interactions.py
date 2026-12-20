# -*- coding: utf-8 -*-
"""逐一检查公开组件在输入、选中、更新或中断后的真实画面与状态。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QAbstractAnimation, QDate, QEvent, QPoint, Qt, QTime
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QTableView, QWidget

from InstructionX_UIKit import components as C
from InstructionX_UIKit.theme import ThemeManager, T
from tests.perf.qt_window_check import checked_callbacks


def flush():
    for _ in range(3):
        QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def complete(widget):
    for anim in widget.findChildren(QAbstractAnimation):
        if anim.state() == QAbstractAnimation.Running and anim.totalDuration() > 0:
            anim.setCurrentTime(anim.totalDuration())
    flush()


class Audit:
    """在同一主题、同一尺寸下比较操作前后完整像素，另以各项断言核对语义。"""

    def __init__(self, host):
        self.host = host
        self.seen = set()

    def open(self, widget, width=310, height=None):
        widget.move(14, 14)
        widget.resize(width, height or max(34, widget.sizeHint().height()))
        widget.show()
        flush()
        complete(widget)
        self.before = widget.grab().toImage()
        assert not self.before.isNull()
        return widget

    def changed(self, widget):
        complete(widget)
        after = widget.grab().toImage()
        name = type(widget).__name__
        assert not after.isNull() and self.before != after, f"{name} 更新后画面未变化"
        self.seen.add(name)
        widget.hide()
        widget.deleteLater()
        flush()


def check_inputs(a):
    h = a.host
    button = a.open(C.Button("执行", parent=h))
    button.set_loading(True)
    assert button.is_loading() and not button.isEnabled()
    a.changed(button)

    icon = a.open(C.IconButton(text="+", accessible_name="增加", parent=h))
    called = []
    icon.clicked.connect(lambda: called.append(True))
    QTest.mouseClick(icon, Qt.LeftButton)
    icon.set_symbol("×")
    assert called == [True] and icon.text() == "×"
    a.changed(icon)

    for cls in (C.CheckBox, C.RadioButton, C.Switch):
        control = a.open(cls(parent=h))
        QTest.keyClick(control, Qt.Key_Space)
        assert control.isChecked()
        a.changed(control)

    line = a.open(C.LineEdit(clearable=True, parent=h))
    QTest.keyClicks(line, "uikit")
    line.set_password_mode(True)
    assert line.text() == "uikit" and line.echoMode() == QLineEdit.Password
    a.changed(line)

    area = a.open(C.TextArea(max_length=5, show_count=True, parent=h))
    QTest.keyClicks(area, "abcdef")
    assert area.count() == 5 and area.toPlainText() == "abcde"
    a.changed(area)

    for cls, step in ((C.SpinBox, 3), (C.DoubleSpinBox, 0.25)):
        spin = a.open(cls(value=2, step=step, parent=h))
        QTest.keyClick(spin, Qt.Key_Up)
        assert spin.value() == 2 + step
        a.changed(spin)

    slider = a.open(C.Slider(parent=h))
    QTest.keyClick(slider, Qt.Key_End)
    assert slider.value() == 100
    a.changed(slider)

    segment = a.open(C.SegmentedControl(["甲", "乙", "丙"], parent=h))
    segment.set_item_enabled(1, False)
    segment.set_current(1)
    assert segment.current() == 0
    segment.set_current(2)
    assert segment.current_text() == "丙"
    a.changed(segment)

    rating = a.open(C.Rating(allow_half=True, parent=h))
    QTest.keyClick(rating, Qt.Key_Right)
    assert rating.value() == 0.5
    a.changed(rating)

    combo = a.open(C.ComboBox(["红", "蓝"], parent=h))
    QTest.keyClick(combo, Qt.Key_End)
    assert combo.currentText() == "蓝"
    a.changed(combo)

    completion = a.open(C.AutoComplete(["甲乙", "乙丙", "丁"], parent=h))
    h.setFocus()
    completion.setText("乙")
    completion.refresh()
    assert completion.completer().completionCount() == 2
    completion.completer().popup().hide()
    a.changed(completion)

    options = [dict(value=1, label="甲", children=[dict(value=2, label="乙")])]
    cascade = a.open(C.Cascader(options, parent=h))
    assert cascade.set_path([1, 2]) and cascade.labels() == ["甲", "乙"]
    a.changed(cascade)

    picker = a.open(C.DatePicker(date=QDate(2024, 2, 28), parent=h))
    assert picker.set_date_str("2024-02-29") and not picker.set_date_str("2025-02-29")
    assert picker.date_str() == "2024-02-29"
    a.changed(picker)
    time = a.open(C.TimePicker(time=QTime(12, 0), parent=h))
    assert time.set_time_str("23:59:59") and not time.set_time_str("25:00:00")
    assert time.time_str() == "23:59:59"
    a.changed(time)

    calendar = C.Calendar(parent=h)
    calendar.setSelectedDate(QDate(2026, 1, 31))
    a.open(calendar, 390, 300)
    QTest.keyClick(calendar.findChild(QTableView), Qt.Key_Right)
    assert calendar.selectedDate() == QDate(2026, 2, 1)
    a.changed(calendar)

    color = a.open(C.ColorPicker(color=T("color.primary"), parent=h))
    color.set_color(T("color.success"))
    assert color.color() == QColor(T("color.success"))
    a.changed(color)

    group = a.open(C.BudgetSliderGroup(specs=[C.BudgetSpec("甲"), C.BudgetSpec("乙")],
                                       cap=40, parent=h), 480, 185)
    group.set_value(0, 25)
    group.set_value(1, 30)
    assert group.total == 40 and group.remaining == 0
    a.changed(group)


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.setGeometry(80, 60, 740, 570)
    host.show()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        flush()
        a = Audit(host)
        check_inputs(a)
        print(f"[通过] {mode} 主题逐项核对 {len(a.seen)} 种组件的行为与画面")
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
