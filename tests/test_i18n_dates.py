# -*- coding: utf-8 -*-
"""验证地区、周首、显示模板与标准日期时间字符串互不干扰。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QDate, QLocale, QTime, Qt
from PySide6.QtWidgets import QApplication, QTableView, QToolButton, QWidget
from shiboken6 import delete

from tests.perf.qt_window_check import checked_callbacks
from InstructionX_UIKit import ThemeManager, set_language, set_translations
from InstructionX_UIKit.components import Calendar, DatePicker, TimePicker


def check_inherited_week_start():
    # 弹层在 DatePicker 已选定地区后才构造，此时给日历设置相同地区不会产生
    # LocaleChange。宿主周首与控件周首不同时也要直接检查原生模型和自绘日期。
    original = QLocale()
    cases = (
        ("en_US", "zh_CN", Qt.Monday, 1),
        ("zh_CN", "en_US", Qt.Sunday, 7),
        ("en_US", "ar_EG", Qt.Saturday, 6),
    )
    try:
        for system, language, first, day in cases:
            QLocale.setDefault(QLocale(system))
            host = QWidget()
            try:
                locale = QLocale(language)
                host.setLocale(locale)
                set_language(language, root=host)
                picker = DatePicker(QDate(2026, 6, 16), parent=host)
                for control in (picker.calendar(), Calendar(parent=host)):
                    control.setCurrentPage(2026, 6)
                    model = control.findChild(QTableView).model()
                    assert control.locale() == locale and control.firstDayOfWeek() == first, (
                        system, language, control.firstDayOfWeek())
                    assert control.date_at(2, 0) == QDate(2026, 6, day)
                    assert model.index(2, 0).data() == day
                set_language(system, root=host)
                assert picker.calendar().firstDayOfWeek() == QLocale(system).firstDayOfWeek()
                picker.calendar().setFirstDayOfWeek(Qt.Wednesday)
                set_language(language, root=host)
                assert picker.calendar().firstDayOfWeek() == Qt.Wednesday
                assert picker.date() == QDate(2026, 6, 16)
            finally:
                delete(host)
    finally:
        QLocale.setDefault(original)
    print("[通过] 宿主与组件地区不同时，独立日历和日期弹层的初始周首、日期格与手动指定保持一致")


def main():
    check_inherited_week_start()
    host = QWidget()
    date = DatePicker(QDate(2026, 6, 1), parent=host)
    time = TimePicker(QTime(16, 15, 21), parent=host)
    calendar = Calendar(host)
    calendar.setSelectedDate(date.date())
    changes = []
    date.dateChanged.connect(changes.append)
    time.timeChanged.connect(changes.append)
    calendar.selectionChanged.connect(lambda: changes.append("日历"))
    for code in ("zh_CN", "en_US", "de_DE", "ar_EG"):
        locale = QLocale(code)
        set_language(code, root=host)
        assert date.locale() == date.calendar().locale() == time.locale() == calendar.locale() == locale
        assert date.calendar().firstDayOfWeek() == calendar.firstDayOfWeek() == locale.firstDayOfWeek()
        assert date.date_str() == "2026-06-01" and time.time_str() == "16:15:21"
        assert calendar.selectedDate() == date.date()
        model = calendar.findChild(QTableView).model()
        for row in range(1, 7):
            for column in range(7):
                assert calendar.date_at(row, column).day() == model.index(row, column).data()
    set_language("en_US", root=host)
    set_translations({"date_picker.format": "dd MMM yyyy", "time_picker.format": "hh:mm AP"}, root=host)
    assert date.text() == "01 Jun 2026" and time.text() == "04:15 PM"
    assert time.time_str() == "16:15:21"
    assert calendar.findChild(QToolButton, "qt_calendar_prevmonth").accessibleName() == "Previous month"
    calendar.setFirstDayOfWeek(Qt.Friday)
    time.setDisplayFormat("HH.mm.ss")
    date.setLocale(QLocale("es_ES"))
    set_language("de_DE", root=host)
    set_translations(None, root=host)
    assert date.locale().name() == "es_ES" and time.displayFormat() == "HH.mm.ss"
    assert calendar.firstDayOfWeek() == Qt.Friday and not changes
    calendar.setLocale(QLocale("fr_FR"))
    set_language(None, root=host)
    assert calendar.locale().name() == "fr_FR"
    calendar.unsetLocale()
    assert calendar.locale().name() == "zh_CN" and calendar.firstDayOfWeek() == Qt.Friday
    for control in (calendar, date.calendar()):
        control.setLocale(QLocale("zh_CN"))
        control.setCurrentPage(2026, 12)
        button = control.findChild(QToolButton, "qt_calendar_monthbutton")
        set_translations({"calendar.month_1": "One", "calendar.month_12": "Year {name}",
                          "calendar.weekday_1": "Mo*", "calendar.weekday_7": ""}, root=control)
        assert button.text() == "Year 十二月" and button.menu().actions()[0].text() == "One"
        control.showNextMonth()
        assert button.text() == "One" and control.yearShown() == 2027
        control.setFirstDayOfWeek(Qt.Sunday)
        model = control.findChild(QTableView).model()
        assert control._header_text(model.index(0, 0)) == ""
        assert control._header_text(model.index(0, 1)) == "Mo*"
        control.setLocale(QLocale("fr_FR"))
        control.showPreviousMonth()
        assert button.text() == "Year décembre"
        set_translations(None, root=control)
        assert button.text() == "décembre" and button.menu().actions()[0].text() == "janvier"
    assert date.date() == calendar.selectedDate() == QDate(2026, 6, 1)
    assert not changes
    delete(host)
    print("[通过] 四个地区的周首、日期映射、用户覆盖、标准字符串与无副作用切换")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
