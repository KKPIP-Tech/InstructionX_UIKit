# -*- coding: utf-8 -*-
"""运行 UIKit 的独立测试脚本并输出统一摘要。

该脚本只负责发现并启动 tests/test_*.py，不包含组件、Demo 或业务逻辑。
它可以在本地和 CI 中使用，子进程继承当前 Python 解释器与工作目录。
"""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import time
from dataclasses import asdict, dataclass
from typing import BinaryIO, Iterator, Sequence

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


def _jobs(jobs: int | None, fail_fast: bool) -> int:
    """默认使用当前进程可用的逻辑核心数，首错即停不得提前运行后续用例。"""
    if jobs is not None and jobs < 1:
        raise ValueError("并行数必须为正整数")
    if fail_fast:
        return 1
    return jobs or os.process_cpu_count() or os.cpu_count() or 1


def _read_log(stream: BinaryIO) -> str:
    """按子进程结束时的长度取日志，不等孙进程关闭继承的输出句柄。"""
    end = stream.seek(0, os.SEEK_END)
    stream.seek(0)
    return stream.read(end).decode("utf-8", errors="replace").replace("\r\n", "\n")


def _collect(
    process: subprocess.Popen, name: str, started: float, timeout: float | None,
    out: BinaryIO, err: BinaryIO,
) -> tuple[TestResult, str]:
    """以脚本进程为计时边界。退出与超时两条路径都回收独立日志。"""
    timed_out = False
    with out, err:
        try:
            remaining = None if timeout is None else max(0.0, timeout - (time.monotonic() - started))
            code = process.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            process.wait(timeout=5)
            code = 124
        stdout, stderr = _read_log(out), _read_log(err)
    reason = None
    lines = stdout.strip().splitlines()
    if code == 0 and len(lines) == 1 and lines[0].startswith("[跳过] "):
        reason = lines[0].removeprefix("[跳过] ").strip() or None
    output = "\n".join(s.rstrip("\n") for s in (stdout, stderr) if s)
    return TestResult(name, code, time.monotonic() - started, timed_out, reason), output


def run_test_wall(
    root: Path,
    *,
    platform: str | None = None,
    font_dir: str | None = None,
    pattern: str = "test_*.py",
    fail_fast: bool = False,
    timeout_seconds: float | None = 300.0,
    jobs: int | None = None,
) -> list[TestResult]:
    """并行运行独立脚本，始终按发现顺序返回结果。"""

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

    cases = list(_test_cases(root, tests))
    workers = min(_jobs(jobs, fail_fast), len(cases))
    if workers > 1:
        # 每份脚本已独占一个进程，避免各自再申请整机的数值计算线程。
        for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
            environment.setdefault(key, "1")
    print(f"[调度] {workers} 路并行，共 {len(cases)} 项", file=sys.stderr, flush=True)

    order = list(range(len(cases)))
    if workers > 1:
        # 交错取不同位置的脚本，避免相邻的原生 Canvas 测试同时争用图形设备。
        stride = (len(cases) + workers - 1) // workers
        order = [i for offset in range(stride) for i in range(offset, len(cases), stride)]
        # 全页对照与画廊耗时最长，先启动，让其他脚本在它们等待布局时并行运行。
        order.sort(key=lambda i: cases[i][1].name not in {"test_visual_compat.py", "test_gallery.py"})
    pending = iter(order)
    results: dict[int, TestResult] = {}
    with TemporaryDirectory(prefix="uik-") as scratch, ThreadPoolExecutor(max_workers=workers) as pool:
        running = {}
        try:
            while True:
                while len(running) < workers:
                    index = next(pending, None)
                    if index is None:
                        break
                    name, test_path, arguments = cases[index]
                    # 不改工作目录。QSS 图标、Mermaid 页面和临时文件不能跨进程共用写入路径。
                    folder = Path(scratch) / str(index)
                    folder.mkdir()
                    env = dict(environment, TMPDIR=str(folder), TEMP=str(folder), TMP=str(folder))
                    print(f"START {name}", file=sys.stderr, flush=True)
                    started = time.monotonic()
                    # Windows 启动器退出后，Qt 辅助进程仍可能持有输出管道，导致超时后
                    # 再次 communicate() 无限等待。每项只持有两份独立的临时文件。
                    with ExitStack() as logs:
                        out = logs.enter_context(TemporaryFile())
                        err = logs.enter_context(TemporaryFile())
                        process = subprocess.Popen(
                            [sys.executable, "-X", "faulthandler", "-u", str(test_path), *arguments],
                            cwd=root, env=env, stdout=out, stderr=err,
                        )
                        future = pool.submit(_collect, process, name, started, timeout_seconds, out, err)
                        logs.pop_all()  # 启动成功后由收集线程关闭。
                    running[future] = (index, process)
                if not running:
                    break
                completed, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in completed:
                    index, _ = running.pop(future)
                    result, output = future.result()
                    results[index] = result
                    # 只有调度线程写日志，每个脚本的两条输出流与退出状态保持在一起。
                    if output:
                        print(f"OUTPUT {result.name}", file=sys.stderr)
                        print(output.rstrip("\n"), file=sys.stderr)
                    if result.timed_out:
                        print(f"TIMEOUT {result.name} after {timeout_seconds:g}s", file=sys.stderr)
                    print(f"END {result.name} exit={result.returncode} seconds={result.duration_seconds:.3f}",
                          file=sys.stderr, flush=True)
                    if fail_fast and result.returncode:
                        return [results[i] for i in sorted(results)]
        finally:
            # 用户中断或调度失败时，先停止仍在运行的子进程，再等线程回收日志。
            for _, process in running.values():
                if process.poll() is None:
                    process.kill()
    return [results[i] for i in range(len(cases))]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--platform", default=None, help="传给 QT_QPA_PLATFORM 的值")
    parser.add_argument("--font-dir", default=None, help="传给 QT_QPA_FONTDIR 的系统字体目录")
    parser.add_argument("--pattern", default="test_*.py", help="tests 目录中的 glob 模式")
    parser.add_argument("-j", "--jobs", type=int, help="并行进程数，默认使用当前可用的逻辑核心数")
    parser.add_argument("--fail-fast", action="store_true", help="按发现顺序串行运行，首个失败后立即停止")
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

    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.jobs is not None and args.jobs < 1:
        parser.error("--jobs 必须为正整数")
    root = args.root.resolve()
    started = time.monotonic()
    jobs = _jobs(args.jobs, args.fail_fast)
    results = run_test_wall(
        root,
        platform=args.platform,
        font_dir=args.font_dir,
        pattern=args.pattern,
        fail_fast=args.fail_fast,
        timeout_seconds=None if args.timeout == 0 else args.timeout,
        jobs=jobs,
    )
    failed = [result for result in results if result.returncode != 0]
    skipped = [result for result in results if result.skip_reason]
    payload = {
        "jobs": min(jobs, len(results)),
        "elapsed_seconds": time.monotonic() - started,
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
