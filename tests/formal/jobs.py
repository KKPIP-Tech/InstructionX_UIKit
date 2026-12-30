# -*- coding: utf-8 -*-
"""在独立进程的主线程运行 Qt 回放。父进程只负责汇总，不跨线程借用控件。"""

from concurrent.futures import Future, ProcessPoolExecutor, as_completed
from multiprocessing import get_context
import os


def workers(selection, requested):
    if not selection or len(set(selection)) != len(selection):
        raise ValueError("模型选择为空或重复")
    count = (os.process_cpu_count() or os.cpu_count() or 1) if requested is None else requested
    if count < 1:
        raise ValueError("并行数必须为正整数")
    return min(count, len(selection))


def completed(selection, jobs, run, *args):
    """每份任务只入队一次。按完成顺序向调用方交付名称和结果，单路保留原调用方式。"""
    count = workers(selection, jobs)
    if count == 1:
        for name in selection:
            result = Future()
            try:
                result.set_result(run(name, *args))
            except Exception as exc:
                result.set_exception(exc)
            yield name, result
        return
    # 避免继承父进程的 Qt 线程、后台队列和文件句柄。
    with ProcessPoolExecutor(max_workers=count, mp_context=get_context("spawn")) as pool:
        tasks = {pool.submit(run, name, *args): name for name in selection}
        for task in as_completed(tasks):
            yield tasks[task], task
