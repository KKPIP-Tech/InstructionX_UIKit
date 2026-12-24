# -*- coding: utf-8 -*-
"""逐个核对界面词条、局部覆盖、输入状态和对象销毁。"""

import gc
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import re
from string import Formatter
from PySide6.QtCore import QLocale
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks

from InstructionX_UIKit import retranslate, translation_catalog
from InstructionX_UIKit.components import Empty, TextArea
from InstructionX_UIKit.i18n import _bindings, _scopes


def check_catalog():
    zh = translation_catalog()
    en = translation_catalog("en_US")
    assert zh.keys() == en.keys()
    for key, text in zh.items():
        assert text.strip() and en[key].strip(), key
        assert not re.search("[\u3400-\u9fff]", en[key]), key
        def fields(message):
            return {name for _, name, _, _ in Formatter().parse(message) if name}
        if key == "pagination.page":
            assert fields(en[key]) == {"pages"} and not fields(text)
        else:
            assert fields(text) == fields(en[key]), key
    set_translations(en)
    en.clear()
    assert translate("empty.description") == "No data"
    for values, error in [
        ({"missing.key": ""}, KeyError),
        ({"empty.description": None}, TypeError),
        ({"text_area.count": "{unknown}"}, ValueError),
        ({"text_area.count": "{count.__class__}"}, ValueError),
        ({"text_area.count": "{count:invalid}"}, ValueError),
        ({"text_area.count": "{"}, ValueError),
    ]:
        try:
            set_translations(values)
        except error:
            assert translate("empty.description") == "No data"
        else:
            raise AssertionError(values)
    set_translations(None)
    print(f"[通过] {len(zh)} 条双语模板、覆盖副本、键校验与失败时保留原配置")


def check_cleanup():
    for index in range(12):
        owner = QWidget()
        owner.loop = owner
        owner.child = Empty(parent=owner)
        set_translations({"empty.description": str(index)}, root=owner)
        assert owner.child.description() == str(index)
        del owner
    gc.collect()
    assert not _bindings and not _scopes
    print("[通过] 循环引用的窗口销毁后无残留订阅或动态槽异常")


def check_per_widget():
    first = Empty()
    second = Empty()
    set_translations({"empty.description": "Map {item} → {"}, root=first)
    set_translations({"empty.description": ""}, root=second)
    assert first.description() == "Map {item} → {" and second.description() == ""
    first.set_description("暂无数据")
    set_translations(None, root=first)
    set_language("en", root=first)
    assert first.description() == "暂无数据" and second.description() == ""
    delete(first)
    delete(second)


def check_wrapping():
    def settle():
        for _ in range(6):
            QApplication.processEvents()

    host = QWidget()
    host.resize(330, 290)
    layout = QVBoxLayout(host)
    panel = Empty(parent=host)
    layout.addWidget(panel)
    host.show()
    settle()
    label = panel._desc_label
    short = label.height()
    for raw in ("A long description to wrap by word. " * 7, "标识" * 60, "abc_" * 60):
        host.resize(330, 290)
        set_translations({"empty.description": raw}, root=panel)
        settle()
        narrow = label.height()
        assert panel.description() == raw and narrow >= label.heightForWidth(label.width()) > short
        assert panel.height() >= panel.minimumSizeHint().height()
        host.resize(820, 420)
        settle()
        assert short < label.height() < narrow
    panel.set_title("An example of a longer title for a narrow window")
    host.resize(330, 290)
    settle()
    title = panel._title_label
    assert title.height() >= title.heightForWidth(title.width()) > title.fontMetrics().height()
    panel.hide()
    set_translations(None, root=panel)
    panel.show()
    settle()
    assert label.height() == short
    delete(host)
    print("[通过] 空态长标题、长译文和连续标识符双向折行并保持原值")


def main():
    check_catalog()
    check_wrapping()
    check_per_widget()
    check_cleanup()
    original = QLocale().name()
    root = QWidget()
    child = Empty(parent=root)
    pinned = Empty("暂无数据", parent=root)
    blank = Empty("", parent=root)
    sibling = Empty()
    area = TextArea(show_count=True, parent=root)
    area.setPlainText("汉 abc")
    changes = []
    area.textChanged.connect(lambda: changes.append(True))
    cursor = area.textCursor()
    cursor.setPosition(2)
    area.setTextCursor(cursor)
    set_language(QLocale("en_GB"), root=root)
    assert child.description() == "No data" and sibling.description() == "暂无数据"
    assert pinned.description() == "暂无数据" and blank.description() == ""
    assert area._count_label.text() == "Characters: 5"
    set_translations({"empty.description": "A", "text_area.count": "{count} Zeichen"})
    set_translations({"empty.description": "B"}, root=root)
    set_translations({"empty.description": ""}, root=child)
    assert child.description() == "" and sibling.description() == "A"
    set_translations(None, root=child)
    assert child.description() == "B" and Empty(parent=root).description() == "B"
    child.set_description("B")
    set_translations(None, root=root)
    set_translations(None)
    assert child.description() == "B"
    set_language("fr_FR")
    set_language(None, root=root)
    set_language(None)
    retranslate(root)
    assert area.textCursor().position() == 2 and not changes
    assert area.toPlainText() == "汉 abc" and area._count_label.text() == "5 字"
    assert QLocale().name() == original
    set_translations({"empty.description": "临时"}, root=root)
    delete(root)
    delete(sibling)
    assert not _bindings and not _scopes
    print("[通过] 全局、窗口与控件继承、显式同文与空值、光标、无信号副作用和订阅清理")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
