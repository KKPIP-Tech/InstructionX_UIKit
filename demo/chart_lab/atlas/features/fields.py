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

    def value(self, raw):
        if self.choices:
            return self.choices[raw][1]
        return raw

    def initial(self):
        return 0 if self.choices else self.default

    def accepts(self, raw):
        if self.token:
            from PySide6.QtGui import QColor
            return raw is None or isinstance(raw, str) and QColor.isValidColorName(raw)
        if self.choices:
            return type(raw) is int and 0 <= raw < len(self.choices)
        if self.bounds:
            return (type(raw) in (int, float) and self.bounds[0] <= raw <= self.bounds[1]
                    and (type(self.default) is float or type(raw) is int))
        return type(raw) is bool

    def active(self, values, fields):
        return all(values.get(key, fields[key].initial()) in allowed for key, *allowed in self.requires)


def choice(title, path, *choices, hint="", when=()):
    return Field(title, path, tuple(choices), hint=hint, requires=when)


def color(title, path, token, *, when=()):
    return Field(title, path, token="color."+token, requires=when)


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
