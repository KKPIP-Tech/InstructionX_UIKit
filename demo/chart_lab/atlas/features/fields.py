# -*- coding: utf-8 -*-
"""图鉴可调特性的声明。路径对应公开 option、组合函数入参或联动布局。"""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Field:
    """只记录离散选择和数值范围，避免在目录中持有真实数据与视口。"""

    title: str
    path: str
    choices: tuple = ()
    bounds: tuple = ()
    default: Any = None
    hint: str = ""
    requires: tuple = ()
    token: str = ""
    limit: int = 0

    def value(self, raw):
        if self.choices:
            return self.choices[raw][1]
        return raw

    def initial(self):
        return 0 if self.choices else self.default

    def describe(self, raw):
        if self.choices:
            return self.choices[raw][0]
        if self.token:
            return raw or "随主题"
        if self.limit:
            return raw.strip().replace("\n", " ") or "空文本"
        if self.bounds:
            return f"{raw:g}"
        return "开启" if raw else "关闭"

    def accepts(self, raw):
        if self.limit:
            return isinstance(raw, str) and len(raw) <= self.limit
        if self.token:
            from PySide6.QtGui import QColor
            return raw is None or isinstance(raw, str) and QColor.isValidColorName(raw)
        if self.choices:
            return type(raw) is int and 0 <= raw < len(self.choices)
        if self.bounds:
            return (type(raw) in (int, float) and self.bounds[0] <= raw <= self.bounds[1]
                    and (type(self.default) is float or type(raw) is int))
        return type(raw) is bool

    def outline(self, fields):
        if self.path.endswith(".borderColor"):
            width = self.path.removesuffix("Color")+"Width"
            if width in fields and fields[width].bounds[0] == 0:
                return width
        return None

    def active(self, values, fields):
        if width := self.outline(fields):
            if values.get(width, fields[width].initial()) == 0:
                return False
        return all(values.get(key, fields[key].initial()) in allowed and fields[key].active(values, fields)
                   for key, *allowed in self.requires)


def choice(title, path, *choices, hint="", when=()):
    return Field(title, path, tuple(choices), hint=hint, requires=when)


def color(title, path, token, *, when=()):
    return Field(title, path, token="color."+token, requires=when)


def text(title, path, default, limit=32, *, hint="", when=()):
    return Field(title, path, default=default, limit=limit, hint=hint, requires=when)


def flag(title, path, default=False, *, hint="", when=()):
    return Field(title, path, default=default, hint=hint, requires=when)


def number(title, path, initial, low, high, step=1, *, hint="", when=()):
    return Field(title, path, bounds=(low, high, step), default=initial, hint=hint, requires=when)


def form(*groups):
    """保留图下分组的阅读顺序。同图不允许两个互相覆盖的开关。"""
    result = {}
    for group, *items in groups:
        for field in items:
            if field.path in result:
                raise ValueError(f"重复的特性路径 {field.path}")
            result[field.path] = (group, field)
    return result


def activate(fields, values, key, raw):
    """调节子选项时联动启用必要的父选项。主动关闭父项不会丢掉原值。"""
    if not fields[key].accepts(raw):
        raise ValueError(f"不支持的特性 {key}")
    if width := fields[key].outline(fields):
        if raw is not None and values.get(width, fields[width].initial()) == 0:
            activate(fields, values, width, fields[width].initial() or 1.)
    for parent, *allowed in fields[key].requires:
        current = values.get(parent, fields[parent].initial())
        activate(fields, values, parent, current if current in allowed else allowed[0])
    if raw == fields[key].initial():
        values.pop(key, None)
    else:
        values[key] = raw


def paths(field):
    if field.path.startswith("$"):
        return tuple(dict.fromkeys(key for _, patch in field.choices for key in patch))
    if field.path.startswith("!visible."):
        return ("set_series_visible("+field.path.partition(".")[2]+")",)
    if field.path == "!brush":
        return ("set_brush_range",)
    if field.path.startswith("~"):
        return (field.path[1:],)
    return (field.path.removeprefix("@"),)


def terms(group, field):
    """目录与图下特性索引复用组名、样式名、配置字段和取值。"""
    return (group, field.title, field.hint, *paths(field), *(name for name, _ in field.choices))


def changes(fields, values):
    """只输出偏离初值且依赖条件满足的选项。未启用的值仍可在控件中恢复。"""
    for key in values:
        if key not in fields or not fields[key].accepts(values[key]):
            raise ValueError(f"不支持的特性 {key}")
    result = {}
    for key, field in fields.items():
        raw = values.get(key, field.initial())
        if raw == field.initial() or not field.active(values, fields):
            continue
        value = field.value(raw)
        if key.startswith("$"):
            result.update(value)
        else:
            result[key] = value
    return result
