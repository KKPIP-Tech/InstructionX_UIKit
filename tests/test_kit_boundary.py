# -*- coding: utf-8 -*-
"""Kit 与 Demo 职责边界审计证据。"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "tools" / "audit_kit_boundary.py"


def check(name: str, condition: bool) -> bool:
    if condition:
        print(f"[通过] {name}")
        return True
    print(f"[失败] {name}")
    return False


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

    passed = check(
        "Kit 不依赖 demo、tests 或 main",
        result.returncode == 0 and "[通过]" in result.stdout,
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
