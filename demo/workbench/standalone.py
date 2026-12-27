# -*- coding: utf-8 -*-
"""按依赖顺序导出工作台实际使用的类，复制的脚本不依赖 Demo 包与本地资源。"""

from ast import Import, ImportFrom, get_docstring, parse, unparse
from functools import lru_cache
from inspect import getsource


@lru_cache(maxsize=1)
def definitions():
    """保留声明与注释，统一放置标准库、PySide6 和 UIKit 导入。"""
    from .. import surface
    from . import chrome, code, progress, samples, views, window

    groups = {}
    blocks = []
    for module in (surface, progress, chrome, code, samples, views, window):
        source = getsource(module)
        tree = parse(source)
        lines = source.splitlines(keepends=True)
        start = tree.body[0].end_lineno if get_docstring(tree) else 0
        for node in tree.body[1 if start else 0:]:
            if not isinstance(node, (Import, ImportFrom)):
                break
            start = node.end_lineno
            if isinstance(node, ImportFrom) and node.level:
                continue
            key = node.module if isinstance(node, ImportFrom) else ""
            groups.setdefault(key, set()).update(unparse(alias) for alias in node.names)
        blocks.append("".join(lines[start:]).strip())
    groups["PySide6.QtWidgets"].add("QApplication")
    headers = []
    for module, symbols in sorted(groups.items()):
        prefix = f"from {module} import " if module else "import "
        names = ", ".join(sorted(symbols))
        if module and len(prefix + names) > 95:
            names = "(\n    " + ",\n    ".join(sorted(symbols)) + ",\n)"
        headers.append(prefix + names)
    return "\n".join(headers), "\n\n\n".join(blocks)
