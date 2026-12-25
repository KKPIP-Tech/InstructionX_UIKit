# -*- coding: utf-8 -*-
"""Kit 与 Demo 职责边界静态审计。

该工具只检查可执行的模块依赖，确保 ``InstructionX_UIKit`` 不反向依赖
``demo``、``tests`` 或项目入口 ``main``。Demo 数据、业务流程和用法代码
必须由 ``demo/`` 自行提供，Kit 保持可复用的组件库职责。
"""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KIT_ROOT = ROOT / "InstructionX_UIKit"
BLOCKED_ROOTS = frozenset(("demo", "tests", "main"))


def _module_root(name: str) -> str:
    """返回模块名的顶层包名。"""
    return name.split(".", 1)[0]


def _blocked_name(name: str | None) -> bool:
    return bool(name) and _module_root(name) in BLOCKED_ROOTS


def _audit_file(path: Path) -> list[str]:
    """检查单个 Python 文件并返回违规描述。"""
    relative = path.relative_to(ROOT)
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(relative))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        return [f"{relative}: 无法解析文件（{exc}）"]

    issues: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported = []
            if node.module:
                imported.append(node.module)
            elif node.level:
                imported.extend(alias.name for alias in node.names)
        else:
            imported = []

        for name in imported:
            if _blocked_name(name):
                issues.append(
                    f"{relative}:{node.lineno}: 禁止依赖 {name}"
                )

        if not isinstance(node, ast.Call) or not node.args:
            continue
        function_name = ""
        if isinstance(node.func, ast.Name):
            function_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            function_name = node.func.attr
        if function_name not in {"import_module", "__import__"}:
            continue
        module_arg = node.args[0]
        if isinstance(module_arg, ast.Constant) and isinstance(module_arg.value, str):
            if _blocked_name(module_arg.value):
                issues.append(
                    f"{relative}:{node.lineno}: 禁止动态依赖 {module_arg.value}"
                )

    return issues


def main() -> int:
    files = sorted(KIT_ROOT.rglob("*.py"))
    issues = [issue for path in files for issue in _audit_file(path)]
    if issues:
        for issue in issues:
            print(f"[失败] {issue}")
        return 1

    print(
        f"[通过] Kit 边界审计通过，共检查 {len(files)} 个 Python 文件，"
        "未发现 Demo、tests 或 main 依赖。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
