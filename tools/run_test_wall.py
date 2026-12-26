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
import time
from dataclasses import asdict, dataclass
from typing import Iterator, Sequence

if __package__:
    from .check_qt_lock import verify_environment
else:
    from check_qt_lock import verify_environment


@dataclass(frozen=True)
class TestResult:
    """单个测试脚本的退出结果。"""

    name: str
    returncode: int
    duration_seconds: float
    timed_out: bool = False
    skip_reason: str | None = None


def discover_tests(root: Path, pattern: str = "test_*.py") -> list[Path]:
    """按稳定路径顺序发现独立测试脚本。"""

    tests_dir = root / "tests"
    if not tests_dir.is_dir():
        raise FileNotFoundError(f"测试目录不存在: {tests_dir}")
    return sorted(path for path in tests_dir.glob(pattern) if path.is_file())


def _test_cases(root: Path, tests: Sequence[Path]) -> Iterator[tuple[str, Path, tuple[str, ...]]]:
    """独立执行两套完整的逐页对照，保留每次启动的超时和退出码。"""
    for path in tests:
        name = path.relative_to(root).as_posix()
        if name == "tests/test_visual_compat.py":
            for mode in ("light", "dark"):
                yield f"{name}[{mode}]", path, ("--modes", mode)
        else:
            yield name, path, ()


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

    # 每个子进程复用当前解释器。版本不符时先终止，避免产生无效测试记录。
    print(f"[环境] {verify_environment()}", file=sys.stderr, flush=True)
    environment = os.environ.copy()
    # 与下方的 UTF-8 解码保持一致，避免 Windows 子进程按系统代码页写出中文。
    environment["PYTHONIOENCODING"] = "utf-8"
    if platform:
        environment["QT_QPA_PLATFORM"] = platform
    if font_dir:
        environment["QT_QPA_FONTDIR"] = font_dir

    results: list[TestResult] = []
    for name, test_path, arguments in _test_cases(root, tests):
        started = time.monotonic()
        timed_out = False
        skip_reason = None
        print(f"START {name}", file=sys.stderr, flush=True)
        try:
            # 原生异常可能在 Python 正常退出前发生。逐条写出进度，并保留故障时的线程栈。
            completed = subprocess.run(
                [sys.executable, "-X", "faulthandler", "-u", str(test_path), *arguments],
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
            # 仅当整份标准输出是一条明确的脚本级跳过通知时才算跳过。
            lines = completed.stdout.strip().splitlines()
            if returncode == 0 and len(lines) == 1 and lines[0].startswith("[跳过] "):
                skip_reason = lines[0].removeprefix("[跳过] ").strip() or None
            if completed.stdout:
                print(completed.stdout, file=sys.stderr, end="")
            if completed.stderr:
                print(completed.stderr, file=sys.stderr, end="")
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            returncode = 124
            for stream in (exc.stdout, exc.stderr):
                if stream:
                    if isinstance(stream, bytes):
                        stream = stream.decode("utf-8", errors="replace")
                    print(stream, file=sys.stderr, end="")
            print(
                f"TIMEOUT {name} after {timeout_seconds:g}s",
                file=sys.stderr,
            )
        results.append(
            TestResult(
                name=name,
                returncode=returncode,
                duration_seconds=time.monotonic() - started,
                timed_out=timed_out,
                skip_reason=skip_reason,
            )
        )
        print(
            f"END {name} exit={returncode} "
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
        help="每次独立执行的超时秒数，逐页对照按主题分组，0 表示不设超时",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 摘要")
    parser.add_argument("--require-all", action="store_true", help="有脚本跳过时也返回非零退出码")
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
    skipped = [result for result in results if result.skip_reason]
    payload = {
        "total": len(results),
        "failed": len(failed),
        "skipped": len(skipped),
        "passed": len(results) - len(failed) - len(skipped),
        "platform": args.platform or os.environ.get("QT_QPA_PLATFORM", ""),
        "font_dir": args.font_dir or os.environ.get("QT_QPA_FONTDIR", ""),
        "results": [asdict(result) for result in results],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"TOTAL={payload['total']} PASSED={payload['passed']} "
              f"SKIPPED={payload['skipped']} FAILED={payload['failed']}")
        for result in skipped:
            print(f"SKIP {result.name} {result.skip_reason}")
        for result in failed:
            print(f"FAIL {result.name} exit={result.returncode}")
    return 1 if failed or (args.require_all and skipped) else 0


if __name__ == "__main__":
    # Windows CI 重定向到管道时主进程也可能使用系统代码页。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
