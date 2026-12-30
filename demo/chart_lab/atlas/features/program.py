# -*- coding: utf-8 -*-
"""同一组变更用于原生预览和独立脚本。代码只写出变动项与公开配置路径。"""

from copy import deepcopy
from inspect import signature


def inputs(entry, edits):
    """以 @ 区分原始数据或组合模板的参数，播放时每一帧都沿用。"""
    arguments = {key[1:]: value for key, value in edits.items() if key.startswith("@")}
    if arguments:
        signature(entry.source).bind(0, **arguments)
    return arguments


def ratio(entry, edits):
    return edits.get("ratio", (3, 1) if entry.key == "priceVolume" else (1, 1))


def _option(path):
    return not path.startswith(("@", "!", "~")) and path != "ratio"


def commands(edits, previous=None):
    """涉及视口状态的变更只能通过公共方法设置。返回同一组可导出的调用参数。"""
    before = previous or {}
    for key in dict.fromkeys([*edits, *before]):
        if key.startswith("!visible."):
            yield "set_series_visible", (key.partition(".")[2], edits.get(key, True))
        elif key == "!brush":
            yield "set_brush_range", edits.get(key, (None, None))


def _parts(path):
    return [int(key) if key.isdecimal() else key for key in path.split(".")]


def _assign(target, keys, value):
    key, *rest = keys
    if key == "*":
        for item in target:
            _assign(item, rest, value)
    elif not rest:
        target[key] = deepcopy(value)
    else:
        if isinstance(target, dict):
            target.setdefault(key, {})
        _assign(target[key], rest, value)


def _factors(edits):
    return tuple(edits.get(f"~grid3D.scale.{i}", 1.) for i in range(3))


def apply(config, edits):
    """只修改刚由 Demo 构造的帧，禁止改写持久的选项声明或真实图表的内部状态。"""
    for path, value in edits.items():
        if _option(path):
            _assign(config, _parts(path), value)
    factors = _factors(edits)
    if factors != (1., 1., 1.):
        grid = config["grid3D"]
        grid["scale"] = tuple(a*b for a, b in zip(grid["scale"], factors))
    return config


def _line(name, keys, value, prefix=""):
    key, *rest = keys
    if key == "*":
        return (f"{prefix}for layer in {name}:\n"
                + _line("layer", rest, value, prefix+"    "))
    if not rest:
        return f"{prefix}{name}[{key!r}] = {value!r}\n"
    if isinstance(key, int) or isinstance(rest[0], int) or rest[0] == "*":
        ref = f"{name}[{key!r}]"
    else:
        ref = f"{name}.setdefault({key!r}, {{}})"
    return _line(ref, rest, value, prefix)


def assignments(edits):
    lines = "".join(_line("option", _parts(path), value) for path, value in edits.items()
                    if _option(path))
    factors = _factors(edits)
    if factors != (1., 1., 1.):
        lines += ('grid = option["grid3D"]\n'
                  f'grid["scale"] = tuple(a*b for a, b in zip(grid["scale"], {factors!r}))\n')
    return lines


def call(entry, frame, edits):
    options = "".join(f", {key}={value!r}" for key, value in inputs(entry, edits).items())
    return f"{entry.key}({frame}{options})"
