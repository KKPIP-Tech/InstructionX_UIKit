# -*- coding: utf-8 -*-
"""独立仿真时钟。没有 Qt、设备、共享锁或控制接口，仅量化桌面调度的抖动和超期。"""

from __future__ import annotations

from array import array
from math import ceil, sin
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns as now, sleep


def sample(start, stop, period):
    """绝对时间线上的每个周期都产生一条记录。预分配，采集结束后统一写出。"""
    if not (0 < start < stop and period > 0):
        raise ValueError("周期参数无效")
    n = (stop-start+period-1)//period
    times = array("q", [0]) * (2*n)
    accumulator = 0.
    for i in range(n):
        scheduled = start+i*period
        remaining = scheduled-now()
        if remaining > 0:
            sleep(remaining/1e9)
        times[2*i] = now()
        accumulator = .99*accumulator+.01*sin(i*.1)
        times[2*i+1] = now()
    return times


def summary(times, folder, start, stop, period, deadline):
    from tests.perf.spatial_freshness import table
    if len(times) != 2*((stop-start+period-1)//period):
        raise ValueError("周期采样不完整")
    entries = []
    late = longest = consecutive = 0
    for tick in range(len(times)//2):
        begin, end = times[2*tick:2*tick+2]
        scheduled = start+tick*period
        if begin < scheduled or end < begin:
            raise ValueError("采样时间顺序错误")
        excess = max(0, end-scheduled-deadline)
        late += int(excess > 0)
        consecutive = consecutive+1 if excess else 0
        longest = max(longest, consecutive)
        offset = begin-times[2*tick-2]-period if tick else None
        entries.append(dict(tick=tick, scheduled_ns=scheduled, start_ns=begin, finish_ns=end,
                            delay_ns=begin-scheduled, execution_ns=end-begin, overrun_ns=excess,
                            jitter_ns=offset, abs_jitter_ns=abs(offset) if offset is not None else None))
    table(folder/"control.csv", entries)
    metrics = {}
    for name in ("delay_ns", "execution_ns", "abs_jitter_ns", "overrun_ns"):
        values = sorted(e[name] for e in entries if e[name] is not None)
        if values:
            metrics[name] = {f"p{q}": values[ceil(len(values)*q/100)-1] for q in (50, 95, 99, 100)}
    return dict(simulation_only=True, controller=False, period_ns=period, deadline_ns=deadline,
                count=len(entries), overruns=late, consecutive_overruns=longest, metrics=metrics)


class Control:
    """子进程先启动并报就绪，父进程在采集前只传一次时间区间。"""

    def __init__(self, period_us=10000, deadline_us=10000):
        if not (100 <= period_us <= 1_000_000 and 0 < deadline_us <= 1_000_000):
            raise ValueError("仿真周期或期限无效")
        self.period, self.deadline = period_us*1000, deadline_us*1000
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.process = subprocess.Popen([sys.executable, "-I", "-S", "-u", str(Path(__file__).resolve())],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        creationflags=flags)
        if self.process.stdout.readline() != b"ready\n":
            self.close()
            raise RuntimeError("仿真进程启动失败")

    def launch(self, start, stop):
        self.start, self.stop = start, stop
        self.process.stdin.write(f"{start} {stop} {self.period}\n".encode())
        self.process.stdin.flush()

    def report(self, folder):
        remaining = max(0, self.stop-now())/1e9
        data, error = self.process.communicate(timeout=remaining+10.)
        if self.process.returncode or error:
            raise RuntimeError(error.decode(errors="replace"))
        times = array("q", data)
        return dict(summary(times, folder, self.start, self.stop, self.period, self.deadline),
                    pid=self.process.pid, parent_pid=os.getpid())

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=5)
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            stream.close()


if __name__ == "__main__":
    sys.stdout.buffer.write(b"ready\n")
    sys.stdout.buffer.flush()
    args = tuple(map(int, sys.stdin.buffer.readline().split()))
    sys.stdout.buffer.write(sample(*args).tobytes())
