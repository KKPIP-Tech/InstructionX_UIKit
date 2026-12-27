# -*- coding: utf-8 -*-
"""检查 Kit 自带的界面文案。无需加载 Qt，动态拼接的键另由控件回归覆盖。"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from string import Formatter

KIT_ROOT = Path(__file__).resolve().parents[1] / "InstructionX_UIKit"
_KEY_POSITION = {"tr": 1, "bind_text": 1, "localized_default": 1, "default_text": 0,
                 "translate": 0, "_DiagramError": 0}
_UI_CALLS = {
    "QLabel", "QPushButton", "QRadioButton", "QCheckBox", "QGroupBox", "QAction", "QMenu",
    "Label", "Button", "Radio", "CheckBox", "addAction", "addMenu", "setPlaceholderText",
    "setText", "setTitle", "setToolTip", "setAccessibleName", "setAccessibleDescription",
    "setWindowTitle", "setStatusTip", "setWhatsThis", "setLabelText", "setTabText",
    "setTabToolTip", "setItemText", "setHeaderLabels", "setSuffix", "setPrefix",
    "setButtonText", "drawText", "drawItemText", "fillText", "draw_text",
}
# 非界面用途仅放行对应文件中的校验参数和日志入口。
_DIAGNOSTICS = {
    "blueprint/canvas.py": "_pair", "blueprint/model.py": "_pair",
    "components/dot_flow.py": "_number", "components/trace_waterfall.py": "finite",
    "components/_trace_view.py": "finite", "mermaid/view.py": "_enter_canvas",
    "mermaid/hub.py": "_enter_fallback",
}


def _catalog(path: Path, issues: list[str]) -> dict[str, set[str]]:
    """逐项检查键，避免 dict 构造时悄悄丢失同名条目。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    entries = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "MESSAGES" for t in n.targets))
    fields = {}
    for k, v in zip(entries.keys, entries.values):
        key, pair = ast.literal_eval(k), ast.literal_eval(v)
        location = f"{path.name}:{v.lineno}"
        if key in fields:
            issues.append(f"{location} 文案键重复 {key}")
        if not isinstance(pair, tuple) or len(pair) != 2 or not all(isinstance(s, str) for s in pair):
            issues.append(f"{location} 缺少中英文默认值 {key}")
            continue
        try:
            fields[key] = {name for s in pair for _, name, _, _ in Formatter().parse(s) if name}
        except ValueError as exc:
            issues.append(f"{location} 文案模板无效 {key}（{exc}）")
    return fields


def _name(call: ast.Call) -> str:
    func = call.func
    return getattr(func, "id", getattr(func, "attr", ""))


def _check_call(node: ast.Call, fields: dict[str, set[str]]) -> str | None:
    name = _name(node)
    # 跳过 Qt 自带的 translate、QPainter.translate 坐标变换等同名方法。
    if isinstance(node.func, ast.Name) and name in _KEY_POSITION:
        index = _KEY_POSITION[name]
        if index < len(node.args) and isinstance(node.args[index], ast.Constant):
            key = node.args[index].value
            if key not in fields:
                return f"文案键不存在 {key!r}"
            if name in ("tr", "_DiagramError"):
                given = {k.arg for k in node.keywords}
                if None not in given and given != fields[key]:
                    return f"{key} 的模板字段不匹配，应传入 {sorted(fields[key])}"
    if name in _UI_CALLS:
        for arg in [*node.args, *(k.value for k in node.keywords if k.arg in ("text", "title"))]:
            chunks = arg.values if isinstance(arg, ast.JoinedStr) else [arg]
            value = "".join(c.value for c in chunks
                            if isinstance(c, ast.Constant) and isinstance(c.value, str))
            if re.search("[A-Za-z]{2}", re.sub(r"<[^>]*>", "", value)):
                return f"{name} 使用了固定文字 {value[:48]!r}"
    return None


def _fixed_chinese(path, node, parents):
    """表达式中的中文也需要检查，例如默认参数、格式串和自绘标签。"""
    value = node.value
    if not re.search(r"[\u3400-\u9fff]", value):
        return False
    if isinstance(parents.get(node), ast.Expr):  # 模块、类、函数文档字符串
        return False
    if (path, value) in {("components/line_edit.py", "永"), ("components/_math_worker.py", "中"),
                         ("_misans.py", "本软件使用了 MiSans 字体。")}:
        return False  # 墨迹和字形探测，字体许可声明
    value = re.sub(r"/\*.*?\*/", "", value, flags=re.S)
    if path.startswith("mermaid/") and "\n" in value:
        value = re.sub(r"//[^\n]*", "", value)
    if not re.search(r"[\u3400-\u9fff]", value):
        return False
    while node in parents:
        node = parents[node]
        if isinstance(node, ast.Call):
            if _name(node) in ("warn_once", "print", "warn", _DIAGNOSTICS.get(path)):
                return False
            if ast.unparse(node.func).startswith(("logger.", "logging.", "warnings.")):
                return False
        if isinstance(node, ast.stmt):
            return not isinstance(node, ast.Raise)
    return True


def audit_source(path: str, source: str, fields: dict[str, set[str]]) -> list[str]:
    """检查单个 Kit Python 源文件，path 采用相对路径和正斜杠。"""
    tree = ast.parse(source, filename=path)
    parents = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
    issues = []
    for node in ast.walk(tree):
        reason = None
        if isinstance(node, ast.Call):
            reason = _check_call(node, fields)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _fixed_chinese(path, node, parents):
                reason = f"请将界面文案移入目录或使用调用方参数 {node.value.strip()[:48]!r}"
        if reason:
            issues.append(f"{path}:{node.lineno} {reason}")
    return issues


def audit(root: Path = KIT_ROOT) -> tuple[int, int, list[str]]:
    issues = []
    catalog = root / "_messages.py"
    fields = _catalog(catalog, issues)
    paths = sorted(root.rglob("*.py"))
    for path in paths:
        if path != catalog:
            issues.extend(audit_source(path.relative_to(root).as_posix(), path.read_text(encoding="utf-8"), fields))
    return len(paths), len(fields), issues


def main() -> int:
    count, keys, issues = audit()
    for issue in issues:
        print(issue)
    print(f"UIKit 文案检查共 {count} 个文件、{keys} 个文案键、{len(issues)} 个问题")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
