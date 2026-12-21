# -*- coding: utf-8 -*-
"""聊天滚动跟随与事件泵回归（直接运行，不使用 pytest）。"""

import sys
import traceback
from pathlib import Path
# 在公式工作线程启动前加载 mock，避免 Windows 下与 Matplotlib 同时
# 首次导入原生模块，导致最后一项在进入断言前阻塞。
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.layouts.chat_conversation import ChatConversation
from InstructionX_UIKit.components.math_render import MathRenderHub
from InstructionX_UIKit.theme import ThemeManager

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def make_chat():
    chat = ChatConversation(show_input=False)
    chat.add_message("assistant", "初始消息")
    chat.resize(420, 260)
    chat.show()
    app.processEvents()
    return chat


def wait_until(predicate, timeout_ms=2000):
    from time import monotonic
    deadline = monotonic() + timeout_ms / 1000
    while not predicate() and monotonic() < deadline:
        QTest.qWait(5)
    if not predicate():
        raise AssertionError("等待异步状态完成超时")


@check("文档尺寸回调不重入 processEvents")
def _():
    chat = make_chat()
    original = QCoreApplication.processEvents
    calls = []
    QCoreApplication.processEvents = lambda *args: calls.append(args)
    try:
        chat._follow_after_doc_change()
        QTest.qWait(40)
    finally:
        QCoreApplication.processEvents = original
    assert not calls, f"检测到 {len(calls)} 次重入事件泵"
    chat.close()


@check("底部跟随、用户上翻与恢复跟随")
def _():
    chat = make_chat()
    index = 0
    chat.append_to_message(index, "\n\n" + "\n\n".join(
        f"第 {index} 个 Markdown 段落" for index in range(30)))
    bar = chat._scroll.verticalScrollBar()
    wait_until(lambda: bar.maximum() > 0)
    chat._follow_scroll()
    assert bar.value() == bar.maximum()
    bar.setValue(0)
    chat._on_scroll_value(0)
    assert not chat._follow
    chat.append_to_message(index, "后续内容")
    QTest.qWait(40)
    assert bar.value() != bar.maximum()
    bar.setValue(bar.maximum())
    chat._on_scroll_value(bar.maximum())
    assert chat._follow
    chat._follow_after_doc_change()
    QTest.qWait(40)
    assert bar.value() == bar.maximum()
    chat.close()


@check("连续增高的气泡在首帧前对齐底部，上翻阅读时不抢滚动位置")
def _():
    for width in (340, 980):
        chat = make_chat()
        try:
            chat.resize(width, 290)
            QTest.qWait(40)
            bar = chat._scroll.verticalScrollBar()
            for i in range(42):
                chat.append_to_message(0, f"\n\n{i} " + "一些测试的 **分片** 。" * 2)
                chat._flush_stream()
                immediate = bar.maximum(), bar.value()
                assert immediate[0] == immediate[1] and chat._follow
                QTest.qWait(3)
                assert immediate == (bar.maximum(), bar.value()), (width, i, immediate)
            assert bar.maximum() > 0
            bar.setValue(5)
            assert not chat._follow
            chat.append_to_message(0, "\n\n用户正在阅读上一段")
            chat.finish_message(0)
            QTest.qWait(50)
            assert bar.value() == 5 and not chat._follow
            bar.setValue(bar.maximum())
            chat.append_to_message(0, "\n\n继续到底部")
            chat.finish_message(0)
            before = bar.value()
            QTest.qWait(50)
            assert bar.maximum() == bar.value() == before
            chat.update_message(0, "恢复短消息")
            wait_until(lambda: bar.maximum() == 0)
            assert not chat._scroll.horizontalScrollBar().maximum()
            assert chat._follow
        finally:
            chat.close()
            chat.deleteLater()


@check("滚动范围通知同步停用后不补滚，重新激活再跟随")
def _():
    chat = make_chat()
    bar = chat._scroll.verticalScrollBar()
    try:
        QTest.qWait(40)
        observed = []

        def suspend(_low, high):
            if high > 0 and not observed:
                observed.append(bar.value())
                chat.on_ui_deactivated()

        connection = bar.rangeChanged.connect(suspend)
        chat.append_to_message(0, "\n\n流式换行" * 45)
        chat.finish_message(0)
        assert observed and not chat._ui_active
        QTest.qWait(50)
        assert bar.value() == observed[0] and not chat._follow_timer.isActive()
        bar.disconnect(connection)
        chat.on_ui_activated()
        wait_until(lambda: bar.value() == bar.maximum() > 0)
    finally:
        chat.close()
        chat.deleteLater()


