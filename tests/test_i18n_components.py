# -*- coding: utf-8 -*-
"""自动枚举组件包里的每一种公开 QWidget，核对可见文字、辅助属性、绘制与释放。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


import gc
import inspect
import re

from PySide6.QtCore import QEvent
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QComboBox, QTabWidget
from shiboken6 import isValid
from InstructionX_UIKit import components, retranslate, translation_catalog
from InstructionX_UIKit.i18n import _bindings, _scopes

_LABELS = (
    "text", "toolTip", "windowTitle", "placeholderText", "accessibleName",
    "accessibleDescription", "statusTip", "whatsThis", "prefix", "suffix",
    "specialValueText", "title",
)


def create(cls, host):
    if cls is components.Message:
        return cls(host, "Content")
    if cls is components.Notification:
        return cls(host, "Title", "Content")
    if cls is components.Popconfirm:
        return cls(host, "Confirm?", parent=host)
    return cls(parent=host)


def labels(widget):
    for obj in [widget, *widget.findChildren(QWidget), *widget.findChildren(QAction)]:
        for prop in _LABELS:
            getter = getattr(obj, prop, None)
            if not callable(getter):
                continue
            try:
                value = getter()
            except TypeError:
                # 部分项目视图的 text(index) 需要行号。
                continue
            if isinstance(value, str) and value:
                yield type(obj).__name__ + "." + prop, value
        if isinstance(obj, QComboBox):
            for row in range(obj.count()):
                yield "item", obj.itemText(row)
        if isinstance(obj, QTabWidget):
            for row in range(obj.count()):
                yield "tab", obj.tabText(row)


def check_english(widgets):
    for name, widget in widgets.items():
        for prop, value in labels(widget):
            assert not re.search("[\u3400-\u9fff]", value), (name, prop, value)


def main():
    host = QWidget()
    widgets = {
        name: create(cls, host)
        for name, cls in inspect.getmembers(components, inspect.isclass)
        if not name.startswith("_") and issubclass(cls, QWidget)
    }
    assert len(widgets) >= 70, sorted(widgets)
    # 确认默认语言、随后设置全局、从祖先覆盖及分开清空均无需重建。
    assert widgets["Empty"].description() == "暂无数据"
    button = widgets["Button"]
    for texts, expected in (({"control.button": "确认按钮"}, "未知确认按钮尺寸: 'xl'"),
                            (None, "未知按钮尺寸: 'xl'")):
        set_translations(texts, root=button)
        try:
            button.set_size("xl")
        except ValueError as exc:
            assert str(exc) == expected
        else:
            raise AssertionError("无效尺寸必须被拒绝")
    set_language("en")
    QApplication.processEvents()
    check_english(widgets)
    set_language("zh", root=host)
    assert widgets["Empty"].description() == "暂无数据"
    custom = translation_catalog("en_US")
    set_translations(custom, root=host)
    custom.clear()
    assert widgets["Empty"].description() == "No data"
    # 原生日历月份和星期未写死，由 QLocale 提供。
    set_language("en", root=host)
    check_english(widgets)
    # 验证空文案，包括自绘和不可见路径，日期格式保留有效的 Qt 格式串。
    blank = {key: "" for key in translation_catalog()
             if key not in {"date_picker.format", "time_picker.format"}}
    set_translations(blank, root=host)
    assert widgets["Empty"].description() == ""
    assert widgets["Dialog"].ok_button().text() == ""
    assert widgets["TaskPanel"].title() == ""
    for name, widget in widgets.items():
        if widget.isWindow() or name == "Tour":
            continue
        widget.resize(600, 350)
        assert not widget.grab().isNull(), name
    set_translations(None, root=host)
    set_language(None, root=host)
    retranslate(host)
    check_english(widgets)
    for widget in widgets.values():
        if isValid(widget) and widget.parent() is None:
            delete(widget)
    delete(host)
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    gc.collect()
    set_language(None)
    assert not _bindings and not _scopes
    print(f"[通过] {len(widgets)} 种公开 QWidget 文案、辅助属性、绘制与销毁")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
