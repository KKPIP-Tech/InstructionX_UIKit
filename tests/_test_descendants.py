# -*- coding: utf-8 -*-
"""超时脚本的子进程持有一字节文件锁，父测试通过重新加锁核对它是否真的退出。"""

import os
from pathlib import Path
import time


def lock(file):
    file.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def script():
    """使用父脚本与工作子进程共同复现 Windows 虚拟环境启动器的层级。"""
    return f"""from pathlib import Path
import subprocess, sys, time
sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})
from _test_descendants import lock

if len(sys.argv) > 1 and sys.argv[1] == "worker":
    with open("worker.lock", "w+b") as f:
        f.write(b"1")
        f.flush()
        lock(f)
        Path("worker.ready").touch()
        print("等待超时", flush=True)
        deadline = time.monotonic()+12
        while not Path("worker.stop").exists():
            if time.monotonic() >= deadline:
                Path("worker.expired").touch()
                break
            time.sleep(.02)
else:
    subprocess.run([sys.executable, __file__, "worker"], check=True)
"""


def check_released(root):
    """只在子进程取得锁之后才允许判定清理成功。断言失败也通知子进程退出。"""
    try:
        assert not (root/"worker.expired").exists(), "超时后仍在等工作进程自行退出"
        assert (root/"worker.ready").exists(), "工作进程未获得锁，不能核对超时清理"
        deadline = time.monotonic() + 2
        with (root/"worker.lock").open("r+b") as file:
            while True:
                try:
                    lock(file)
                    return
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise AssertionError("超时后工作进程仍持有锁") from exc
                    time.sleep(.02)
    finally:
        (root/"worker.stop").touch()
