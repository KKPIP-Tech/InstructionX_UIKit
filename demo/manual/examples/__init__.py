# -*- coding: utf-8 -*-
"""可直接调用的示例。复制时从同一函数提取代码，不在界面执行任意文本。"""

from ast import parse
from dataclasses import dataclass
from functools import lru_cache
from inspect import getdoc, getmembers, getsource, isfunction
from textwrap import dedent
from types import ModuleType
from typing import Callable

from PySide6.QtWidgets import QWidget

from . import basics, data, desktop, display, editors, feedback, inputs


@dataclass(frozen=True)
class Lesson:
    """一个页面的示例函数和面向开发者的操作提示。"""

    build: Callable[[], QWidget]
    summary: str
    action: str
    note: str

    def source(self, *, runnable: bool = False) -> str:
        """展示核心逻辑，或在复制完整脚本时补上主题和窗口入口。"""
        source = dedent(getsource(self.build))
        function = parse(source).body[0]
        lines = source.splitlines(keepends=True)
        doc, first, last = function.body[0], function.body[1], function.body[-1]
        if not runnable:
            # 只展示完整的核心语句，最后的 return 由示例宿主接收。
            return dedent("".join(lines[first.lineno - 1:last.lineno - 1])).rstrip()
        code = "".join(lines[:doc.lineno - 1] + lines[first.lineno - 1:]).rstrip()
        return (
            "from PySide6.QtWidgets import QApplication\n"
            "from InstructionX_UIKit.theme import ThemeManager\n\n\n"
            + code + "\n\n\n"
            'if __name__ == "__main__":\n'
            "    app = QApplication([])\n"
            "    ThemeManager.instance().apply(app)\n"
            f"    view = {self.build.__name__}()\n"
            "    view.show()\n"
            "    app.exec()\n"
        )


def _entries(module: ModuleType):
    for key, factory in getmembers(module, isfunction):
        if not key.startswith("_") and factory.__module__ == module.__name__:
            summary, action, note = getdoc(factory).split("\n\n")
            yield key, Lesson(factory, summary, action, note)


@lru_cache(maxsize=1)
def lessons() -> dict[str, Lesson]:
    """索引不创建窗口。仅在点击运行时实例化示例。"""
    modules = (basics, data, desktop, display, editors, feedback, inputs)
    return {key: entry for module in modules for key, entry in _entries(module)}
