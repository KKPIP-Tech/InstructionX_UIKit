# -*- coding: utf-8 -*-
"""真实窗口验收按平台读取屏幕合成结果，不属于 UIKit 运行时。"""

import ctypes
from ctypes import wintypes
import sys

from PIL import ImageGrab
from PySide6.QtGui import QImage


class _Rect(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


def grab_native_window(window):
    """Windows 保留客户区抓取，其他平台请求窗口所在屏幕的图像。"""
    if sys.platform != "win32":
        image = window.screen().grabWindow(int(window.winId())).toImage()
        if image.isNull():
            raise RuntimeError("窗口屏幕读取不可用，无法验证桌面合成")
        return image.convertToFormat(QImage.Format_RGBA8888)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(_Rect)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.ClientToScreen.restype = wintypes.BOOL
    rect = _Rect()
    origin = wintypes.POINT(0, 0)
    hwnd = int(window.winId())
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    if not user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        raise ctypes.WinError(ctypes.get_last_error())
    image = ImageGrab.grab(
        bbox=(origin.x + rect.left, origin.y + rect.top,
              origin.x + rect.right, origin.y + rect.bottom), all_screens=True)
    image = image.convert("RGBA")
    result = QImage(image.tobytes("raw", "RGBA"), image.width, image.height,
                    image.width * 4, QImage.Format_RGBA8888)
    if result.isNull():
        raise AssertionError("原生窗口屏幕抓取为空")
    return result.copy()
