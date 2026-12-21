# -*- coding: utf-8 -*-
"""调用链示例导航、章节定位、切页暂停和恢复。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from demo.main_window import MainWindow
from InstructionX_UIKit.components import TraceWaterfall


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1080, 720)
    window.show()
    window.navigate("trace_waterfall")
    page = window._page_cache["trace_waterfall"]
    w = page.findChild(TraceWaterfall)
    wait_for_scene(lambda: w.isVisible() and w.width() > 600, "示例布局")
    assert not page.horizontalScrollBar().maximum()
    labels = {b.text(): b for b in page.findChildren(QPushButton)}
    assert w.stats().errors == 1 and w.stats().slowest_id == "retry"
    w.set_collapsed("guide", True)
    w.set_collapsed(w.span("draft").parent_id, True)
    w._compact.setCurrentIndex(1)
    labels["定位失败步骤"].click()
    assert not w.is_collapsed("guide")
    assert w.query() == w.span("draft").name and w.position() == w.span("draft").end
    wait_for_scene(lambda: not w._view._tip_box.isEmpty(), "故障详情")
    assert w._view._pinned == "draft" and w._choice is None
    labels["查看全程"].click()
    assert not w.query() and not w._view._pinned and w.position() == w.duration()
    w.replay()
    wait_for_scene(lambda: w.position() > 0.05, "开始回放")
    window.navigate("tokens")
    position = w.position()
    QTest.qWait(100)
    assert position == w.position() and not w._view._frame_timer.isActive()
    window.navigate("trace_waterfall")
    wait_for_scene(lambda: w.position() > position, "恢复回放")
    print("[通过] 章节、筛选、切页和恢复状态")
    delete(window)
    theme.toggle()
    app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