@check("清空消息后恢复自动跟随")
def _():
    chat = make_chat()
    chat.append_to_message(0, "\n\n" + "\n\n".join(
        f"第 {index} 个 Markdown 段落" for index in range(30)))
    bar = chat._scroll.verticalScrollBar()
    wait_until(lambda: bar.maximum() > 0)
    bar.setValue(0)
    chat._on_scroll_value(0)
    assert not chat._follow
    chat.clear_messages()
    assert chat._follow
    chat.add_message("assistant", "新的消息")
    chat._follow_scroll()
    assert bar.value() == bar.maximum()
    chat.close()


@check("流式 chunk 合并且完成时强制同步")
def _():
    chat = make_chat()
    view = chat._bubbles[0].view
    original = view.append_markdown
    calls = []
    view.append_markdown = lambda chunk: calls.append(chunk) or original(chunk)
    chunks = [f"\n\n第 {index} 段 **加粗** 与 $x_{index}$" for index in range(40)]
    for chunk in chunks:
        chat.append_to_message(0, chunk)
    assert chat.messages()[0]["content"] == "初始消息" + "".join(chunks)
    assert not calls, "同一渲染批次之前不应逐 chunk 更新 MarkdownView"
    wait_until(lambda: bool(calls))
    assert len(calls) == 1, f"40 个 chunk 应合并为一次渲染: {len(calls)}"
    chat.append_to_message(0, "\n\n最后的 **片段**")
    chat.finish_message(0)
    assert len(calls) == 2, "finish_message 必须立即冲刷最后一批"
    assert view.markdown() == chat.messages()[0]["content"]
    chat.close()


@check("统计按批次刷新且结束时立即冻结")
def _():
    from time import monotonic
    chat = make_chat()
    bubble = chat._bubbles[0]
    original = bubble.set_stats_text
    calls = []
    bubble.set_stats_text = lambda text: calls.append(text) or original(text)
    timer = chat._stats_timer
    assert timer.isSingleShot() and timer.interval() == 125
    try:
        started = monotonic()
        chat.append_to_message(0, "第 0 个分片")
        assert timer.isActive()
        timer_id = timer.id()
        for index in range(1, 40):
            chat.append_to_message(0, f"第 {index} 个分片")
            assert timer.id() == timer_id, "连续写入不应推迟第一批统计"
        assert not calls and chat._stats_pending == {0}, "统计不应逐分片更新"
        # qWait 可以在定时器到期但事件仍待分发时返回。独立核对配置和实际回调。
        wait_until(lambda: bool(calls))
        print(f"  统计首批等待 {(monotonic() - started) * 1000:.2f} 毫秒")
        assert len(calls) == 1 and not timer.isActive() and not chat._stats_pending
        assert bubble._stats_label.text() == calls[0]
        chat.append_to_message(0, "最后片段")
        assert timer.isActive() and len(calls) == 1
        chat.finish_message(0)
        assert len(calls) == 2 and "用时" in calls[-1]
        assert not timer.isActive() and not chat._stats_pending
        assert bubble._stats_label.text() == calls[-1]
        QTest.qWait(timer.interval() + 50)
        assert len(calls) == 2, "结束后旧定时器不得覆盖冻结的统计"
    finally:
        chat.close()


@check("更新与清空后旧流式回调不得覆盖新消息")
def _():
    chat = make_chat()
    chat.append_to_message(0, "旧分片")
    chat.update_message(0, "**新内容**")
    QTest.qWait(180)
    assert chat._bubbles[0].view.markdown() == "**新内容**"
    assert chat.messages()[0]["content"] == "**新内容**"
    chat.append_to_message(0, "即将清空")
    chat.clear_messages()
    chat.add_message("assistant", "全新会话")
    QTest.qWait(180)
    assert len(chat._bubbles) == 1
    assert chat._bubbles[0].view.markdown() == "全新会话"
    assert chat.messages() == [{"role": "assistant", "content": "全新会话", "info": ""}]
    chat.close()


@check("隐藏停更且恢复只提交最新合并内容")
def _():
    chat = make_chat()
    view = chat._bubbles[0].view
    original = view.append_markdown
    calls = []
    view.append_markdown = lambda chunk: calls.append(chunk) or original(chunk)
    chat.append_to_message(0, "隐藏前的分片")
    chat.hide()
    assert not chat._render_timer.isActive()
    chat.append_to_message(0, "隐藏期间的分片")
    QTest.qWait(180)
    assert not calls, "隐藏期间不得渲染或补跑历史帧"
    assert not chat._stats_timer.isActive()
    chat.show()
    assert len(calls) == 1
    assert calls[0] == "隐藏前的分片隐藏期间的分片"
    assert view.markdown() == chat.messages()[0]["content"]
    chat.close()


