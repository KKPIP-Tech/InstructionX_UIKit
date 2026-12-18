# -*- coding: utf-8 -*-
"""真实性能资源采样的平台适配回归（直接运行）。"""

import importlib.util
from pathlib import Path
import sys
import types


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SCRIPT = ROOT / "tests" / "perf" / "run_realtime.py"


def memory_sampling():
    import csv
    import os
    import tempfile
    import time
    from tests.perf.memory_trace import memory_trace

    with memory_trace(None):
        pass
    if sys.platform != "win32":
        try:
            with memory_trace(ROOT / "temp/unsupported-memory.csv"):
                raise AssertionError("其他系统不能生成 Windows 内存报告")
        except RuntimeError:
            return

    (ROOT / "temp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "temp") as directory:
        path = Path(directory) / "pressure.csv"
        try:
            with memory_trace(path):
                time.sleep(1)
                raise ValueError("模拟测试异常")
        except ValueError as exc:
            assert str(exc) == "模拟测试异常"
        before = path.read_bytes()
        rows = list(csv.DictReader(before.decode("utf-8").splitlines()))
        assert len(rows) >= 2
        assert all(int(row["pid"]) == os.getpid() for row in rows)
        assert all(int(row["physical_bytes"]) > 0 and float(row["available_mib"]) >= 0
                   for row in rows)
        assert all(float(b["time"]) > float(a["time"]) for a, b in zip(rows, rows[1:]))
        # 受限桌面或不支持的结构允许空值，但不能将缺失写成零。
        faults = [int(row["process_hard_faults"]) for row in rows if row["process_hard_faults"]]
        assert faults == sorted(faults)
        try:
            with memory_trace(path):
                raise AssertionError("不应替换已有记录")
        except FileExistsError:
            assert path.read_bytes() == before


def main():
    spec = importlib.util.spec_from_file_location("run_realtime_resources", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sample = module.process_sample()
    fields = {
        "time", "working_set", "private_bytes", "page_faults", "handles",
        "gdi_objects", "user_objects", "cpu_seconds",
    }
    assert fields <= set(sample), sorted(fields - set(sample))
    assert sample["time"] > 0
    assert sample["working_set"] is None or sample["working_set"] >= 0
    assert sample["cpu_seconds"] >= 0
    assert sample["page_faults"] is None or sample["page_faults"] >= 0
    print(f"[通过] {module.platform.system()} 资源采样字段完整")

    fake_resource = types.SimpleNamespace(
        RUSAGE_SELF=0,
        getrusage=lambda _kind: types.SimpleNamespace(
            ru_maxrss=123, ru_utime=0.25, ru_stime=0.5),
    )
    original_system = module.platform.system
    sys.modules["resource"] = fake_resource
    module.platform.system = lambda: "Linux"
    try:
        linux_sample = module._process_sample_posix()
    finally:
        module.platform.system = original_system
        sys.modules.pop("resource", None)
    assert linux_sample["working_set"] == 123 * 1024
    assert linux_sample["cpu_seconds"] == 0.75
    assert linux_sample["private_bytes"] is None
    assert linux_sample["page_faults"] is None
    assert linux_sample["gdi_objects"] is None
    assert linux_sample["user_objects"] is None
    print("[通过] POSIX 资源采样兼容 Linux 字节单位和缺失字段")

    class Handle:
        def isExposed(self):
            return True

    class Window:
        def activateWindow(self):
            pass

        def raise_(self):
            pass

        def windowHandle(self):
            return Handle()

    class App:
        def processEvents(self):
            pass

    module.platform.system = lambda: "Linux"
    try:
        activated, mode = module.activate_measurement_window(Window(), App())
    finally:
        module.platform.system = original_system
    assert activated and mode == "qt-activation"
    print("[通过] 非 Windows 性能窗口使用 Qt 激活并单独标记输入模式")
    memory_sampling()
    print("[通过] 系统内存采样按平台启用，保留异常轮次并禁止覆盖")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
