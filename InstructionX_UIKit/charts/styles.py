# -*- coding: utf-8 -*-
"""显式图表预设。缺省和插件参数不进入新样式解析。"""

from collections.abc import Mapping
from math import isfinite
from numbers import Real

from PySide6.QtGui import QColor

from ..theme import T
from ._utils import warn_once

PRESETS = ("analysis", "monitor", "report")
_STYLES = ("itemStyle", "lineStyle", "areaStyle", "upperLineStyle", "lowerLineStyle")
_STATES = ("emphasis", "select", "blur")


def preset(option):
    style = option.get("chartStyle")
    if not isinstance(style, Mapping):
        return None
    name = style.get("preset")
    if name in PRESETS:
        return name
    if name is not None:
        warn_once("unknown-chart-preset", f"未知图表预设 {name!r}，使用原有样式")
    return None


def colors(option, base):
    if not preset(option):
        return base
    palette = option["chartStyle"].get("palette")
    if palette == "semantic":
        return [T("color.primary"), T("color.success"), T("color.warning"), T("color.danger")]
    if palette == "distinct":
        return base[::2] + base[1::2]
    return base


def grid_color(option):
    result = QColor(T("color.border"))
    if preset(option) == "monitor":
        result.setAlphaF(.45)
    return result


def _number(value, path, maximum=None):
    if (isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value)
            or value < 0 or maximum is not None and value > maximum):
        raise ValueError(f"{path} 数值超出范围")
    return value


def _color(value, path):
    if not isinstance(value, (QColor, str)) or not QColor(value).isValid():
        raise ValueError(f"{path} 需要有效颜色")


def _check(obj, path, kind):
    if not isinstance(obj, Mapping):
        raise TypeError(f"{path} 需要样式映射")
    for name, value in obj.items():
        key = f"{path}.{name}"
        if name == "opacity":
            _number(value, key, 1)
        elif name in ("width", "borderWidth", "radius"):
            _number(value, key)
        elif name in ("color", "borderColor") and value is not None:
            _color(value, key)
        elif name == "cap" and value not in ("butt", "round", "square"):
            raise ValueError(f"{key} 线帽不受支持")
        elif name == "join" and value not in ("bevel", "round", "miter"):
            raise ValueError(f"{key} 连接方式不受支持")
        elif name == "gradient":
            if kind not in ("rangeArea", "rangeBar", "histogram", "waterfall", "profile"):
                raise ValueError(f"{key} 当前系列不支持该渐变")
            if not isinstance(value, (list, tuple)) or not 2 <= len(value) <= 32:
                raise ValueError(f"{key} 需要 2 至 32 个渐变停靠点")
            last = -1
            for i, stop in enumerate(value):
                if not isinstance(stop, (list, tuple)) or len(stop) != 2:
                    raise ValueError(f"{key}[{i}] 需要位置与颜色")
                offset = _number(stop[0], f"{key}[{i}]", 1)
                if offset <= last:
                    raise ValueError(f"{key}[{i}] 位置没有严格递增")
                _color(stop[1], f"{key}[{i}]")
                last = offset


def validate(opt, path):
    for state in (None, *_STATES):
        current = opt if state is None else opt.get(state)
        if not isinstance(current, Mapping):
            continue
        prefix = path if state is None else f"{path}.{state}"
        for key in _STYLES:
            if key in current and current[key] is not None:
                kind = "profile" if opt.get("chartMode") == "profile" else opt.get("type", "line")
                _check(current[key], f"{prefix}.{key}", kind)


def effective(option, item, index, state=None):
    """不写入原始配置，只复制有差异的样式字段。显式零和 False 有效。"""
    mode = preset(option)
    kind = item.get("type", "line")
    from .extensions import adapter, native
    if not (adapter(item) or (mode and native(kind))):
        return item
    if not mode and state is None:
        return item
    result = dict(item)
    if mode and kind in ("line", "rangeArea", "lines"):
        width = {"analysis": 2., "monitor": 1.8, "report": 2.5}[mode]
        pattern = "solid" if mode == "monitor" else ("solid", "dashed", "dotted")[index % 3]
        result["lineStyle"] = {"width": width if kind != "rangeArea" else width * .6,
                               "type": pattern, **(item.get("lineStyle") or {})}
        if kind == "line":
            result.setdefault("showSymbol", False if mode == "monitor" else "auto")
        if kind == "rangeArea":
            result["areaStyle"] = {"opacity": .18 if mode == "monitor" else .25,
                                   **(item.get("areaStyle") or {})}
    if state is not None and isinstance(item.get(state), Mapping):
        for key, value in item[state].items():
            if key in _STYLES and isinstance(value, Mapping):
                result[key] = {**(result.get(key) or {}), **value}
            elif key in ("color", "symbol", "symbolSize", "showSymbol"):
                result[key] = value
    return result
