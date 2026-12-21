# -*- coding: utf-8 -*-
"""Demo 主入口差异编辑器在实际窗口中的分批对比、回滚和页面切换。"""

import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 需要真实桌面检查差异编辑器的实际客户区")
    sys.exit(0)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import main as demo_entry
import numpy as np
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager
from demo.pages.code_editor import DiffDemoPage
from tests.perf.native_screen import read_window_client
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def navigate(window, key):
    window._sidebar.reveal(key)
    button = window._sidebar._items[key]
    assert button.isVisible()
    window._sidebar._scroll.ensureWidgetVisible(button)
    QTest.mouseClick(button, Qt.LeftButton)
    assert window._current == key


def capture(window, editor, views, name):
    """从主窗口客户区核对编辑器实际文字区域和当前差异行的底色。"""
    QTest.qWait(120)
    image = read_window_client(window).convertToFormat(QImage.Format_RGBA8888)
    ratio = image.width() / window.width()
    pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.width(), 4)
    for view in views:
        area = view.text_area()
        viewport = area.viewport()
        point = viewport.mapTo(window, QPoint())
        assert view.isVisible() and area.textCursor().blockNumber() >= 0
        current = editor._hunks[editor.current_hunk()]
        line = current.inline_line if view is editor.inline_editor() else current.side_line
        assert area.textCursor().blockNumber() == line
        y = area.cursorRect().center().y()
        assert 0 < y < viewport.height()
        top, left = round(point.y() * ratio), round(point.x() * ratio)
        height, width = round(viewport.height() * ratio), round(viewport.width() * ratio)
        column = pixels[top:top + height, left:left + width, :3]
        inside = round(y * ratio)
        assert 0 < inside < len(column) and column.shape[1] > 120
        # 取正文尾端的空白区验证整行色块，排除只显示光标、行号或占位底色的情况。
        tail = column[inside, -80:-30].astype(int)
        background = np.median(column[:, -80:-30], axis=(0, 1))
        assert np.max(np.abs(np.median(tail, axis=0) - background)) > 12, name
        text = column[inside - 7:inside + 7, :round(170 * ratio)].astype(int)
        assert np.max(np.ptp(text, axis=1)) > 65, name
    target = ROOT / "tests" / "shots" / f"demo_diff_{name}.png"
    target.parent.mkdir(exist_ok=True)
    assert image.save(str(target))
    print(f"[通过] {name}，{image.width()} × {image.height()}，客户区确认 {len(views)} 栏正文和行底色")


def exercise(window):
    assert QTest.qWaitForWindowExposed(window, 5000)
    navigate(window, "diff_editor")
    page = window._page_cache["diff_editor"]
    sample = page.findChild(DiffDemoPage)
    diff = sample.diff
    QTest.qWait(180)
    assert sample.isVisible() and sample.btn_large.isVisible()
    sample.new_edit.setPlainText("保留的草稿")
    QTest.mouseClick(sample.btn_large, Qt.LeftButton)
    assert diff.is_loading()
    navigate(window, "tokens")
    QTest.qWait(100)
    assert diff.is_loading() and not diff._loader._timer.isActive()
    navigate(window, "diff_editor")
    deadline = time.monotonic() + 15
    while diff.is_loading() and time.monotonic() < deadline:
        QTest.qWait(5)
    assert diff.hunk_count() == 22 and sample._large_active
    page.ensureWidgetVisible(diff, 0, 10)
    capture(window, diff, diff.side_editors(), "side")
    slot = diff.revert_slot()
    assert 0 in slot._btn_rects
    QTest.mouseClick(slot, Qt.LeftButton, pos=slot._btn_rects[0].center())
    assert diff.hunk_count() == 21 and "21 处" in sample.stats_label.text()
    assert sample.new_edit.toPlainText() == "保留的草稿"
    diff.set_view_mode("inline")
    ThemeManager.instance().set_mode("dark")
    QTest.mouseClick(diff._btn_next, Qt.LeftButton)
    assert diff.current_hunk() == 1
    capture(window, diff, (diff.inline_editor(),), "inline")
    QTest.mouseClick(sample.btn_large, Qt.LeftButton)
    assert not diff.is_loading() and diff.new_text() == "保留的草稿"
    assert sample.new_edit.isVisible()
    print("[通过] 切页暂停、还原、导航、暗色内联、返回与输入草稿保护")


def run_entry():
    create = demo_entry.MainWindow
    window = None
    finished = False

    def drive():
        nonlocal finished
        try:
            exercise(window)
            finished = True
        finally:
            QApplication.instance().exit(0 if finished else 1)

    def create_window():
        nonlocal window
        window = create()
        passive(window)
        QTimer.singleShot(0, window, drive)
        return window

    with checked_callbacks(), patch.object(demo_entry, "MainWindow", create_window):
        try:
            result = demo_entry.main()
            assert finished and result == 0, ("入口提前退出", result)
        finally:
            if window is not None:
                dispose(window)


if __name__ == "__main__":
    run_entry()
