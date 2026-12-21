# -*- coding: utf-8 -*-
"""可独立查看的演示条目。分类页、检索和示例选择器共用此索引。"""

from dataclasses import dataclass
from functools import lru_cache

from . import motion


@dataclass(frozen=True)
class Example:
    key: str
    group: str
    name: str
    title: str
    summary: str
    signature: str
    detail: str

    @property
    def label(self):
        return f"{self.name}  {self.title}"

    @property
    def route(self):
        return f"{self.key}#example/{self.name}"

    def source(self, card, runnable=False):
        if self.key == "basic_widgets":
            from . import native_examples
            return native_examples.source(self, runnable=runnable)
        if self.key == "charts":
            from . import chart_examples
            return chart_examples.source(card, runnable=runnable)
        return motion.source(self.name, self.title, card.opts, runnable=runnable)


@lru_cache(maxsize=16)
def examples(key):
    """读取预设元数据，不构造参数卡或图表。"""
    if key in motion.SECTIONS:
        return tuple(Example(key, group, name, title, *motion.description(name))
                     for group, items in motion.SECTIONS[key] for name, title in items)
    if key == "charts":
        from . import chart_examples
        return tuple(Example(key, *row) for row in chart_examples.entries())
    if key == "basic_widgets":
        from . import native_examples
        return tuple(Example(key, *row, "") for row in native_examples.entries())
    return ()
