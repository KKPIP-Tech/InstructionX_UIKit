# -*- coding: utf-8 -*-
"""主导航中的日志和任务演示，核对状态与计时器归属。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from demo.pages import USAGE
from demo.pages.activity import LogExample, TaskExample
from InstructionX_UIKit.theme import ThemeManager


def check_log(window):
    assert "LogViewer" in USAGE["log_viewer"]
    window.navigate("log_viewer")
    QApplication.processEvents()
    example = window._page_cache["log_viewer"].findChild(LogExample)
    viewer = example.viewer
    assert viewer.isVisible() and viewer.line_count() == 12 and viewer.isReadOnly()
    example.search.setText("警告")
    assert viewer.filter_text == "警告" and "匹配 2 行" in example.status.text()
    for _ in range(5):
        example.append_button.click()
    assert viewer.line_count() == 48 and viewer.toPlainText().startswith("00025")
    assert "匹配 8 行" in example.status.text() and "已裁剪 24 行" in example.status.text()
    example.follow.click()
    assert not viewer.auto_scroll
    example.search.clear()
    example.follow.click()
    assert viewer.auto_scroll and viewer.filter_text == ""
    appended = QSignalSpy(viewer.line_appended)
    example.play_button.click()
    assert appended.wait(3000) and example._timer.isActive()
    window.navigate("tokens")
    QApplication.processEvents()
    assert not example._timer.isActive()
    window.navigate("log_viewer")
    QApplication.processEvents()
    assert example._timer.isActive()
    window.showMinimized()
    QApplication.processEvents()
    assert not example._timer.isActive()
    window.showNormal()
    QApplication.processEvents()
    assert example._timer.isActive()
    example.clear_button.click()
    assert not example._timer.isActive() and not viewer.line_count()
    assert "已裁剪 0 行" in example.status.text()
    print("[通过] 独立日志页的筛选、保留上限、滚动、切页和最小化")


def check_tasks(window):
    assert "TaskPanel" in USAGE["task_panel"]
    window.navigate("task_panel")
    QApplication.processEvents()
    example = window._page_cache["task_panel"].findChild(TaskExample)
    tasks = example.panel
    assert tasks.isVisible() and tasks.max_tasks == len(tasks.tasks()) == 3
    assert tasks.task("format").progress == 25 and tasks.task("preview").status == "pending"
    assert tasks._rows["format"]._status.text() == "进行中"
    example.error_button.click()
    assert tasks.task("format").status == "error" and not example.error_button.isEnabled()
    assert example.advance_button.text() == "重试"
    example.advance_button.click()
    assert tasks.task("format").progress == 25 and tasks.task("format").status == "running"
    for expected in (50, 75, 100):
        example.advance_button.click()
        assert tasks.task("format").progress == expected
    assert all(item.status == "success" for item in tasks.tasks())
    assert not example.advance_button.isEnabled() and not example.cancel_button.isEnabled()
    example.reset_button.click()
    example.cancel_button.click()
    assert tasks.task("format").status == tasks.task("preview").status == "canceled"
    assert tasks.task("read").status == "success"
    example.clear_button.click()
    assert not tasks.tasks() and tasks._empty.isVisible()
    assert not example.clear_button.isEnabled()
    example.reset_button.click()
    assert tasks.task("format").progress == 25 and not tasks._empty.isVisible()
    print("[通过] 任务页显示中文状态，重试保留原进度，取消、清空和重置可重复操作")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.show()
    try:
        check_log(window)
        check_tasks(window)
    finally:
        window.close()
        app.processEvents()


if __name__ == "__main__":
    main()
