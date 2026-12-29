# -*- coding: utf-8 -*-
"""对原始 uniform_style 快照逐项核对公开 API 兼容性。"""

import enum
import importlib
import inspect
import json
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# 固定于 949b7288a50b6ed5beed744db3c8bf46a13c00ef，禁止用当前候选生成期望值。
BASELINE = ROOT / "tests" / "fixtures" / "api-949b728.json"
ALLOWED_NEW = {
    ("InstructionX_UIKit.charts", "ChartWidget", "on_ui_activated"),
    ("InstructionX_UIKit.charts", "ChartWidget", "on_ui_deactivated"),
    ("InstructionX_UIKit.blueprint", "BlueprintCanvas", "on_ui_activated"),
    ("InstructionX_UIKit.blueprint", "BlueprintCanvas", "on_ui_deactivated"),
    ("InstructionX_UIKit.layouts", "ChatConversation", "on_ui_activated"),
    ("InstructionX_UIKit.layouts", "ChatConversation", "on_ui_deactivated"),
}
ALLOWED_SIGNATURE_EXTENSIONS = {
    ("InstructionX_UIKit.components", "IconButton"): "*, accessible_name: str | None = None",
    ("InstructionX_UIKit.blueprint", "BlueprintCanvas"):
        "*, visual_registry: InstructionX_UIKit.blueprint.visual.GraphNodeVisualRegistry | None = None",
    ("InstructionX_UIKit.blueprint", "NodeWidget"): "*, visual_registry=None",
    ("InstructionX_UIKit.blueprint", "NodeSpec"): "visual_id: str | None = None",
    ("InstructionX_UIKit.blueprint", "register_node_type"): "visual_id: str = None",
}


# 快照来源版本中明确提供 __all__ 的五个包。其余两个包也要保留直接导出的名称。
EXPLICIT_EXPORTS = {
    "InstructionX_UIKit", "InstructionX_UIKit.layouts", "InstructionX_UIKit.charts",
    "InstructionX_UIKit.blueprint", "InstructionX_UIKit.code_editor",
}


def qualified(value):
    return f"{value.__module__}.{value.__qualname__}"


def signature_change_is_allowed(module_name, name, expected, actual):
    """只放行本轮声明的可选视觉参数，其他签名变化继续失败。"""
    key = (module_name, name)
    extension = ALLOWED_SIGNATURE_EXTENSIONS.get(key)
    if extension is None:
        return False
    prefix, separator, result = expected.rpartition(")")
    return bool(separator) and actual == f"{prefix}, {extension}){result}"


def compare_callable(module_name, name, expected, actual, differences):
    if not callable(actual):
        differences.append(f"{module_name}.{name} 不可调用")
        return
    try:
        signature = str(inspect.signature(actual))
    except (TypeError, ValueError) as exc:
        differences.append(f"{module_name}.{name} 签名不可读 {exc}")
        return
    if signature != expected and not signature_change_is_allowed(module_name, name, expected, signature):
        differences.append(f"{module_name}.{name} 签名 {signature} != {expected}")


def compare_exports(module_name, exports, module, differences):
    declared = getattr(module, "__all__", None)
    if declared is None and module_name not in EXPLICIT_EXPORTS:
        return
    if not isinstance(declared, (tuple, list)) or not all(isinstance(item, str) for item in declared):
        differences.append(f"{module_name} 缺少有效的 __all__")
        return
    for name in sorted(set(exports).difference(declared)):
        differences.append(f"{module_name} 的 __all__ 缺少 {name}")


