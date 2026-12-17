# -*- coding: utf-8 -*-
"""测试统一测试墙的发现、摘要和超时边界。"""

from __future__ import annotations

import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.run_test_wall import discover_tests, run_test_wall


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        tests_dir = root / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_fast.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        (tests_dir / "test_slow.py").write_text(
            "import time\ntime.sleep(1)\n", encoding="utf-8"
        )

        discovered = discover_tests(root)
        check([path.name for path in discovered] == ["test_fast.py", "test_slow.py"], "发现顺序错误")
        results = run_test_wall(root, timeout_seconds=0.05)
        check(results[0].returncode == 0 and not results[0].timed_out, "快速脚本应通过")
        check(results[1].returncode == 124 and results[1].timed_out, "超时脚本应返回 124")
    print("[通过] 测试墙发现、退出码和超时边界")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
