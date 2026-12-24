# -*- coding: utf-8 -*-
"""核对输入内容、校验器调用次数和分页状态。"""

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


from PySide6.QtWidgets import QLineEdit, QToolButton

from InstructionX_UIKit.components import (
    Cascader, FilterPanel, FormLayout, Pagination, Transfer, UploadWidget,
)


def main():
    host = QWidget()
    form = FormLayout(host)
    calls = []
    field = QLineEdit()
    row = form.add_row("Name", field, True, lambda value: calls.append(value) or False)
    events = []
    row.validated.connect(events.append)
    assert not row.validate()
    pager = Pagination(total=200, current=3, parent=host)
    pager.set_show_size_changer(True)
    pager.set_show_jumper(True)
    pager._jump_edit.setText("12")
    transfer = Transfer(["甲", "乙"], parent=host)
    transfer.set_target_items(["乙"])
    upload = UploadWidget(parent=host)
    upload.add_files(["甲.txt"])
    picker = Cascader([{"value": 1, "label": "选项"}], parent=host)
    filters = FilterPanel(parent=host)
    filters.set_filter_text("数据")
    set_language("en", root=host)
    assert row.error() == "Name is required" and not calls and events == [False]
    assert filters._label.text() == "Filter" and filters.filter_text() == "数据"
    assert pager.current() == 3 and pager._jump_edit.text() == "12"
    assert pager._total_label.text() == "Total: 200" and pager._jump_labels[1].text() == "of 20"
    assert pager._combo.currentText() == "10 per page" and pager._combo.currentData() == 10
    assert transfer._target_title.text() == "Target" and transfer.target_items() == ["乙"]
    assert upload._pick.text() == "Choose files" and upload.files() == ["甲.txt"]
    assert upload._list.findChild(QToolButton).toolTip() == "Remove"
    assert picker._button.text() == "Select an option"
    assert picker.set_path([1])
    field.setText("test")
    assert not row.validate() and row.error() == "Name is invalid"
    set_translations({"form.invalid": "Invalid: {label}", "pagination.page": "/ {pages}"}, root=host)
    assert row.error() == "Invalid: Name" and events == [False, False]
    pager.set_total(32)
    assert pager._jump_labels[1].text() == "/ 4"
    row.set_error("自定义")
    transfer.set_titles("Source", "")
    filters.set_placeholder_text("Filter")
    set_language("zh", root=host)
    assert calls == ["test"] and row.error() == "自定义"
    assert picker.path() == [1] and picker._button.text() == "选项"
    picker.clear()
    assert picker._button.text() == "请选择"
    assert transfer._target_title.text() == "" and transfer._source_title.text() == "Source"
    assert filters.search_input().placeholderText() == "Filter"

    set_translations({"form.required_marker": "<req> ", "form.invalid": "Check {label}."}, root=row)
    row.label_text = "A < B & C"
    assert "&lt;req&gt;" in row._label_widget.text()
    assert "A &lt; B &amp; C" in row._label_widget.text()
    assert row.error() == "自定义" and calls == ["test"]
    row.validator = lambda _: False
    assert not row.validate() and row.error() == "Check A < B & C."
    row.label_text = "Client"
    assert row.error() == "Check Client."
    set_translations({"form.required_marker": "", "form.invalid": ""}, root=row)
    assert row._label_widget.text() == "Client"
    assert row.error() == "" and row._error_label.isHidden()
    assert calls == ["test"] and not row.validate()

    picker.set_options([{"value": 1, "label": "A", "children": [{"value": 2, "label": "B"}]}])
    assert picker.set_path([1, 2])
    set_translations({"cascader.separator": " > "}, root=picker)
    assert picker._button.text() == "A > B" and picker.path() == [1, 2]
    picker._select([(1, "C"), (2, "D")])
    assert picker._button.text() == "C > D"
    set_translations({"pagination.number": "Page {page}", "pagination.ellipsis": "more"}, root=pager)
    pager.set_total(3000)
    pager.set_current(17)
    assert {"Page 17", "more"} <= {w.text() for w in pager._page_widgets}
    for w in pager._page_widgets:
        assert w.width() >= w.fontMetrics().horizontalAdvance(w.text())
    next(w for w in pager._page_widgets if w.text() == "Page 18").click()
    assert pager.current() == 18 and "Page 19" in {w.text() for w in pager._page_widgets}
    delete(host)
    print("[通过] 不重跑校验器、不重置选择与用户输入，支持分语言模板和显式空文案")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
