# -*- coding: utf-8 -*-
"""以文档全文和原生撤销栈核实替换效果，另查查找条计数和小地图行号。"""

from InstructionX_UIKit.code_editor import CodeEditor
from tests.formal.protocol import Scenario
from tests.perf.qt_workspace import dispose


def samples():
    for n in (0, 13, 20000, 20001):
        yield Scenario(f"搜索 {n} 个命中", [[0, n]], "search_count" if n > 20000 else "")
    for a, b in ((2, 2), (1999, 1), (2000, 1)):
        yield Scenario(f"第一行 {a} 次，第二行 {b} 次", [[1, a, b]], "search_lines" if a >= 2000 else "")
    yield Scenario("只读拦截，正常替换、撤销、重做", [[2, 23], [3, 1], [3, 0], [4], [5]])
    yield Scenario("查找栏打开，撤销后直接点全部替换", [[7, 103], [3, 0], [4], [3, 0], [5], [4]])
    yield Scenario("宿主隐藏查找栏，撤销后重试与显式刷新",
                   [[2, 103], [3, 0], [4], [3, 0], [5], [4], [6], [3, 0]])


def extended_samples():
    # 独立证明入口始终执行。日常测试墙保留短回放，避免每次都操作两万多个光标。
    yield Scenario("实际替换两万零一处再整步撤销", [[7, 20001], [3, 0], [4]], "replace_all")


def observe(events):
    editor = CodeEditor()
    try:
        area = editor.text_area()
        bar = editor.find_bar()
        bar.find_edit.setText("x")
        kind, *args = events[0]
        if kind == 0:
            n, = args
            assert len(events) == 1
            editor.set_text("前" + "x" * n + "尾")
            editor.find_update()
            return [[0, n, editor.find_count()[1]]]
        if kind == 1:
            a, b = args
            assert len(events) == 1
            editor.set_text("x" * a + "\n" + "x" * b)
            editor.find_update()
            lines = editor.search_match_lines()
            assert lines == sorted(set(lines)) and set(lines) <= {1, 2}
            return [[1, a, b, int(1 in lines), int(2 in lines)]]
        if kind not in (2, 7):
            raise ValueError(f"未知查找方式 {kind}")
        n, = args
        # 首行的扩展汉字和组合字符使 Python 下标不同于 Qt 的 UTF-16 位置。
        raw = "\U00020000e\u0301" + ("x"*100 + "\n")*(n//100) + "x"*(n % 100) + "尾"
        editor.set_text(raw)
        if kind == 7:
            editor.open_find_bar(replace=True)
            assert not bar.isHidden()
        bar.replace_edit.setText("y")
        editor.find_update()
        result = []
        for row in [None, *events[1:]]:
            previous = editor.text()
            match row:
                case None:
                    pass
                case [3, flag] if flag in (0, 1):
                    editor.set_readonly(bool(flag))
                    if kind == 7:
                        assert bar.replace_all_btn.isEnabled() == (not flag)
                        bar.replace_all_btn.click()
                    else:
                        editor.replace_all()
                    editor.set_readonly(False)
                    if flag:
                        assert editor.text() == previous
                case [4]:
                    area.undo()
                case [5]:
                    area.redo()
                case [6]:
                    editor.find_update()
                case _:
                    raise ValueError(f"未知编辑操作 {row}")
            actual = editor.text()
            replaced = actual.count("y")
            assert actual == raw.replace("x", "y", replaced)
            doc = area.document()
            status = [kind, n, replaced, actual.count("x"), int(doc.isUndoAvailable()),
                      int(doc.isRedoAvailable())]
            if kind == 2:
                status.append(editor.find_count()[1])
            result.append(status)
        return result
    finally:
        dispose(editor)


def violation(observed):
    match observed[0]:
        case [0, n, count]:
            return "search_count" if n != count else ""
        case [1, a, b, first, second]:
            return "search_lines" if not (first and second) else ""
    for _, n, replaced, left, undo, redo, *_ in observed:
        assert n == replaced + left
        if replaced and left:
            assert undo and not redo
            return "replace_all"
    return ""
