# -*- coding: utf-8 -*-
"""Qt 自动选择图形后端的跨平台验收策略。"""

import platform


_PLATFORM_BACKENDS = {
    "Windows": {"Direct3D11", "Vulkan", "OpenGL", "Software"},
    "Linux": {"Vulkan", "OpenGL", "Software"},
    "Darwin": {"Metal", "Vulkan", "Software"},
}


def backend_name(value):
    """返回 Qt 图形 API 的稳定名称。"""
    return getattr(value, "name", str(value))


def backend_supported(value, system=None):
    """判断 Qt 自动选择的后端是否属于当前平台允许集合。"""
    name = backend_name(value)
    allowed = _PLATFORM_BACKENDS.get(
        system or platform.system(),
        {"Direct3D11", "Metal", "Vulkan", "OpenGL", "Software"},
    )
    return name in allowed
