# -*- coding: utf-8 -*-
"""审计项目直接依赖和 Qt 模块许可边界。

工具只允许项目已经批准的开源依赖出现在 ``requirements.txt``，并检查 Kit
源码没有导入已知需要商业 Qt 授权的模块。它不访问网络，也不会把传递依赖
误判为项目直接依赖。
"""

from __future__ import annotations

import ast
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KIT_ROOT = ROOT / "InstructionX_UIKit"
REQUIREMENTS = ROOT / "requirements.txt"

APPROVED_PACKAGES = frozenset(
    {"pyside6", "pyside6-addons", "qrcode", "matplotlib", "numpy"}
)
FORBIDDEN_QT_MODULES = frozenset(
    {
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtVirtualKeyboard",
    }
)


def _canonical_package(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_names() -> list[tuple[int, str]]:
    names = []
    for number, raw_line in enumerate(
        REQUIREMENTS.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "@")):
            continue
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9_.-]*)", line)
        if match:
            names.append((number, match.group(1)))
    return names


def _module_issues(path: Path) -> list[str]:
    relative = path.relative_to(ROOT)
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(relative))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        return [f"{relative}: 无法解析文件（{exc}）"]

    issues = []
    for node in ast.walk(tree):
        imported = []
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)
            if node.module == "PySide6":
                imported.extend(f"PySide6.{alias.name}" for alias in node.names)
        for module in imported:
            if any(
                module == forbidden or module.startswith(f"{forbidden}.")
                for forbidden in FORBIDDEN_QT_MODULES
            ):
                issues.append(f"{relative}:{node.lineno}: 禁止商业 Qt 模块 {module}")
    return issues


def main() -> int:
    issues = []
    for number, raw_name in _requirement_names():
        if _canonical_package(raw_name) not in APPROVED_PACKAGES:
            issues.append(f"requirements.txt:{number}: 未批准的直接依赖 {raw_name}")
    for path in sorted(KIT_ROOT.rglob("*.py")):
        issues.extend(_module_issues(path))

    if issues:
        for issue in issues:
            print(f"[失败] {issue}")
        return 1

    print(
        f"[通过] 开源依赖审计通过，检查 {len(_requirement_names())} 个直接依赖，"
        f"扫描 {len(tuple(KIT_ROOT.rglob('*.py')))} 个 Kit Python 文件。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
