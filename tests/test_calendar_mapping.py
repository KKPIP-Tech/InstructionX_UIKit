# -*- coding: utf-8 -*-
"""核对日历表头、网格绘制和原生点击是否指向同一天。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QDate, QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCalendarWidget, QTableView

from InstructionX_UIKit.components import Calendar, DatePicker
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def check_grid(calendar):
    model = calendar.findChild(QTableView).model()
    for week in Qt.DayOfWeek:
        calendar.setFirstDayOfWeek(week)
        for header in (QCalendarWidget.ShortDayNames, QCalendarWidget.NoHorizontalHeader):
            calendar.setHorizontalHeaderFormat(header)
            for numbers in (QCalendarWidget.ISOWeekNumbers, QCalendarWidget.NoVerticalHeader):
                calendar.setVerticalHeaderFormat(numbers)
                rows, columns = model.rowCount(), model.columnCount()
                for month in range(1, 13):
                    calendar.setCurrentPage(2026, month)
                    previous = None
                    for row in range(rows):
                        for column in range(columns):
                            date = calendar.date_at(row, column)
                            if row < rows - 6 or column < columns - 7:
                                assert not date.isValid()
                                continue
                            assert date.day() == model.index(row, column).data(), (
                                week, month, row, column, date)
                            if previous is not None:
                                assert date == previous.addDays(1)
                            previous = date
    print("[通过] 七种周首、四种表头、十二个月共 14112 个日期格与原生模型一致")


def check_clicks(calendar):
    calendar.resize(380, 280)
    calendar.show()
    view = calendar.findChild(QTableView)
    calendar.setSelectedDate(QDate(2026, 6, 1))
    QApplication.processEvents()
    # 月初恰逢周一，第一行显示的是上个月的整周。
    assert calendar.date_at(1, 0) == QDate(2026, 5, 25)
    assert calendar.date_at(2, 0) == calendar.selectedDate()
    image = view.viewport().grab().toImage()
    for row in (1, 2):
        rect = view.visualRect(view.model().index(row, 0))
        sample = QPoint(rect.left() + 7, rect.center().y()) * image.devicePixelRatio()
        assert (image.pixelColor(sample).rgb() == QColor(T("color.primary")).rgb()) == (row == 2)
    for row in range(1, 7):
        for column in range(7):
            calendar.setCurrentPage(2026, 6)
            QApplication.processEvents()
            point = view.visualRect(view.model().index(row, column)).center()
            expected = calendar.date_at(row, column)
            QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=point)
            assert calendar.selectedDate() == expected, (row, column, calendar.selectedDate())
    calendar.close()


def check_popup():
    picker = DatePicker(QDate(2026, 6, 16))
    picker.resize(200, picker.sizeHint().height())
    picker.show()
    QApplication.processEvents()
    QTest.mouseClick(picker, Qt.LeftButton, pos=QPoint(picker.width() - 8, picker.height() // 2))
    QApplication.processEvents()
    calendar = picker.calendar()
    assert calendar.isVisible()
    view = calendar.findChild(QTableView)
    cell = view.visualRect(view.model().index(2, 0))
    assert calendar.date_at(2, 0) == QDate(2026, 6, 1)
    QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=cell.center())
    QApplication.processEvents()
    assert not calendar.isVisible() and picker.date_str() == "2026-06-01"
    picker.close()


def main():
    app = QApplication.instance() or QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    check_grid(Calendar())
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        check_clicks(Calendar())
        check_popup()
        print(f"[通过] {mode} 选中高亮、42 格点击与日期框弹层回填")


if __name__ == "__main__":
    with checked_callbacks():
        main()
