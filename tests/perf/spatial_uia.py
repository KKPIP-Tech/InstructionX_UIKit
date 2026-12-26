# -*- coding: utf-8 -*-
"""独立 Windows 客户端。只读驱动创建的窗口，不改变焦点、指针或系统设置。"""

from contextlib import ExitStack
import ctypes as ct
from ctypes import wintypes as wt
import json
import sys
from uuid import UUID


def inspect(handle, pid):
    # 由 Windows SDK UIAutomationClient.h 的 IUIAutomation、IUIAutomationElement、
    # IUIAutomationElementArray 声明。旧版托管 API 没有 FullDescription 字段。
    value_type = ct.c_void_p
    output = ct.POINTER(value_type)
    ole = ct.OleDLL("ole32")
    variant = ct.OleDLL("oleaut32")
    guid = lambda s: (ct.c_ubyte*16).from_buffer_copy(UUID(s).bytes_le)

    class Variant(ct.Structure):
        _fields_ = (("kind", ct.c_ushort), ("reserved", ct.c_ushort*3),
                    ("data", value_type), ("extra", value_type))

    def call(obj, index, *types, status=ct.HRESULT):
        address = ct.cast(obj, ct.POINTER(ct.POINTER(value_type))).contents[index]
        return ct.WINFUNCTYPE(status, value_type, *types)(address)

    with ExitStack() as cleanup:
        ole.CoInitializeEx(None, 0)
        cleanup.callback(ole.CoUninitialize)

        def take(new):
            if not new:
                raise ValueError("系统没有返回无障碍对象")
            cleanup.callback(call(new, 2, status=ct.c_ulong), new)
            return new

        def child(obj, method, types=(), args=()):
            new = value_type()
            call(obj, method, *types, output)(obj, *args, ct.byref(new))
            return take(new)

        def prop(node, key):
            v = Variant()
            call(node, 10, ct.c_int, ct.POINTER(Variant))(node, key, ct.byref(v))
            try:
                if v.kind == 8:   # VT_BSTR
                    return ct.wstring_at(v.data) if v.data else ""
                if v.kind == 3:   # VT_I4
                    return int(v.data or 0)
                if v.kind == 11:  # VT_BOOL
                    return bool((v.data or 0) & 0xffff)
                return None
            finally:
                variant.VariantClear(ct.byref(v))

        client = value_type()
        ole.CoCreateInstance(ct.byref(guid("ff48dba4-60ef-4201-aa87-54103eef594e")), None, 1,
                             ct.byref(guid("30cbe57d-d9d0-452a-ab13-7ac5ac4825ee")), ct.byref(client))
        take(client)
        root = child(client, 6, (wt.HWND,), (handle,))
        if prop(root, 30002) != pid or prop(root, 30005) != "SpatialView UIA":
            raise ValueError("窗口进程或标题不符")
        condition = child(client, 21)
        nodes = child(root, 6, (ct.c_int, value_type), (4, condition))
        count = ct.c_int()
        call(nodes, 3, ct.POINTER(ct.c_int))(nodes, ct.byref(count))
        values = []
        for i in range(count.value):
            node = child(nodes, 4, (ct.c_int,), (i,))
            if prop(node, 30002) != pid:
                raise ValueError("子对象不属于测试进程")
            values.append(dict(name=prop(node, 30005), description=prop(node, 30159),
                               focusable=prop(node, 30009), enabled=prop(node, 30010),
                               offscreen=prop(node, 30022)))
        return dict(nodes=values)


if __name__ == "__main__":
    print(json.dumps(inspect(int(sys.argv[1]), int(sys.argv[2]))))
