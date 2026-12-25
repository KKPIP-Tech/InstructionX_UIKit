# -*- coding: utf-8 -*-
"""在独立进程采样系统内存，退出或异常时等待采样文件写完。"""

from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys


@contextmanager
def memory_trace(path):
    """使用测试进程自身的 PID，避免把虚拟环境的启动器误当被测程序。"""
    if path is None:
        yield
        return
    if sys.platform != "win32":
        raise RuntimeError("当前系统不支持可选的 Windows 内存计数器")
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"内存报告已存在 {path}")
    script = Path(__file__).with_name("run_memory_pressure.py")
    with subprocess.Popen(
        [sys.executable, str(script), "--controlled", "--pid", str(os.getpid()),
         "--interval", "0.25", "--output", str(path)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as child:
        try:
            if child.stdout.readline().strip() != "就绪":
                raise RuntimeError("系统内存采样启动失败")
            yield
        finally:
            child.stdin.close()
            if child.wait(timeout=30):
                raise RuntimeError("系统内存采样异常终止")
