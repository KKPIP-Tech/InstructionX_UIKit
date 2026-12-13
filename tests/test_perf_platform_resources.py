# -*- coding: utf-8 -*-
"""真实性能资源采样的平台适配回归（直接运行）。"""

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "perf" / "run_realtime.py"


def main():
    spec = importlib.util.spec_from_file_location("run_realtime_resources", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sample = module.process_sample()
    fields = {
        "time", "working_set", "private_bytes", "handles",
        "gdi_objects", "user_objects", "cpu_seconds",
    }
    assert fields <= set(sample), sorted(fields - set(sample))
    assert sample["time"] > 0
    assert sample["working_set"] is None or sample["working_set"] >= 0
    assert sample["cpu_seconds"] >= 0
    print(f"[通过] {module.platform.system()} 资源采样字段完整")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
