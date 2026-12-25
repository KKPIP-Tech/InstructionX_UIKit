# -*- coding: utf-8 -*-
"""主 Demo 蓝图的模拟计时与顶层窗口及编辑页可见状态一致。"""

from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def verify(window):
    window.navigate("blueprint")
    page = window._page_cache["blueprint"]
    QTest.qWait(230)
    page.delay_range = (500, 500)
    page.run_all()
    first = page.graph.node(page._order[0])
    assert page._timer.isActive() and first.status == "running"
    window.showMinimized()
    remaining, paused = page._remaining_ms, page._paused_at
    assert paused is not None and remaining >= 0 and not page._timer.isActive()
    # 最小化后 Qt 仍可能给编辑区发送 Show，不能据此恢复模拟。
    page.on_ui_activated()
    page.on_ui_deactivated()
    page.on_ui_activated()
    QTest.qWait(620)
    assert window.isMinimized() and not page._timer.isActive()
    assert (remaining, paused) == (page._remaining_ms, page._paused_at)
    assert first.status == "running" and page._idx == 0
    assert not page.canvas._ui_active and not page.canvas._flow_timer.isActive()
    old_start = page._t0
    window.showNormal()
    deadline = time.monotonic() + 3
    while page._idx == 0 and time.monotonic() < deadline:
        QTest.qWait(25)
    assert page._idx >= 1 and first.status == "done"
    assert page._t0 - old_start > .5
    assert page._paused_at is None and page._remaining_ms is None
    print(f"[通过] 最小化后剩余 {remaining} 毫秒，等待超过整段时长未推进，还原后完成")

    page.reset_run()
    window.showMinimized()
    QTest.qWait(60)
    page.run_all()
    assert page._paused_at is not None and not page._timer.isActive()
    page.section_switch.set_current(1, animate=False)
    window.showNormal()
    QTest.qWait(620)
    assert not page._timer.isActive() and page._idx == 0
    page.section_switch.set_current(0, animate=False)
    assert page._timer.isActive()
    window.navigate("tokens")
    assert not page._timer.isActive()
    window.showMinimized()
    window.showNormal()
    QTest.qWait(70)
    assert not page._timer.isActive()
    window.navigate("blueprint")
    assert page._timer.isActive()
    print("[通过] 在最小化时启动，恢复时仍在其他页或说明区域不会继续模拟")

    window.showMinimized()
    page.reset_run()
    window.showNormal()
    QTest.qWait(180)
    assert not page._timer.isActive() and not page._order
    assert all(node.status == "idle" for node in page.graph.nodes())
    assert page._paused_at is None and page._remaining_ms is None
    print("[通过] 暂停期间重置，恢复后不再启动已结束的节点")


def verify_loading(window):
    """在主 Demo 实测最小化、跨页、缩放与恢复后的生成状态。"""
    page = window._page_cache["blueprint"]

    def wait_until(predicate):
        deadline = time.perf_counter() + 15
        while not predicate() and time.perf_counter() < deadline:
            QTest.qWait(4)
        assert predicate(), page._graph_progress.text()

    def still():
        before = page.graph.revision
        assert page._graph_steps is not None and not page._graph_timer.isActive()
        QTest.qWait(120)
        assert page.graph.revision == before and not page._graph_timer.isActive()

    page.large_graph_button.click()
    wait_until(lambda: page.graph.node("demo-large-node-1") is not None)
    window.showMinimized()
    still()
    page.section_switch.set_current(1, animate=False)
    window.showNormal()
    still()
    page.section_switch.set_current(0, animate=False)
    assert page._graph_timer.isActive()
    wait_until(lambda: len(page.graph.edges()) > 50)
    window.navigate("tokens")
    still()
    window.resize(1360, 830)
    window.navigate("blueprint")
    wait_until(lambda: page._graph_steps is None)
    assert page.canvas.isVisible() and not page._graph_timer.isActive()
    assert len(page.graph.nodes()) == 1000 and len(page.graph.edges()) == 5000
    assert not page.graph.can_undo() and not page.graph.can_redo()
    page.restore_preset_button.click()
    wait_until(lambda: page._graph_steps is None)
    assert len(page.graph.nodes()) == 6 and len(page.graph.edges()) == 9
    print("[通过] 大图建点和连线分别随最小化、切页暂停，恢复并还原示例图")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        host = MainWindow()
        passive(host)
        host.resize(1440, 900)
        host.show()
        try:
            verify(host)
            verify_loading(host)
        finally:
            dispose(host)
