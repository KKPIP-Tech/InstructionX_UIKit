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


def read_window_client(window):
    """读取指定测试窗口的客户区，不要求窗口置前，也不调用图表的重绘接口。

    Windows 的 PrintWindow 只用于检查窗口内容，不代替桌面实际呈现验证。
    """
    if sys.platform != "win32":
        return grab_native_window(window)
    user = ctypes.WinDLL("user32", use_last_error=True)
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)

    def bind(library, name, result, *args):
        function = getattr(library, name)
        function.argtypes = args
        function.restype = result
        return function

    handle, number = wintypes.HANDLE, ctypes.c_int
    get_rect = bind(user, "GetClientRect", number, handle, ctypes.POINTER(_Rect))
    get_dc = bind(user, "GetDC", handle, handle)
    release_dc = bind(user, "ReleaseDC", number, handle, handle)
    capture = bind(user, "PrintWindow", number, handle, handle, wintypes.UINT)
    create_dc = bind(gdi, "CreateCompatibleDC", handle, handle)
    create_bitmap = bind(gdi, "CreateCompatibleBitmap", handle, handle, number, number)
    select = bind(gdi, "SelectObject", handle, handle, handle)
    delete_dc = bind(gdi, "DeleteDC", number, handle)
    delete_bitmap = bind(gdi, "DeleteObject", number, handle)
    get_bits = bind(gdi, "GetDIBits", number, handle, handle, number, number,
                    ctypes.c_void_p, ctypes.c_void_p, number)
    hwnd = int(window.winId())
    rect = _Rect()
    if not get_rect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    width, height = rect.right - rect.left, rect.bottom - rect.top
    assert width > 0 and height > 0
    source = get_dc(hwnd)
    if not source:
        raise ctypes.WinError(ctypes.get_last_error())
    dc = bitmap = None
    try:
        dc = create_dc(source)
        bitmap = create_bitmap(source, width, height)
        if not dc or not bitmap:
            raise ctypes.WinError(ctypes.get_last_error())
        previous = select(dc, bitmap)
        if not previous:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            # PW_CLIENTONLY | PW_RENDERFULLCONTENT，包含加速合成的子视口。
            if not capture(hwnd, dc, 0x01 | 0x02):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            select(dc, previous)

        # BITMAPINFOHEADER，负高度表示首行在上，单平面 32 位与 RGB32 对应。
        header = (ctypes.c_int32 * 11)(40, width, -height, 1 | (32 << 16))
        result = QImage(width, height, QImage.Format_RGB32)
        assert not result.isNull()
        address = ctypes.addressof(ctypes.c_char.from_buffer(result.bits()))
        if get_bits(dc, bitmap, 0, height, address, ctypes.byref(header), 0) != height:
            raise ctypes.WinError(ctypes.get_last_error())
        return result.convertToFormat(QImage.Format_RGBA8888)
    finally:
        if bitmap:
            delete_bitmap(bitmap)
        if dc:
            delete_dc(dc)
        release_dc(hwnd, source)
