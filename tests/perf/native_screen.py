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


class _PendingClientSize(RuntimeError):
    """Qt 的 resize 已返回，X11 仍在显示上一次尺寸。"""


def _read_xcb_client(window):
    """直接读本进程的 X11 窗口。根窗口不含合成后的客户区时，grabWindow 可能只返回纯黑。"""
    from PySide6.QtGui import QGuiApplication

    handle = window.windowHandle()
    if handle is None or not handle.isExposed():
        raise RuntimeError("X11 测试窗口尚未显示")
    width, height = (window.size() * window.devicePixelRatioF()).toTuple()
    if not (0 < width <= 65535 and 0 < height <= 65535):
        raise ValueError(f"窗口物理尺寸无效 {width}×{height}")
    connection = QGuiApplication.instance().nativeInterface().connection()
    if not connection:
        raise RuntimeError("当前 Qt 会话没有 X11 连接")
    # 仅借用 Qt 已连接的 XCB 会话。取回已绘制的像素，不调用 QWidget.grab 触发重绘。
    xcb = ctypes.CDLL("libxcb.so.1")
    pointer = ctypes.c_void_p
    word = ctypes.c_uint32

    class Cookie(ctypes.Structure):
        _fields_ = [("sequence", ctypes.c_uint)]

    def bind(name, result, *args):
        func = getattr(xcb, name)
        func.argtypes, func.restype = args, result
        return func

    request = bind("xcb_get_image", Cookie, pointer, ctypes.c_uint8, word, ctypes.c_int16,
                   ctypes.c_int16, ctypes.c_uint16, ctypes.c_uint16, word)
    reply = bind("xcb_get_image_reply", pointer, pointer, Cookie, ctypes.POINTER(pointer))
    length = bind("xcb_get_image_data_length", ctypes.c_int, pointer)
    data = bind("xcb_get_image_data", pointer, pointer)
    free = ctypes.CDLL(None).free
    free.argtypes, free.restype = [pointer], None

    class Geometry(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint8), ("depth", ctypes.c_uint8),
                    ("sequence", ctypes.c_uint16), ("length", word), ("root", word),
                    ("x", ctypes.c_int16), ("y", ctypes.c_int16),
                    ("width", ctypes.c_uint16), ("height", ctypes.c_uint16)]

    get_geometry = bind("xcb_get_geometry", Cookie, pointer, word)
    geometry_reply = bind("xcb_get_geometry_reply", ctypes.POINTER(Geometry),
                          pointer, Cookie, ctypes.POINTER(pointer))
    xid = int(window.winId())
    error = pointer()
    geometry = geometry_reply(connection, get_geometry(connection, xid), ctypes.byref(error))
    try:
        if error or not geometry:
            raise RuntimeError("X11 无法查询测试窗口尺寸")
        actual = geometry.contents.width, geometry.contents.height
        # 放大时提前读会得到 BadMatch，缩小时提前读可能得到旧画面的左上角。
        if actual != (width, height):
            raise _PendingClientSize(f"请求 {width}×{height}，X11 实际 {actual[0]}×{actual[1]}")
    finally:
        free(geometry)
        free(error)

    error = pointer()
    # ZPixmap 带全部颜色平面。当前测试仅支持每像素四字节的本机真彩色画面。
    cookie = request(connection, 2, xid, 0, 0, width, height, 0xffffffff)
    response = reply(connection, cookie, ctypes.byref(error))
    try:
        if error or not response:
            code = ctypes.string_at(error, 2)[1] if error else None
            raise RuntimeError(f"X11 无法读取测试窗口客户区，错误码 {code}，尺寸 {width}×{height}")
        depth = ctypes.string_at(response, 2)[1]
        size = length(response)
        if depth not in (24, 32) or size != width * height * 4 or not data(response):
            raise RuntimeError(f"不支持的 X11 客户区格式 {width}×{height}，深度 {depth}，字节 {size}")
        pixels = ctypes.string_at(data(response), size)
        fmt = QImage.Format_RGB32 if depth == 24 else QImage.Format_ARGB32_Premultiplied
        return QImage(pixels, width, height, fmt).convertToFormat(QImage.Format_RGBA8888)
    finally:
        free(response)
        free(error)


def read_composed_client(window):
    """在 Qt 已提交目标帧后等待 Windows 桌面合成，只读一次客户区。"""
    if sys.platform == "win32":
        flush = ctypes.WinDLL("dwmapi").DwmFlush
        flush.argtypes = []
        flush.restype = ctypes.c_long
        status = flush()
        if status != 0:
            raise RuntimeError(f"等待桌面合成失败，HRESULT={status:#x}")
    return read_window_client(window)


def read_settled_client(window, timeout_ms=3000):
    """在测试主动调整大小后，等指定的物理尺寸真正生效，拒绝旧画面与截断图。"""
    from tests.perf.qt_window_check import wait_for_scene

    expected = window.size() * window.devicePixelRatioF()
    captured = None
    detail = ""

    def ready():
        nonlocal captured, detail
        current = window.size() * window.devicePixelRatioF()
        if current != expected:
            detail = f"当前 Qt 尺寸 {current.toTuple()}"
            return False
        try:
            captured = read_window_client(window)
        except _PendingClientSize as exc:
            detail = str(exc)
            return False
        if captured.isNull() or captured.size() != expected:
            raise RuntimeError(f"客户区尺寸 {captured.size().toTuple()}，期望 {expected.toTuple()}")
        return True

    try:
        wait_for_scene(ready, "窗口尺寸同步", timeout_ms)
    except AssertionError as exc:
        raise AssertionError(f"{exc}，目标 {expected.toTuple()}，{detail}") from exc
    return captured


def read_window_client(window):
    """读取指定测试窗口的客户区，不要求窗口置前，也不调用图表的重绘接口。

    Windows 的 PrintWindow 只用于检查窗口内容，不代替桌面实际呈现验证。
    """
    if sys.platform.startswith("linux"):
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.platformName() == "xcb":
            return _read_xcb_client(window)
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
