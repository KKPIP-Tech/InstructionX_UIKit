# -*- coding: utf-8 -*-
"""从真实线程执行一次生产者调用，将结果或原异常交回独立测试脚本。"""

from concurrent.futures import Future
from math import isfinite
from threading import Thread


def in_worker(callback, /, *args, timeout=10.0):
    """不泵 Qt 事件。只适合无需界面线程应答的有限任务，超时不强杀线程。"""
    if not isfinite(timeout) or timeout <= 0:
        raise ValueError("等待秒数必须为有限正数")
    completed = Future()

    def invoke():
        try:
            result = callback(*args)
        except BaseException as exc:
            completed.set_exception(exc)
        else:
            completed.set_result(result)

    # 子进程以失败退出时，挂起的生产者不能把整个测试墙拖到进程超时。
    name = getattr(callback, "__qualname__", type(callback).__name__)
    worker = Thread(target=invoke, name=name, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise AssertionError(f"后台任务 {name} 超过 {timeout:g} 秒仍未结束")
    return completed.result()