@check("待渲染文本有界且内联编辑使旧回调失效")
def _():
    chat = make_chat()
    for _index in range(20):
        chat.append_to_message(0, "x" * 4096)
    assert chat._pending_offsets == {0: len("初始消息") + 65536}
    pending = sum(len(chat.messages()[i]["content"]) - offset
                  for i, offset in chat._pending_offsets.items())
    assert pending <= 65536, f"待处理文本超过容量上限: {pending}"
    chat.finish_message(0)
    assert chat._bubbles[0].view.markdown() == chat.messages()[0]["content"]
    bubble = chat._bubbles[0]
    bubble.start_edit(chat.messages()[0]["content"])
    chat.append_to_message(0, "编辑期间到达的旧分片")
    bubble._editor.setPlainText("**编辑后的新内容**")
    chat._confirm_edit(0, bubble)
    QTest.qWait(180)
    assert bubble.view.markdown() == "**编辑后的新内容**"
    assert chat.messages()[0]["content"] == "**编辑后的新内容**"
    chat.close()


@check("替换、删除和清空只丢弃目标消息，其他消息的正文与计时继续刷新")
def _():
    chat = make_chat()
    try:
        chat.add_message("assistant", "乙")
        chat.add_message("assistant", "丙")
        original = list(chat._bubbles)
        calls = []

        def observe(view, key):
            append = view.append_markdown

            def record(chunk):
                calls.append((key, chunk))
                append(chunk)

            view.append_markdown = record

        for key, bubble in enumerate(original):
            observe(bubble.view, key)
        chat.append_to_message(0, "即将替换")
        chat.append_to_message(1, "更新")
        chat.update_message(0, "甲")
        assert not calls and chat._stats_timer.isActive()
        wait_until(lambda: "用时" in original[1]._stats_label.text())
        assert calls == [(1, "更新")] and original[1].view.markdown() == "乙更新"
        calls.clear()
        for key in range(3):
            chat.append_to_message(key, str(key))
        chat._delete_message(1)
        assert not calls and chat._stats_pending == {0, 1}
        wait_until(lambda: len(calls) == 2 and not chat._stats_pending)
        assert calls == [(0, "0"), (2, "2")]
        assert [b.view.markdown() for b in chat._bubbles] == ["甲0", "丙2"]
        assert all("用时" in b._stats_label.text() for b in chat._bubbles)
        calls.clear()
        chat.append_to_message(0, "旧内容")
        chat.append_to_message(1, "旧分片")
        chat.clear_messages()
        chat.add_message("assistant", "新消息")
        QTest.qWait(150)
        assert not calls and chat._bubbles[0].view.markdown() == "新消息"
        assert not chat._render_timer.isActive() and not chat._stats_timer.isActive()
    finally:
        chat.close()
        chat.deleteLater()


@check("正文变化中移除消息、重新生成或清空时不冻结相邻计时，不访问旧滚动条")
def _():
    for operation in ("删除", "替换", "清空", "前移"):
        chat = make_chat()
        chat.add_message("assistant", "乙")
        chat.add_message("assistant", "丙")
        bubble = chat._bubbles[1]
        visited = []

        def change():
            bubble.view.disconnect(connection)
            visited.append(operation)
            if operation == "删除":
                chat._delete_message(1)
            elif operation == "前移":
                chat._delete_message(0)
            elif operation == "替换":
                chat.update_message(1, "新消息")
            else:
                chat.clear_messages()

        connection = bubble.view.textChanged.connect(change)
        try:
            chat.append_to_message(1, "完成")
            chat.append_to_message(2, "继续")
            chat.finish_message(1)
            assert visited == [operation]
            assert sum(s["finished"] is not None for s in chat._stats) == int(operation == "前移")
            if operation == "替换":
                assert bubble.view.markdown() == bubble.view.toPlainText() == "新消息"
                chat.append_to_message(1, " **此后**")
                chat.finish_message(1)
                assert bubble.view.toPlainText() == "新消息 此后"
            if operation == "清空":
                assert not chat.messages() and not chat._stats_pending
            else:
                assert chat._stats[-1]["finished"] is None
                wait_until(lambda: "用时" in chat._bubbles[-1]._stats_label.text())
                assert chat._bubbles[-1].view.markdown() == "丙继续"
        finally:
            chat.close()
            chat.deleteLater()


