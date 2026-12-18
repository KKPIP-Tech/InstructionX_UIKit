# -*- coding: utf-8 -*-
"""数据视图关闭重开、模型销毁与共享选区归属。"""

from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication, QEvent, QItemSelectionModel, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication, QTableView
from shiboken6 import delete, isValid

from InstructionX_UIKit.components import DataGrid, TreeTable
from InstructionX_UIKit.theme import ThemeManager


def flush() -> None:
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_reopen(kind) -> None:
    model = QStandardItemModel(1, 2)
    view = kind(model, empty_text="<b>暂无记录</b>")
    view.show()
    flush()
    if kind is DataGrid:
        view.set_frozen_columns([0])
    view.close()
    flush()
    model.removeRows(0, 1)
    view.show()
    flush()
    if kind is DataGrid:
        assert isValid(view._frozen_view)
        assert view.frozen_columns() == (0,)
    assert view._empty_label.isVisible()
    assert view._empty_label.textFormat() == Qt.PlainText
    try:
        view.set_model(object())
    except TypeError:
        pass
    else:
        raise AssertionError("非法模型未被拒绝")
    model.appendRow(QStandardItem("新增记录"))
    flush()
    assert not view._empty_label.isVisible()
    delete(model)
    flush()
    assert view.model() is None
    assert view._empty_label.isVisible()
    for _ in range(20):
        view.setModel(QStandardItemModel(5, 2, view))
        flush()
        assert view.findChildren(QItemSelectionModel) == [view.selectionModel()]
    delete(view)


def check_borrowed_selection(kind) -> None:
    model = QStandardItemModel(2, 2)
    view = kind(model)
    other = QTableView()
    other.setModel(model)
    shared = view.selectionModel()
    other.setSelectionModel(shared)
    view.setModel(QStandardItemModel(1, 3, view))
    flush()
    assert isValid(shared) and other.selectionModel() is shared
    other.selectRow(1)
    assert shared.selectedRows()[0].row() == 1
    external = QItemSelectionModel(view.model(), other)
    view.setSelectionModel(external)
    view.set_model(None)
    flush()
    assert isValid(external)
    delete(other)
    delete(view)


def main() -> int:
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    failures = []
    for kind in (DataGrid, TreeTable):
        for label, callback in (("重开与模型替换", check_reopen),
                                ("保留宿主和共享选区", check_borrowed_selection)):
            try:
                callback(kind)
            except Exception as exc:
                failures.append(label)
                print(f"[失败] {kind.__name__} {label} {exc!r}")
            else:
                print(f"[通过] {kind.__name__} {label}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
