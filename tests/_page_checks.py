# -*- coding: utf-8 -*-
"""让导航、页面选择、实际显示内容和截图的归属相互校验。"""

from demo.pages import NAV


def close_renderers(app, timeout_ms=75000):
    """先让异步图表回调结束，再释放测试持有的隐藏页面。"""
    from PySide6.QtCore import QEvent
    from InstructionX_UIKit.components.math_render import MathRenderHub
    from InstructionX_UIKit.mermaid import MermaidRenderHub
    from tests.perf.qt_window_check import wait_for_scene

    hub = MermaidRenderHub.instance()
    wait_for_scene(lambda: not (hub._busy or hub._jobs or hub._pending),
                   "Mermaid 渲染队列与回调结束", timeout_ms)
    MathRenderHub.instance().shutdown(10)
    hub.shutdown()
    page = hub._page
    if page is not None:
        page.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        hub._page = None


def run_page_process(app, main):
    """在独立入口验证回调异常，覆盖应用释放期间的最后一轮事件。"""
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        try:
            return main()
        finally:
            finish_page_process(app)


def finish_page_process(app):
    """仅独立脚本入口调用。让 Qt 在 Python 开始清理模块前结束页面资源。"""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    from shiboken6 import isValid

    app.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[验收] 开始关闭页面进程的 Qt 应用", flush=True)
    app.shutdown()
    if isValid(app) or QApplication.instance() is not None:
        raise RuntimeError("逐页对照的应用未关闭")
    print("[验收] 页面进程已关闭 Qt 应用", flush=True)


def page_keys(leaves, requested=None):
    """先检查侧栏是否漏页，按导航顺序选取集合。显式点名的页面必须逐个命中。"""
    catalog = [key for _, _, pages in NAV for key, _, _ in pages]
    keys = [key for key, _, _ in leaves]
    if not catalog or len(catalog) != len(set(catalog)):
        raise AssertionError("手册目录为空或存在重复页面")
    if keys != catalog:
        missing = sorted(set(catalog) - set(keys))
        extra = sorted(set(keys) - set(catalog))
        raise AssertionError(f"导航条目或顺序不符，缺少 {missing}，额外 {extra}")
    for key, _, item in leaves:
        if item._page_key != key:
            raise AssertionError(f"{key} 绑定到了其他导航项 {item._page_key}")
    if requested is None:
        return keys
    selected = set(requested)
    if not selected or len(requested) != len(selected):
        raise ValueError("指定的页面列表为空或包含重复项")
    if unknown := selected - set(keys):
        raise ValueError(f"找不到指定的页面 {sorted(unknown)}")
    return [key for key in keys if key in selected]


def page_shard(keys, index, count):
    """按导航顺序交错分组，让各组都包含轻重页面。下标从 1 开始。"""
    if not 1 <= index <= count <= len(keys):
        raise ValueError("分组编号、组数与页面数不符")
    return keys[index - 1::count]


def current_page(window, key):
    """页面尚未加载、切换无效和空白占位都不能用上一个页面的截图代替。"""
    page = window._page_cache.get(key)
    if window._current != key or page is None or window._stack._current is not page:
        raise AssertionError(f"预期显示 {key}，当前为 {window._current}，请核对页面栈")
    if not page.isVisible() or page.visibleRegion().isEmpty():
        raise AssertionError(f"{key} 页面不可见")
    return page
