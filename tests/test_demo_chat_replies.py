# -*- coding: utf-8 -*-
"""用流式对话 Demo 的发送按钮和气泡操作复核模拟回复的所有权。"""

from pathlib import Path
import os
import sys
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from demo.pages import layout_samples as samples
from demo.pages.layouts import _build_chat_conversation
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


INITIAL = [{"role": "user", "content": "问题"}, {"role": "assistant", "content": "原回答"}]
REPLY = "一二三四五六七八九十 **确认** 新段"
EXTRA = "\n\n**补充**"


def wait_done(view):
    until = time.monotonic() + 3
    while view._reply_timer.isActive() and time.monotonic() < until:
        QTest.qWait(15)
    assert not view._reply_timer.isActive() and not view._replies
    assert [b.view.markdown() for b in view._bubbles] == [row["content"] for row in view.messages()]


def submit(view, text):
    view.input_edit.setPlainText(text)
    view.send_button.click()
    assert not view.input_edit.toPlainText()


def action(view, index, name):
    view._bubbles[index]._action_buttons[name].click()


def exercise(view):
    submit(view, "第一条")
    with patch.object(samples, "CHAT_STREAM_REPLY", REPLY + " 另一个"):
        submit(view, "第二条")
    view._next_chunks()
    action(view, 0, "delete")
    wait_done(view)
    assert [m["content"] for m in view.messages()] == [
        "原回答", "第一条", REPLY, "第二条", REPLY + " 另一个",
    ]
    assert all(st["finished"] is not None for st in view._stats[1:])
    print("[通过] 两条同时生成时删除前面的消息，后续分片和计时仍归属原气泡")

    action(view, 0, "regenerate")
    view._next_chunks()
    action(view, 0, "regenerate")
    action(view, 0, "continue")
    action(view, 0, "continue")
    wait_done(view)
    assert view.messages()[0]["content"] == REPLY + EXTRA
    assert view._bubbles[0].view.toPlainText().endswith("补充")
    action(view, 0, "continue")
    assert view.messages()[0]["content"] == REPLY + EXTRA * 2
    print("[通过] 连续重新生成只保留新回复，生成期间的继续请求只在尾部追加一次")

    submit(view, "删除中间")
    submit(view, "保留")
    action(view, -3, "delete")
    wait_done(view)
    assert [m["content"] for m in view.messages()][-3:] == ["删除中间", "保留", REPLY]
    submit(view, "替换")
    view.update_message(len(view.messages()) - 1, "改为手动输入")
    wait_done(view)
    submit(view, "清空")
    view.set_messages(INITIAL)
    QTest.qWait(100)
    wait_done(view)
    assert [m["content"] for m in view.messages()] == ["问题", "原回答"]
    print("[通过] 删除生成中消息、替换回复或重置整个会话不会遗留定时回调")

    bubble = view._bubbles[1]

    def remove():
        bubble.view.disconnect(connection)
        action(view, 1, "delete")

    connection = bubble.view.textChanged.connect(remove)
    action(view, 1, "regenerate")
    wait_done(view)
    assert len(view.messages()) == 1
    print("[通过] 清空旧文档时回调同步删除，模拟任务同步取消")


def verify_activity(host, chat):
    for mode in ("切页", "最小化", "停用后还原", "隐藏时重生成"):
        chat.set_messages(INITIAL)
        if mode == "隐藏时重生成":
            chat.hide()
            action(chat, 1, "regenerate")
        else:
            submit(chat, mode)
            chat._next_chunks()
            if mode == "切页":
                chat.hide()
            elif mode == "最小化":
                host.showMinimized()
                chat.hide()
                chat.show()
                assert host.isMinimized()
            else:
                chat.on_ui_deactivated()
                host.showMinimized()
                host.showNormal()
        paused = chat.messages()[-1]["content"]
        assert paused == ("" if mode == "隐藏时重生成" else REPLY[:6])
        assert not chat._reply_timer.isActive()
        QTest.qWait(175)
        assert chat.messages()[-1]["content"] == paused and not chat._reply_timer.isActive()
        if mode == "最小化":
            host.showNormal()
        elif mode == "停用后还原":
            chat.on_ui_activated()
        else:
            chat.show()
        assert chat._reply_timer.isActive()
        wait_done(chat)
        assert chat.messages()[-1]["content"] == REPLY and chat._stats[-1]["finished"] is not None
        print("[通过]", mode, "停止模拟，再次可见且激活时从原位置完成")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with (checked_callbacks(), patch.object(samples, "CHAT_MESSAGES", INITIAL),
          patch.object(samples, "CHAT_STREAM_REPLY", REPLY),
          patch.object(samples, "CHAT_STREAM_CONTINUE", EXTRA)):
        host = QWidget()
        passive(host)
        host.setWindowTitle("UIKit 对话示例检查")
        chat = _build_chat_conversation()
        QVBoxLayout(host).addWidget(chat)
        host.resize(720, 560)
        host.show()
        try:
            QTest.qWait(65)
            exercise(chat)
            verify_activity(host, chat)
        finally:
            dispose(host)
