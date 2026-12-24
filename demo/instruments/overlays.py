# -*- coding: utf-8 -*-
"""附属图层与变体的教程。每个示例在自己的真实宿主上操作并可独立运行。"""

from functools import lru_cache
from inspect import getdoc

from InstructionX_UIKit import components

from ..manual.examples import Lesson
from . import overlay_examples


# 条目编号、首选宿主页、示例函数、公开类、标题。
MOUNTS = {
    "R04": ("marine_radar", "bearing_range_tool", "BearingRangeTool", "电子方位线与活动距圈"),
    "R03": ("marine_radar", "vessel_target_layer", "VesselTargetLayer", "AIS 与雷达跟踪目标"),
}


@lru_cache(maxsize=32)
def attached(key):
    result = []
    for code, (host, anchor, name, title) in sorted(MOUNTS.items()):
        if host == key:
            build = getattr(overlay_examples, anchor)
            lesson = Lesson(build, *getdoc(build).split("\n\n"))
            result.append((code, name, title, lesson))
    return tuple(result)


def types_for(key):
    return tuple(getattr(components, name) for _, name, _, _ in attached(key))


def sections_for(key):
    from InstructionX_UIKit.components import CheckBox
    from ..manual.code import CodeSample
    from ..pages.common import Section, hint_label
    sections = []
    for code, name, title, lesson in attached(key):
        section = Section(name + " · " + title, description=lesson.action)
        section.instrument_anchor = name
        view = lesson.build()
        view.setParent(section)
        view.setMinimumHeight(max(232, min(view.height(), 440)))
        section.layout().addWidget(view)
        layer = view.layers()[-1]
        toggle = CheckBox("显示 " + title, parent=section)
        toggle.setChecked(True)
        toggle.toggled.connect(layer.set_visible)
        section.layout().addWidget(toggle)
        section.layout().addWidget(hint_label(lesson.note))
        section.layout().addWidget(CodeSample(section, lesson, name=name))
        sections.append(section)
    return sections
