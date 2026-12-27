# -*- coding: utf-8 -*-
"""让需要延迟挂载图表、蓝图的 Demo 窗口共享同一套原生表面准备逻辑。"""

from PySide6.QtGui import QGuiApplication, QSurface
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface


def _prepare_rhi_surface(window):
    app = QGuiApplication.instance()
    if app is None or app.platformName() in ("offscreen", "minimal", "minimalegl"):
        return
    # Qt 6.11/macOS 把 QWidget 顶层强制设为 MetalSurface 后，QRhiWidget 与
    # WebEngine 离屏帧会在 beginOffscreenFrame 崩溃；Cocoa 顶层交给 Qt 自管理。
    # Wayland 上提前创建原生句柄后再替换表面，首次挂载 QRhiWidget 时可能阻塞。
    # 由 Qt 按平台和实际子视口初始化，避免在组合器接管前改变表面类型。
    if app.platformName() == "cocoa" or app.platformName().startswith("wayland"):
        return
    api = QQuickWindow.graphicsApi()
    surface = {
        QSGRendererInterface.GraphicsApi.Direct3D11: QSurface.Direct3DSurface,
        QSGRendererInterface.GraphicsApi.Vulkan: QSurface.VulkanSurface,
        QSGRendererInterface.GraphicsApi.Metal: QSurface.MetalSurface,
        QSGRendererInterface.GraphicsApi.OpenGL: QSurface.OpenGLSurface,
    }.get(api)
    if surface is None:
        return
    window.winId()
    handle = window.windowHandle()
    if handle is not None and handle.surfaceType() != surface:
        # 首次嵌入 RHI 子控件时再切换会销毁重建可见顶层窗口。
        handle.setSurfaceType(surface)
