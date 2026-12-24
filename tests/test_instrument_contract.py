# -*- coding: utf-8 -*-
"""验证仪表清单、测试索引与可选的原始交接包。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import argparse
import ast
import json
from zipfile import ZipFile

from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, components
from demo.instruments.catalog import _ENTRIES
from demo.instruments.declarations import SCHEMAS
from demo.instruments.overlays import MOUNTS
from tests.perf.qt_window_check import checked_callbacks


# 基础检查不依赖交接文件，显式指定归档时再逐条与原始清单对照。
_FAMILY = {"A": 50, "M": 46, "R": 24, "C": 10, "B": 14}
_SPECIAL = {"A02": "attitude", "A05": "heading", "M01": "marine_heading", "M04": "rudder",
            "A08": "director", "R01": "weather", "R02": "marine_radar",
            "R03": "vessels", "R04": "measurement"}
# 这些文件覆盖原始场景的功能断言。实际读屏、触控和性能另外留证。
_CASES = (
    "flight", "attitude", "flight", "flight", "heading marine_heading", "flight",
    "marine_heading", "marine_heading", "marine", "marine", "rudder", "marine", "marine",
    "panels", "panels panel_replay", "panels", "panels",
    "first_streams traffic vessels measurement", "first_streams traffic vessels measurement",
    "panel_replay", "matrix drawing", "matrix lifetime", "lifetime panel_replay",
    "manual layers", "navigation", "director", "annunciator", "engine", "environment", "legs",
    "propulsion", "requests", "requests", "weather", "marine_radar", "vessels", "measurement",
    "marine", "traffic",
)
_TYPES = {"str": "QString", "float": "double", "bool": "bool", "int": "int", "object": "PyObject",
          "tuple": "PyObject", "list": "QVariantList"}


def _coverage():
    """每项专用用例必须能从各脚本 main 到达，不能只做目录登记。"""
    scripts, cases = set(), {}
    for path in Path(__file__).parent.glob("test_instrument_*.py"):
        name = path.stem.removeprefix("test_instrument_")
        tree = ast.parse(path.read_text(encoding="utf8"))
        functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        if "main" not in functions:
            continue
        scripts.add(name)
        calls = {node.func.id for node in ast.walk(functions["main"])
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        for key in functions.keys() & calls:
            if key.startswith("check_") and len(key) == 9 and key[-2:].isdecimal():
                code = key[-3:].upper()
                assert code not in cases, code
                cases[code] = name
        for code, owner in _SPECIAL.items():
            if name == owner:
                assert any(isinstance(n, ast.Assert) for n in ast.walk(functions["main"]))
                cases[code] = owner
    assert len(_CASES) == 39
    for i, names in enumerate(_CASES, 1):
        assert not set(names.split()) - scripts, (i, names)
    return cases


def _entry(code):
    if code in _ENTRIES:
        return _ENTRIES[code][:3]
    return MOUNTS[code][1:]


def _signal(cls, signature):
    name, tail = signature[:-1].split("(")
    params = [v.split(": ") for v in tail.split(", ") if v]
    actual = name+"("+",".join(_TYPES[t] for _, t in params)+")"
    meta = cls.staticMetaObject
    index = meta.indexOfSignal(actual)
    assert index >= 0, (cls, signature)
    names = [bytes(v).decode() for v in meta.method(index).parameterNames()]
    assert names == [k for k, _ in params], (name, names)


def _defaults(item):
    # 配置片段只用 AST 读取字面量，不导入、执行或解包交接文件内的脚本。
    node = ast.parse("config("+item["config_example"]+")", mode="eval").body
    assert isinstance(node, ast.Call)
    return {part.arg: ast.literal_eval(part.value) for part in node.keywords
            if not isinstance(part.value, ast.Name)}


def _manifest(path, codes):
    with ZipFile(path) as bundle:
        def load(name):
            info = bundle.getinfo("flight-handoff/"+name)
            assert info.file_size <= 4_000_000
            return json.loads(bundle.read(info).decode("utf-8-sig"))
        items = load("specs/catalog.json")["items"]
        scenarios = load("work/tests.json")
    assert len(items) == len(codes) and {v["id"] for v in items} == codes
    assert [v["id"] for v in scenarios] == [f"T{i:02}" for i in range(1, 40)]
    for scenario in scenarios:
        assert set(scenario["items"]) <= codes and scenario["items"]
    for item in items:
        code = item["id"]
        assert _entry(code) == (item["page_or_anchor"], item["proposed_api"], item["name"])
        cls = getattr(components, item["proposed_api"])
        assert cls.__module__.replace(".", "/")+".py" == item["proposed_module"]
        assert set(item["test_ids"]) == {t["id"] for t in scenarios if code in t["items"]}, code
        _signal(cls, item["signal"])
        key = item["proposed_api"]+"."+item["method"]
        schema = SCHEMAS[key]
        original = item["schema"]
        if schema != original:
            assert schema.startswith(original+", ") and all(
                part.endswith("?") for part in schema[len(original)+2:].split(", ")), key
        if code != "R03":  # 双源目标的字段由各来源自己的 TargetBatch 校验。
            assert {f["name"] for f in item["fields"]} <= cls._fields.keys(), key
        widget = cls()
        try:
            widget.set_config(**_defaults(item))
            getattr(widget, item["method"])(None)
            widget.reset_stream()
        finally:
            delete(widget)
    print("[通过] 原始清单中的 144 个模块、入口、更新方法、信号、配置示例及 39 个场景的条目关系")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--handoff", type=Path, help="可选的交接包 v1.0 路径")
    args = parser.parse_args()
    codes = {f"{k}{n:02}" for k, count in _FAMILY.items() for n in range(1, count+1)}
    assert len(_ENTRIES) == 126 and len(MOUNTS) == 18 and _ENTRIES.keys() | MOUNTS.keys() == codes
    assert _coverage().keys() == codes
    for code in sorted(codes):
        _, name, _ = _entry(code)
        cls = getattr(components, name)
        assert cls._title == code and issubclass(cls, QWidget) == (code in _ENTRIES), code
        widget = cls()
        try:
            key, = [k for k in SCHEMAS if k.startswith(name+".")]
            assert callable(getattr(widget, key.split(".")[1]))
            _signal(cls, "quality_changed(field: str, old: str, new: str)")
            assert widget.config().keys() == cls._defaults.keys()
            widget.set_texts(title=code)
            widget.reset_stream()
        finally:
            delete(widget)
    print("[通过] 144 个无数据实例与独立功能检查的对应关系，39 个场景的脚本索引完整")
    if args.handoff:
        _manifest(args.handoff, codes)


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
