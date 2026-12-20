# -*- coding: utf-8 -*-
"""在实际基础控件页操作十个分区，覆盖菜单、输入、选择、数值和五种标准对话框。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QDate, QDateTime, QPoint, Qt, QTime, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QCalendarWidget, QColorDialog, QComboBox,
    QDateEdit, QDateTimeEdit, QDial, QDoubleSpinBox, QFileDialog, QFontComboBox,
    QFontDialog, QGroupBox, QInputDialog, QKeySequenceEdit, QLabel, QLCDNumber,
    QLineEdit, QListWidget, QMainWindow, QMenu, QMenuBar, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QSlider, QSpinBox, QStatusBar, QTableWidget, QTabWidget,
    QTextBrowser, QTextEdit, QTimeEdit, QToolBar, QToolBox, QToolButton, QTreeWidget,
)

from demo.pages.basic_widgets import create_page
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def named(section, cls, name):
    return next(w for w in section.findChildren(cls) if w.text() == name)


def click(widget, point=None):
    assert widget.isVisible()
    QTest.mouseClick(widget, Qt.LeftButton, pos=point or widget.rect().center())
    QApplication.processEvents()


def check_buttons(section):
    for name in ("默认按钮", "主要按钮", "危险按钮", "工具按钮", "带菜单"):
        button = named(section, QAbstractButton, name)
        click(button, QPoint(16, button.height() // 2))
        assert named(section, QLabel, f"已点击「{name}」").isVisible()
    disabled = named(section, QPushButton, "禁用按钮")
    assert not disabled.isEnabled()
    click(disabled)
    assert named(section, QLabel, "已点击「带菜单」").isVisible()
    button = named(section, QToolButton, "带菜单")
    menu = button.menu()
    assert isinstance(menu, QMenu) and len(menu.actions()) == 2
    seen = []

    def choose():
        popup = QApplication.activePopupWidget()
        if popup == menu:
            seen.append(popup.isVisible())
            action = menu.actions()[1]
            QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(action).center())
        if popup and popup.isVisible():
            popup.close()

    QTimer.singleShot(0, button, choose)
    click(button, QPoint(button.width() - 6, button.height() // 2))
    assert seen == [True] and named(section, QLabel, "已选择「菜单项二」").isVisible()


def check_text(section):
    first, second = section.findChildren(QLineEdit)
    assert not second.text() and second.placeholderText()
    rich, plain = section.findChild(QTextEdit), section.findChild(QPlainTextEdit)
    assert "加粗" in rich.toPlainText() and "<b>" not in rich.toPlainText()
    assert plain.document().blockCount() == 2
    for edit in (first, second, rich, plain):
        edit.setFocus()
        edit.selectAll()
        QTest.keyClicks(edit, "abc")
        QTest.keyClick(edit, Qt.Key_Backspace)
        value = edit.text() if isinstance(edit, QLineEdit) else edit.toPlainText()
        assert value == "ab", (edit, value)


def check_numbers(section):
    for cls in (QSpinBox, QDoubleSpinBox):
        spin = section.findChild(cls)
        value = spin.value()
        QTest.keyClick(spin, Qt.Key_Up)
        assert abs(spin.value() - value - spin.singleStep()) < 1e-6
        QTest.keyClick(spin, Qt.Key_Down)
        assert abs(spin.value() - value) < 1e-6
    keys = section.findChild(QKeySequenceEdit)
    keys.setFocus()
    QTest.keyClick(keys, Qt.Key_K, Qt.ControlModifier)
    assert keys.keySequence() == QKeySequence("Ctrl+K"), keys.keySequence().toString()
    for cls in (QDateEdit, QTimeEdit, QDateTimeEdit):
        edit = next(c for c in section.findChildren(cls) if type(c) is cls)
        edit.setDateTime(QDateTime(QDate(2026, 12, 10), QTime(11, 30)))
        edit.setCurrentSection(edit.Section.DaySection if cls is QDateEdit else edit.Section.MinuteSection)
        before = edit.dateTime()
        QTest.keyClick(edit, Qt.Key_Up)
        assert edit.dateTime() == (before.addDays(1) if cls is QDateEdit else before.addSecs(60))


def check_combos(section):
    combo = next(c for c in section.findChildren(QComboBox) if type(c) is QComboBox)
    combo.setFocus()
    QApplication.processEvents()
    combo.showPopup()
    view = combo.view()
    wait_for_scene(view.isVisible, "下拉列表显示")
    click(view.viewport(), view.visualRect(combo.model().index(2, 0)).center())
    wait_for_scene(lambda: combo.currentIndex() == 2 and not view.isVisible(), "选择第三项并关闭列表")
    fonts = section.findChild(QFontComboBox)
    assert fonts.count() > 0
    fonts.setCurrentIndex(0)
    if fonts.count() > 1:
        QTest.keyClick(fonts, Qt.Key_Down)
        assert fonts.currentIndex() == 1
    assert fonts.currentFont().family() and fonts.currentText()


def check_values(section):
    slider, dial = section.findChild(QSlider), section.findChild(QDial)
    progress, lcd = section.findChild(QProgressBar), section.findChild(QLCDNumber)
    for widget, key, value in ((slider, Qt.Key_End, 100), (dial, Qt.Key_Home, 0)):
        QTest.keyClick(widget, key)
        assert slider.value() == dial.value() == progress.value() == lcd.intValue() == value
        assert progress.text() == f"{value}%" and not lcd.checkOverflow(value)


def check_display(section):
    browser = section.findChild(QTextBrowser)
    assert browser.isReadOnly()
    browser.selectAll()
    assert "项目二" in browser.textCursor().selectedText()
    calendar = section.findChild(QCalendarWidget)
    calendar.setSelectedDate(QDate(2026, 6, 1))
    QTest.keyClick(calendar.focusProxy() or calendar, Qt.Key_Right)
    assert calendar.selectedDate() == QDate(2026, 6, 2)


def check_containers(section):
    group = section.findChild(QGroupBox)
    clicks = []
    button = group.findChild(QPushButton)
    button.clicked.connect(lambda: clicks.append(True))
    click(button)
    assert clicks == [True]
    tabs = section.findChild(QTabWidget)
    click(tabs.tabBar(), tabs.tabBar().tabRect(2).center())
    assert tabs.currentIndex() == 2 and tabs.widget(2).isVisible() and not tabs.widget(0).isVisible()
    tools = section.findChild(QToolBox)
    click(named(tools, QAbstractButton, "抽屉二"))
    assert tools.currentIndex() == 1 and tools.widget(1).isVisible() and not tools.widget(0).isVisible()


def check_views(section):
    listing = section.findChild(QListWidget)
    tree = section.findChild(QTreeWidget)
    table = section.findChild(QTableWidget)
    for view, item in ((listing, listing.item(2)), (tree, tree.topLevelItem(1)),
                       (table, table.item(2, 1))):
        click(view.viewport(), view.visualItemRect(item).center())
        assert view.currentItem() == item and item.isSelected()
    QTest.keyClick(tree, Qt.Key_Left)
    assert not tree.currentItem().isExpanded()
    QTest.keyClick(tree, Qt.Key_Right)
    assert tree.currentItem().isExpanded()


def check_window(section):
    win = section.findChild(QMainWindow)
    menus = win.findChild(QMenuBar)
    toolbar = win.findChild(QToolBar)
    status = win.statusBar()
    assert win.findChildren(QStatusBar) == [status] and status.isVisible()
    assert status.currentMessage() == "就绪" and not status.isSizeGripEnabled()
    assert menus.isVisible() and not menus.isNativeMenuBar()
    for top in menus.actions():
        for action in top.menu().actions():
            action.trigger()
            assert status.currentMessage() == f"已触发「{action.text()}」"
    for action in toolbar.actions():
        if not action.isSeparator():
            click(toolbar.widgetForAction(action))
            assert status.currentMessage() == f"已触发「{action.text()}」"


def check_dialogs(section):
    from PySide6.QtGui import QColor

    for cls in (QMessageBox, QFileDialog, QColorDialog, QFontDialog, QInputDialog):
        name = cls.__name__
        button = named(section, QPushButton, name)
        seen = []

        def inspect():
            dialog = QApplication.activeModalWidget()
            if dialog is not None:
                try:
                    seen.append((type(dialog), dialog.windowTitle(), dialog.isVisible(),
                                 dialog.isModal()))
                    if isinstance(dialog, QMessageBox):
                        assert dialog.text() == "这是 QMessageBox 信息对话框。"
                        assert dialog.icon() == QMessageBox.Information
                        assert dialog.standardButtons() == QMessageBox.Ok
                        assert dialog.button(QMessageBox.Ok).isVisible()
                    elif isinstance(dialog, QFileDialog):
                        assert dialog.fileMode() == QFileDialog.ExistingFile
                        assert dialog.acceptMode() == QFileDialog.AcceptOpen
                    elif isinstance(dialog, QColorDialog):
                        assert dialog.currentColor() == QColor(T("color.primary"))
                    elif isinstance(dialog, QInputDialog):
                        assert dialog.inputMode() == QInputDialog.TextInput
                        assert dialog.labelText() == "请输入文本："
                finally:
                    dialog.reject()

        QTimer.singleShot(0, section, inspect)
        click(button)
        assert len(seen) == 1, (name, seen)
        actual, title, visible, modal = seen[0]
        assert actual is cls and visible and modal, (name, seen)
        # macOS 的 QMessageBox 忽略窗口标题，此时仍核对正文、信息图标和可见的确定按钮。
        if not (sys.platform == "darwin" and cls is QMessageBox):
            assert name in title, (name, title)
        assert QApplication.activeModalWidget() is None


def main():
    # 只观察 Qt 自己的窗口并取消，不调用操作系统的文件和字体选择器。
    QApplication.setAttribute(Qt.AA_DontUseNativeDialogs)
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        page = create_page()
        page.resize(1120, 840)
        page.show()
        app.processEvents()
        sections = page.widget().layout()
        for index, check in enumerate((check_buttons, check_text, check_numbers, check_combos,
                                       check_values, check_display, check_containers, check_views,
                                       check_window, check_dialogs), start=1):
            section = sections.itemAt(index).widget()
            page.ensureWidgetVisible(section)
            app.processEvents()
            check(section)
            print(f"[通过] {mode} {section.findChild(QLabel).text()}", flush=True)
        page.close()
        page.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
