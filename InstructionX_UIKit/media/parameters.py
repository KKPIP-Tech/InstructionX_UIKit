# -*- coding: utf-8 -*-
"""检查器字段。宿主提供名称、单位、边界、默认值和动画能力。"""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class ClipParameter:
    path: str
    label: str
    minimum: float | None = None
    maximum: float | None = None
    step: float = 1
    unit: str = ""
    default: object = None
    animatable: bool = False
    read_only: bool = False
    kind: str = "number"
    choices: tuple = ()
    group: str = ""

    def __post_init__(self):
        object.__setattr__(self, "choices", tuple(self.choices))
        if (not self.path or not self.label or not isfinite(self.step) or self.step <= 0
                or self.kind not in ("number", "integer", "text", "enum", "bool")
                or (self.kind == "enum" and not self.choices)):
            raise ValueError("字段名称、步长或类型无效")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("字段最小值超过最大值")

    def validate(self, value):
        if self.kind in ("number", "integer"):
            if type(value) not in (int, float) or not isfinite(value):
                return False
            return ((self.kind != "integer" or int(value) == value)
                    and (self.minimum is None or self.minimum <= value)
                    and (self.maximum is None or value <= self.maximum))
        if self.kind == "bool":
            return type(value) is bool
        if self.kind == "enum":
            return value in self.choices
        return isinstance(value, str)
