# -*- coding: utf-8 -*-
"""开源依赖和商业 Qt 模块边界审计证据。"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "tools" / "audit_open_source_dependencies.py"


def main() -> int:
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, str(AUDIT)],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="")
    passed = result.returncode == 0 and "[通过]" in result.stdout
    print("[通过] 仅使用已批准的开源依赖" if passed else "[失败] 开源依赖边界审计")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