@check("隐藏或停用后超过批量阈值仍只记源文偏移，结束时冻结计时，删除前一条后再补画")
def _():
    for hide in (True, False):
        chat = make_chat()
        try:
            chat.add_message("assistant", "正文𠀀")
            chat.add_message("assistant", "保留")
            bubble = chat._bubbles[1]
            append, stats = bubble.view.append_markdown, bubble.set_stats_text
            chunks, labels = [], []
            bubble.view.append_markdown = lambda text: chunks.append(text) or append(text)
            bubble.set_stats_text = lambda text: labels.append(text) or stats(text)
            chat.append_to_message(1, " 继续")
            if hide:
                chat.hide()
            else:
                chat.on_ui_deactivated()
            part = "段落" * 4096 + "\n\n"
            for _index in range(9):
                chat.append_to_message(1, part)
            chat.append_to_message(0, "过期")
            chat.append_to_message(2, " 末段")
            chat._delete_message(0)
            chat.finish_message(0)
            finished = chat._stats[0]["finished"]
            assert finished is not None
            assert chat._pending_offsets == {0: len("正文𠀀"), 1: len("保留")}
            suffix = " 继续" + part * 9
            assert chat.messages()[0]["content"] == "正文𠀀" + suffix
            QTest.qWait(155)
            assert not chunks and not labels and bubble.view.markdown() == "正文𠀀"
            assert not any(t.isActive() for t in (chat._render_timer, chat._stats_timer, chat._follow_timer))
            if hide:
                chat.show()
            else:
                chat.on_ui_activated()
            assert chunks == [suffix] and labels == [chat._stats_text(0)]
            assert chat._stats[0]["finished"] == finished and "用时" in labels[0]
            assert [b.view.markdown() for b in chat._bubbles] == ["正文𠀀" + suffix, "保留 末段"]
            assert not chat._pending_offsets and not chat._stats_pending
        finally:
            chat.close()
            chat.deleteLater()


@check("首条文档回调同步切页时保留其余未刷分片")
def _():
    chat = make_chat()
    try:
        chat.add_message("assistant", "下条")
        view = chat._bubbles[0].view

        def hide():
            view.disconnect(connection)
            chat.hide()

        connection = view.textChanged.connect(hide)
        chat.append_to_message(0, " 甲")
        chat.append_to_message(1, " 乙")
        wait_until(lambda: not chat.isVisible())
        assert chat._pending_offsets == {1: 2}
        assert chat._bubbles[1].view.markdown() == "下条"
        chat.show()
        assert not chat._pending_offsets
        assert [b.view.markdown() for b in chat._bubbles] == ["初始消息 甲", "下条 乙"]
    finally:
        chat.close()
        chat.deleteLater()


@check("切页或主动停用时只保留最后一次重生成和统计，前一条删除不改变归属")
def _():
    for hide in (True, False):
        chat = make_chat()
        try:
            chat.add_message("assistant", "第一版")
            b = chat._bubbles[1]
            if hide:
                chat.hide()
            else:
                chat.on_ui_deactivated()
            with (patch.object(b.view, "set_markdown", wraps=b.view.set_markdown) as full,
                  patch.object(b.view, "append_markdown", wraps=b.view.append_markdown) as append,
                  patch.object(b, "set_stats_text", wraps=b.set_stats_text) as stats):
                chat.append_to_message(1, " 不显示")
                for piece in ("过期", "不保留", "**最新**"):
                    chat.update_message(1, piece)
                    chat.append_to_message(1, " 最后")
                chat.set_message_info(1, "说明")
                chat.set_message_stats(1, tokens=25, elapsed=3.0, speed=2.5)
                chat._delete_message(0)
                chat.finish_message(0)
                assert not full.called and not append.called and not stats.called
                assert chat.messages()[0]["content"] == "**最新** 最后"
                assert b.view.markdown() == "第一版" and chat._pending_offsets == {0: None}
                if hide:
                    chat.show()
                else:
                    chat.on_ui_activated()
                full.assert_called_once_with("**最新** 最后")
                stats.assert_called_once_with("说明 · 约 25 tokens · 2.5 tok/s · 用时 3.0s")
                assert not append.called and b.view.toPlainText() == "最新 最后"
                assert not chat._pending_offsets and not chat._stats_pending
                chat.hide()
                chat.update_message(0, "")
                chat.show()
                assert b.view.markdown() == b.view.toPlainText() == ""
        finally:
            chat.close()
            chat.deleteLater()


if __name__ == "__main__":
    hub = MathRenderHub._instance
    if hub is not None:
        hub.shutdown(15)
        assert not hub._worker.is_alive(), "对话测试退出时公式线程仍未停止"
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
