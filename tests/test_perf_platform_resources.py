# -*- coding: utf-8 -*-
"""真实性能资源采样的平台适配回归（直接运行）。"""

import importlib.util
from pathlib import Path
import sys
import types


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "perf" / "run_realtime.py"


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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
