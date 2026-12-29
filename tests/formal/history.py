# -*- coding: utf-8 -*-
"""沿用公开的命令、历史信号及宿主文本。先保留可达缩容和拒绝再试，不能用证明前提过滤。"""

from InstructionX_UIKit import UndoRedoCommand, UndoRedoManager
from tests.formal.protocol import Scenario


def samples():
    yield Scenario("宿主拒绝执行后重试", [[2], [1], [3], [6], [2], [3], [4], [5]])
    yield Scenario("清空后空撤销与重做", [[1], [3], [4], [1], [5], [5], [3], [4]])
    yield Scenario("撤销后分叉并扩容", [[1], [1], [2], [3], [7, 2], [1], [4], [3]])
    yield Scenario("非法零容量后可继续使用", [[2], [1], [7, 0], [3], [4]])
    yield Scenario("末端缩容不丢失最新操作", [[4], [1], [2], [1], [7, 1], [3], [3], [4]])
    yield Scenario("两边各一项时缩容", [[3], [1], [1], [3], [7, 1], [3]], "history_limit")
    yield Scenario("宿主登记也可触发缩容", [[3], [1], [2], [3], [7, 1], [3]], "history_limit")
    yield Scenario("重做达到新上限后再撤销", [[6], [2], [1], [1], [3], [3], [7, 2], [3]], "history_limit")


def observe(events):
    (limit,) = events[0]
    manager = UndoRedoManager(limit=limit)
    document, signals, trace = [], [], []
    manager.history_changed.connect(lambda *flags: signals.append(flags))

    def read():
        return [manager.limit, manager.undo_count, manager.redo_count]

    def reject():
        raise RuntimeError("拒绝写入")

    trace.append(read())
    for index, event in enumerate(events[1:], 1):
        before = read(), document.copy(), len(signals)
        changed = True
        match event:
            case [1] | [2]:
                cmd = UndoRedoCommand(str(index), document.pop, lambda k=index: document.append(k))
                if event == [1]:
                    manager.execute(cmd)
                else:
                    document.append(index)
                    manager.record(cmd)
                assert manager.undo_title() == str(index) and not manager.can_redo
            case [3] | [4]:
                undo = event == [3]
                title = manager.undo_title() if undo else manager.redo_title()
                changed = manager.undo() if undo else manager.redo()
                assert changed is (title is not None)
                if changed:
                    if undo:
                        assert before[1] == document + [int(title)]
                    else:
                        assert document == before[1] + [int(title)]
            case [5]:
                changed = manager.can_undo or manager.can_redo
                manager.clear()
                assert before[1] == document
            case [6]:
                try:
                    manager.execute(UndoRedoCommand("本次拒绝", document.pop, reject))
                except RuntimeError as exc:
                    assert str(exc) == "拒绝写入"
                else:
                    raise AssertionError("丢失宿主拒绝")
                changed = False
            case [7, n]:
                if n == 0:
                    try:
                        manager.set_limit(n)
                    except ValueError:
                        changed = False
                    else:
                        raise AssertionError("允许了零容量")
                else:
                    manager.set_limit(n)
                assert before[1] == document
            case _:
                raise ValueError(f"未知历史操作 {event}")
        current = read()
        flags = manager.can_undo, manager.can_redo
        assert flags == (current[1] > 0, current[2] > 0)
        assert signals[before[2]:] == ([flags] if changed else [])
        if not changed:
            assert before == (current, document, len(signals))
        trace.append(current)
    return trace


def violation(observed):
    for i, (cap, past, future) in enumerate(observed):
        if past > cap or future > cap:
            if i == len(observed) - 1 and future == cap + 1 and past == 0:
                return "history_limit"
            raise AssertionError(f"第 {i+1} 步有未知容量异常")
    return ""
