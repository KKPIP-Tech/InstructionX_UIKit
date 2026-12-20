# -*- coding: utf-8 -*-
"""Qt 自动选择图形后端的跨平台验收策略。"""

import platform


_PLATFORM_BACKENDS = {
    "Windows": {"Direct3D11", "Direct3D12", "Vulkan", "OpenGL", "Software"},
    "Linux": {"Vulkan", "OpenGL", "Software"},
    "Darwin": {"Metal", "Vulkan", "Software"},
}


def backend_name(value):
    """返回 Qt 图形 API 的稳定名称。"""
    name = getattr(value, "name", str(value))
    # 同一设备在 QRhi.Implementation 和视口 API 枚举中使用不同名称。
    return {"D3D11": "Direct3D11", "D3D12": "Direct3D12",
            "OpenGLES2": "OpenGL"}.get(name, name)


def backend_supported(value, system=None):
    """判断 Qt 自动选择的后端是否属于当前平台允许集合。"""
    name = backend_name(value)
    allowed = _PLATFORM_BACKENDS.get(
        system or platform.system(),
        {"Direct3D11", "Direct3D12", "Metal", "Vulkan", "OpenGL", "Software"},
    )
    return name in allowed


def verify_rhi(view, api):
    """检查 Qt 报告的 API、实际设备以及可用的硬件后端名称。"""
    name = backend_name(api)
    assert backend_supported(name) and name != "Software", name
    device = view.rhi()
    assert device is not None, "未初始化 QRhi"
    assert backend_name(device.backend()) == name, (device.backend(), name)