def compare_class(module_name, name, expected, actual, differences):
    expected_class = expected["class"]
    if actual.__module__ != expected_class["module"]:
        differences.append(f"{module_name}.{name}: 模块 {actual.__module__} != {expected_class['module']}")
    compare_callable(module_name, name, expected_class["signature"], actual, differences)
    actual_bases = [qualified(base) for base in actual.__bases__]
    if actual_bases != expected_class["bases"]:
        differences.append(f"{module_name}.{name}: 基类 {actual_bases} != {expected_class['bases']}")
    for method, signature in expected_class["methods"].items():
        if not hasattr(actual, method):
            differences.append(f"{module_name}.{name}.{method}: 缺少方法")
            continue
        compare_callable(module_name, f"{name}.{method}", signature, getattr(actual, method), differences)
    for property_name in expected_class["properties"]:
        if not isinstance(getattr(actual, property_name, None), property):
            differences.append(f"{module_name}.{name}.{property_name}: 缺少 property")
    from PySide6.QtCore import Signal
    for signal in expected_class["signals"]:
        if not isinstance(getattr(actual, signal, None), Signal):
            differences.append(f"{module_name}.{name}.{signal}: 缺少信号")


def check_baseline():
    """返回检查数据，供独立进程中的回归对照使用。此步骤不写报告。"""
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))["modules"]
    if sum(len(exports) for exports in baseline.values()) != 248:
        raise AssertionError("原始兼容性基线不完整")
    functions = sum(e["kind"] == "function" for exports in baseline.values() for e in exports.values())
    methods = sum(len(e["class"]["methods"]) for exports in baseline.values() for e in exports.values()
                  if "class" in e)
    if (functions, methods) != (81, 1008):
        raise AssertionError("原始兼容性签名不完整")
    differences = []
    for module_name, exports in baseline.items():
        module = importlib.import_module(module_name)
        compare_exports(module_name, exports, module, differences)
        for name, expected in exports.items():
            if not hasattr(module, name):
                differences.append(f"{module_name}.{name}: 缺少导出")
                continue
            actual = getattr(module, name)
            kind = expected["kind"]
            if kind in ("type", "ObjectType", "EnumType"):
                if not inspect.isclass(actual):
                    differences.append(f"{module_name}.{name}: 不是类")
                    continue
                if kind == "ObjectType" and not issubclass(actual, __import__(
                        "PySide6.QtCore", fromlist=["QObject"]).QObject):
                    differences.append(f"{module_name}.{name}: 不是 QObject 子类")
                if kind == "EnumType" and not issubclass(actual, enum.Enum):
                    differences.append(f"{module_name}.{name}: 不是 Enum")
                compare_class(module_name, name, expected, actual, differences)
            elif kind == "function":
                compare_callable(module_name, name, expected["signature"], actual, differences)
            elif not isinstance(actual, getattr(__import__("builtins"), kind)):
                differences.append(f"{module_name}.{name}: 类型不是 {kind}")
    for module_name, class_name, method in sorted(ALLOWED_NEW):
        module = importlib.import_module(module_name)
        actual = getattr(getattr(module, class_name, None), method, None)
        compare_callable(module_name, f"{class_name}.{method}", "(self) -> None", actual, differences)
    from InstructionX_UIKit.charts.stream import StreamSession
    compare_callable("InstructionX_UIKit.charts.stream", "StreamSession.set_active",
                     "(self, active: bool) -> None", getattr(StreamSession, "set_active", None), differences)
    return {"exports_checked": sum(len(exports) for exports in baseline.values()),
            "functions": functions, "methods": methods, "allowed_new": sorted(ALLOWED_NEW),
            "differences": differences}


def main():
    report = check_baseline()
    differences = report["differences"]
    # 浅检出可能只有当前测试提交，不能把别处未合并的源码分支头当作被测代码。
    test_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True, cwd=ROOT).strip()
    source_tree = subprocess.check_output(
        ["git", "rev-parse", "HEAD:InstructionX_UIKit"], text=True, cwd=ROOT).strip()
    destination = ROOT / "temp" / "performance" / test_sha
    destination.mkdir(parents=True, exist_ok=True)
    report.update(test_sha=test_sha, source_tree=source_tree, baseline=str(BASELINE))
    (destination / "api-compat.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if differences:
        for difference in differences[:60]:
            print("  [差异]", difference)
        print(f"共 {len(differences)} 项差异，报告：{destination / 'api-compat.json'}")
        return 1
    print(f"  [通过] {report['exports_checked']} 个公开导出，含 {report['functions']} 个函数、"
          f"{report['methods']} 个方法的签名及允许的新生命周期接口")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
