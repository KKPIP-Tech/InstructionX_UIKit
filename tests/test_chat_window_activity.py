# -*- coding: utf-8 -*-
"""在对话独立窗口与嵌入式页面核对最小化、宿主停用及恢复顺序。"""

from pathlib import Path
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from InstructionX_UIKit.layouts.chat_conversation import ChatConversation
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def idle(chat):
    assert not chat._render_timer.isActive() and not chat._stats_timer.isActive()
    assert not chat._follow_timer.isActive() and not chat._follow_pending


def minimize(host):
    """等窗口管理器真正收起窗口，避免还原请求被迟到的最小化覆盖。"""
    host.showMinimized()
    deadline = time.monotonic() + 2.5
    while (not host.isMinimized() or host.windowHandle().isExposed()) and time.monotonic() < deadline:
        QTest.qWait(10)
    assert host.isMinimized() and not host.windowHandle().isExposed(), "对话窗口未实际最小化"


def restore(host):
    host.showNormal()
    assert QTest.qWaitForWindowExposed(host, 2500), "对话窗口未实际还原"
    assert not host.isMinimized()


def verify(embedded):
    if embedded:
        host = QWidget()
        chat = ChatConversation(show_input=False, parent=host)
        QVBoxLayout(host).addWidget(chat)
    else:
        chat = host = ChatConversation(show_input=False)
    passive(host)
    host.resize(540, 320)
    host.setWindowTitle("UIKit 对话生命周期验证")
    chat.add_message("assistant", "起始")
    bubble = chat._bubbles[0]
    host.show()
    try:
        assert QTest.qWaitForWindowExposed(host, 2500)
        QTest.qWait(100)
        assert chat.isVisible() and not host.isMinimized()
        with (patch.object(bubble.view, "append_markdown", wraps=bubble.view.append_markdown) as append,
              patch.object(bubble, "set_stats_text", wraps=bubble.set_stats_text) as stats):
            chat.append_to_message(0, " 先到")
            assert chat._render_timer.isActive() and chat._stats_timer.isActive()
            minimize(host)
            QTest.qWait(100)
            assert host.isMinimized()
            idle(chat)
            if embedded:
                # 模拟窗口最小化后，堆叠页面仍能收到迟到的 Show。
                chat.hide()
                chat.show()
            chat.on_ui_activated()
            chat.append_to_message(0, " **后到**")
            QTest.qWait(165)
            chat.finish_message(0)
            finished = chat._stats[0]["finished"]
            assert finished is not None and chat.messages()[0]["content"] == "起始 先到 **后到**"
            idle(chat)
            assert not append.called and not stats.called and bubble.view.markdown() == "起始"
            restore(host)
            QTest.qWait(160)
            assert not host.isMinimized() and chat._stats[0]["finished"] == finished
            append.assert_called_once_with(" 先到 **后到**")
            stats.assert_called_once_with(chat._stats_text(0))
            assert bubble.view.toPlainText() == "起始 先到 后到"
            idle(chat)

            append.reset_mock()
            stats.reset_mock()
            chat.on_ui_deactivated()
            minimize(host)
            chat.append_to_message(0, " 继续")
            restore(host)
            if embedded:
                chat.hide()
                chat.show()
            QTest.qWait(165)
            idle(chat)
            assert not append.called and not stats.called
            chat.on_ui_activated()
            QTest.qWait(100)
            append.assert_called_once_with(" 继续")
            stats.assert_called_once_with(chat._stats_text(0))
            assert bubble.view.markdown() == chat.messages()[0]["content"]
            assert not chat._pending_offsets and not chat._stats_pending

            if embedded:
                append.reset_mock()
                minimize(host)
                chat.hide()
                chat.append_to_message(0, " 再次显示")
                restore(host)
                QTest.qWait(165)
                assert not append.called and not chat.isVisible()
                idle(chat)
                chat.show()
                append.assert_called_once_with(" 再次显示")
                assert bubble.view.markdown() == chat.messages()[0]["content"]
        print("[通过] 对话最小化与宿主停用独立暂停，恢复按消息合并", "嵌入页" if embedded else "独立窗口")
    finally:
        dispose(host)


def verify_first_scroll():
    """记录一轮追加后的每次真实正文绘制，不能先用旧的滚动位置。"""
    from PySide6.QtCore import QEvent, QObject

    chat = ChatConversation(show_input=False)
    passive(chat)
    chat.resize(840, 310)
    chat.add_message("assistant", "起始" + "\n\n准备正文" * 32)
    bar = chat._scroll.verticalScrollBar()
    viewport = chat._bubbles[0].view.viewport()
    draws = []

    class PaintObserver(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Paint:
                draws.append((bar.value(), bar.maximum(), chat._scroll.widget().height()))
            return False

    observer = PaintObserver(chat)
    viewport.installEventFilter(observer)
    try:
        chat.show()
        assert QTest.qWaitForWindowExposed(chat, 2500)
        QTest.qWait(160)
        assert bar.maximum() > 0 and bar.value() == bar.maximum()
        for i in range(12):
            draws.clear()
            previous = bar.maximum()
            chat.append_to_message(0, f"\n\n第 {i} 段正文")
            chat._flush_stream()
            QTest.qWait(70)
            latest = bar.maximum()
            assert latest > previous and bar.value() == latest
            assert draws and all(pos == bound == latest for pos, bound, _ in draws), (i, draws)
        print("[通过] 连续 12 次增高，首次及后续正文绘制均在最新末尾")
    finally:
        dispose(chat)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        if app.platformName().lower() in ("offscreen", "minimal", "minimalegl"):
            print("[跳过] 对话最小化验证需要真实窗口")
        else:
            verify(False)
            verify(True)
            verify_first_scroll()
