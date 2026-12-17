# -*- coding: utf-8 -*-
"""运行 UIKit 的独立测试脚本并输出统一摘要。

该脚本只负责发现并启动 tests/test_*.py，不包含组件、Demo 或业务逻辑。
它可以在本地和 CI 中使用，子进程继承当前 Python 解释器与工作目录。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import Sequence


@dataclass(frozen=True)
class TestResult:
    """单个测试脚本的退出结果。"""

    name: str
    returncode: int
    duration_seconds: float
    timed_out: bool = False


def discover_tests(root: Path, pattern: str = "test_*.py") -> list[Path]:
    """按稳定路径顺序发现独立测试脚本。"""

    tests_dir = root / "tests"
    if not tests_dir.is_dir():
        raise FileNotFoundError(f"测试目录不存在: {tests_dir}")
    return sorted(path for path in tests_dir.glob(pattern) if path.is_file())


def run_test_wall(
    root: Path,
    *,
    platform: str | None = None,
    font_dir: str | None = None,
    pattern: str = "test_*.py",
    fail_fast: bool = False,
    timeout_seconds: float | None = 300.0,
) -> list[TestResult]:
    """运行测试墙并返回每个脚本的退出结果。"""

    tests = discover_tests(root, pattern)
    if not tests:
        raise RuntimeError(f"没有发现测试脚本: {root / 'tests' / pattern}")

    environment = os.environ.copy()
    if platform:
        environment["QT_QPA_PLATFORM"] = platform
    if font_dir:
        environment["QT_QPA_FONTDIR"] = font_dir

    results: list[TestResult] = []
    for test_path in tests:
        started = __import__("time").monotonic()
        timed_out = False
        print(f"START {test_path.relative_to(root).as_posix()}", file=sys.stderr, flush=True)
        try:
            completed = subprocess.run(
                [sys.executable, str(test_path)],
                cwd=root,
                env=environment,
                check=False,
                timeout=timeout_seconds,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            returncode = completed.returncode
            if completed.stdout:
                print(completed.stdout, file=sys.stderr, end="")
            if completed.stderr:
                print(completed.stderr, file=sys.stderr, end="")
        except subprocess.TimeoutExpired:
            timed_out = True
            returncode = 124
            print(
                f"TIMEOUT {test_path.relative_to(root).as_posix()} "
                f"after {timeout_seconds:g}s",
                file=sys.stderr,
            )
        results.append(
            TestResult(
                name=test_path.relative_to(root).as_posix(),
                returncode=returncode,
                duration_seconds=__import__("time").monotonic() - started,
                timed_out=timed_out,
            )
        )
        print(
            f"END {test_path.relative_to(root).as_posix()} exit={returncode} "
            f"seconds={results[-1].duration_seconds:.3f}",
            file=sys.stderr,
            flush=True,
        )
        if fail_fast and returncode != 0:
            break
    return results


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--platform", default=None, help="传给 QT_QPA_PLATFORM 的值")
    parser.add_argument("--font-dir", default=None, help="传给 QT_QPA_FONTDIR 的系统字体目录")
    parser.add_argument("--pattern", default="test_*.py", help="tests 目录中的 glob 模式")
    parser.add_argument("--fail-fast", action="store_true", help="首个失败后停止")
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="每个独立测试脚本的超时秒数，0 表示不设超时",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 摘要")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """命令行入口。"""

    args = _build_parser().parse_args(argv)
    root = args.root.resolve()
    results = run_test_wall(
        root,
        platform=args.platform,
        font_dir=args.font_dir,
        pattern=args.pattern,
        fail_fast=args.fail_fast,
        timeout_seconds=None if args.timeout == 0 else args.timeout,
    )
    failed = [result for result in results if result.returncode != 0]
    payload = {
        "total": len(results),
        "failed": len(failed),
        "passed": len(results) - len(failed),
        "results": [asdict(result) for result in results],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"TOTAL={payload['total']} PASSED={payload['passed']} FAILED={payload['failed']}")
        for result in failed:
            print(f"FAIL {result.name} exit={result.returncode}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
