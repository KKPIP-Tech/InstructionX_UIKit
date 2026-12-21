# -*- coding: utf-8 -*-
"""调用链示例导航、章节定位、切页暂停和恢复。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPushButton
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from demo.main_window import MainWindow
from demo.pages.trace_waterfall import _TraceTools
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
    assert not w.query() and w.position() == w.span("draft").end
    wait_for_scene(lambda: not w._view._tip_box.isEmpty(), "故障详情")
    assert w._view._pinned == "draft" and w._choice is None
    jump = labels["定位失败步骤"]
    view = w._view
    closed = []
    w.detail_closed.connect(closed.append)
    for dismiss in ("详情", "再次定位", "键盘", "同一行", "搜索", "图例", "切换行", "折叠"):
        assert jump.isChecked() and jump.text() == "取消定位"
        assert view._rows["draft"].emphasis.target == 1
        assert view._rows["guide"].emphasis.target < 0.3
        if dismiss == "详情":
            wait_for_scene(lambda: not view._frame_timer.isActive(), "定位过渡")
            QTest.mouseClick(view, Qt.LeftButton, pos=view._close_box.center().toPoint())
            wait_for_scene(lambda: all(r.emphasis.value == 1 for r in view._rows.values()), "恢复其它行")
        elif dismiss == "再次定位":
            jump.click()
        elif dismiss == "键盘":
            QTest.keyClick(view, Qt.Key_Escape)
        elif dismiss == "同一行":
            QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(96, round(view._layout["draft"].y)))
        elif dismiss == "搜索":
            w.set_query("检索")
            assert w.query() == "检索" and view._rows["map"].emphasis.target == 1
            w.set_query("")
        elif dismiss == "图例":
            w._compact.setCurrentIndex(1)
            assert w._choice == ("group", "调研")
            w._compact.setCurrentIndex(0)
        elif dismiss == "切换行":
            QTest.keyClick(view, Qt.Key_Up)
        else:
            w.set_collapsed("write", True)
        assert not jump.isChecked() and jump.text() == "定位失败步骤"
        assert not w.query() and not view._pinned and not w._choice
        assert all(r.emphasis.target == 1 for r in view._rows.values()), dismiss
        assert w.position() == w.span("draft").end
        jump.click()
    assert closed == ["draft"] * 8
    print("[通过] 取消故障定位的八条路径与手动筛选接管")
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
    tools = page.findChild(_TraceTools)
    labels["查看全程"].click()
    tools.single.click()
    assert len(w.spans()) == 17 and w.position() == w.duration() > 42
    w.seek(4)
    tools._timer.setInterval(80)
    tools.live.click()
    assert len(w.spans()) == 20 and w.position() == 4
    window.navigate("tokens")
    count = len(w.spans())
    QTest.qWait(175)
    assert len(w.spans()) == count and not tools._timer.isActive()
    window.navigate("trace_waterfall")
    wait_for_scene(lambda: not tools.live.isChecked(), "追加结束")
    assert len(w.spans()) == 32 and not tools._timer.isActive()
    assert w.position() == 4 and not tools.single.isEnabled()
    labels["恢复示例"].click()
    assert len(w.spans()) == 16 and w.position() == 42 and tools.single.isEnabled()
    print("[通过] 追加单项、批次、回看、后台暂停和恢复示例")
    delete(window)
    theme.toggle()
    app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
