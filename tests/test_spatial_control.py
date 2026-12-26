# -*- coding: utf-8 -*-
"""独立的调度时钟只记录时间。暂停父进程时仍需产出完整子进程记录。"""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from tempfile import TemporaryDirectory
from time import perf_counter_ns as now, sleep
from tests.perf.spatial_control import Control, summary


def main():
    with TemporaryDirectory() as tmp:
        target = Path(tmp)
        r = summary([0, 3, 13, 14, 32, 33, 34, 35], target, 0, 40, 10, 8)
        assert r["overruns"] == 1 and r["consecutive_overruns"] == 1
        assert r["metrics"]["overrun_ns"]["p100"] == 5
        assert r["metrics"]["abs_jitter_ns"]["p100"] == 9
        assert r["metrics"]["execution_ns"]["p100"] == 3
    with TemporaryDirectory() as tmp:
        control = Control()
        try:
            start = now()+50_000_000
            control.launch(start, start+350_000_000)
            sleep(.45)
            result = control.report(Path(tmp))
            assert result["count"] == 35 and result["pid"] != os.getpid()
            assert result["simulation_only"] and not result["controller"]
            assert (Path(tmp)/"control.csv").read_text().count("\n") == 36
        finally:
            control.close()
    print("[通过] 仿真进程隔离、间隔偏差及超期时长和计数")


if __name__ == "__main__":
    main()
