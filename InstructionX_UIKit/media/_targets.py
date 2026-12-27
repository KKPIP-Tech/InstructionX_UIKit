# -*- coding: utf-8 -*-
"""媒体手柄使用逻辑像素命中。图形点径与交互密度分开。"""

from ..tokens import DENSITY_PROFILES


def hit_size(widget):
    """优先取最近的密度根。运行时创建的子部件也能继承当前档位。"""
    while widget is not None:
        value = widget.property("density")
        if value in DENSITY_PROFILES:
            return DENSITY_PROFILES[value].hit_target
        widget = widget.parentWidget()
    return DENSITY_PROFILES["standard"].hit_target


def edge_radius(widget, desktop):
    """触控放大边界的操作区。桌面保留原有精修边缘与框内平移的分区。"""
    target = hit_size(widget)
    return target / 2 if target == DENSITY_PROFILES["touch"].hit_target else desktop
