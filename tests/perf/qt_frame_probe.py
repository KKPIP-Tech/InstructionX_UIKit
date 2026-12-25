# -*- coding: utf-8 -*-
"""真实窗口诊断的设备、事件和提交信号，不修改 Qt 的图形 API。"""

import time

from PySide6.QtGui import QRhiDriverInfo
from PySide6.QtWidgets import QApplication


class EventStats:
    """事件可能嵌套，只记录最长耗时与有界列表，避免相加重复统计。"""

    def __init__(self):
        self.longest = 0.0
        self.events = []
        self.started = time.perf_counter()


class ProfiledApplication(QApplication):
    """诊断用事件分发计时，记录每轮最慢的事件及其线程 CPU 时间。"""

    profiler = None

    def notify(self, receiver, event):
        profile = self.profiler
        if profile is None:
            return super().notify(receiver, event)
        target = type(receiver).__name__
        kind = event.type()
        elapsed = time.perf_counter()
        cpu = time.thread_time()
        try:
            return super().notify(receiver, event)
        finally:
            duration = 1000 * (time.perf_counter() - elapsed)
            if duration >= 30 or duration > profile.longest:
                profile.longest = max(profile.longest, duration)
                profile.events.append({
                    "event": kind.name, "receiver": target, "wall_ms": duration,
                    "thread_cpu_ms": 1000 * (time.thread_time() - cpu),
                    "at_ms": 1000 * (elapsed - profile.started),
                })
                if len(profile.events) > 16:
                    profile.events.sort(key=lambda entry: entry["wall_ms"], reverse=True)
                    del profile.events[16:]


def device_info(viewport):
    """从当前视口读取实际 QRhi 设备，保留未知类型。"""
    rhi = viewport.rhi()
    if rhi is None:
        raise RuntimeError("视口尚未创建 QRhi")
    driver = rhi.driverInfo()
    try:
        kind = QRhiDriverInfo.DeviceType(driver.deviceType).name
    except ValueError:
        kind = str(driver.deviceType)
    backend = getattr(viewport, "active_backend", None)
    return {
        "backend": backend() if backend else type(viewport).__name__, "api": rhi.backend().name,
        "device": bytes(driver.deviceName).decode("utf-8", "replace"),
        "type": kind, "vendor_id": driver.vendorId, "device_id": driver.deviceId,
        "target_pixels": viewport.renderTarget().pixelSize().toTuple(),
    }


def frame_signal(viewport):
    """优先记录真实提交。直接 Canvas 的兼容 frameSwapped 只是同一提交的别名。"""
    if hasattr(viewport, "frameSubmitted"):
        return "frameSubmitted"
    if hasattr(viewport, "frameSwapped"):
        return "frameSwapped"
    return None


def position_window(window, screen, width, height):
    """指定屏幕再确定逻辑尺寸，避免首次显示受不同 DPR 的光标所在屏幕干扰。"""
    window.setScreen(screen)
    area = screen.availableGeometry()
    window.move(area.left() + max(0, (area.width() - width) // 2),
                area.top() + max(0, (area.height() - height) // 2))
    window.resize(width, height)
