# -*- coding: utf-8 -*-
"""运行 UIKit 的独立测试脚本并输出统一摘要。

该脚本只负责发现并启动 tests/test_*.py，不包含组件、Demo 或业务逻辑。
它可以在本地和 CI 中使用，子进程继承当前 Python 解释器与工作目录。
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
import json
import os
from pathlib import Path
import signal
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
    """逐页验证每种主题分三组，共用调度名额，每组保留独立的超时和退出码。"""
    for path in tests:
        name = path.relative_to(root).as_posix()
        if name == "tests/test_visual_compat.py":
            for mode in ("light", "dark"):
                for part in (1, 2, 3):
                    yield f"{name}[{mode}-{part}/3]", path, ("--modes", mode, "--shard", str(part), "3")
        else:
            yield name, path, ()


# 部分旧脚本会自行移除 offscreen，仍要使用真实图形设备。视频脚本共用系统编解码器。
# 这里只限制同一设备的占用量，其他测试继续按逻辑核心数补位。
_DEVICE_LIMITS = {"canvas": 2, "video": 1}
_DEVICE_TESTS = {
    **dict.fromkeys("""
        blueprint_grid_texture canvas_bar canvas_blocks canvas_blueprint_cache canvas_blueprint
        canvas_components_native canvas_factory canvas_financial canvas_frame_pacing canvas_heatmap
        canvas_hierarchy_basic canvas_interactions canvas_item_close canvas_item_shared canvas_network
        canvas_parallel_river canvas_pictorial canvas_relations canvas_resize canvas_scatter canvas_static
        canvas_tooltip chart_parent_paint scene_graph_chart
    """.split(), "canvas"),
    **dict.fromkeys(("medical_video_demo", "medical_video_reader", "medical_dicom_video"), "video"),
}


def _take_ready(pending, devices, running):
    """跳过设备忙的任务，等待者在有空位后仍保持原有优先级。"""
    busy = Counter(devices[i] for i, _ in running.values())
    for position, index in enumerate(pending):
        group = devices[index]
        if group is None or busy[group] < _DEVICE_LIMITS[group]:
            return pending.pop(position)
    return None


def _jobs(jobs: int | None, fail_fast: bool) -> int:
    """默认使用当前进程可用的逻辑核心数，首错即停不得提前运行后续用例。"""
    if jobs is not None and jobs < 1:
        raise ValueError("并行数必须为正整数")
    if fail_fast:
        return 1
    return jobs or os.process_cpu_count() or os.cpu_count() or 1


def stop_test_process(process: subprocess.Popen) -> None:
    """只回收当前脚本及其后代，避免启动器退出后仍有工作进程持有管道或文件。"""
    if os.name == "posix":
        # 与两处启动时的 start_new_session 配对。即使组长已退出，后代仍可能持有管道。
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif os.name == "nt" and process.poll() is None:
        # Windows 虚拟环境的 python.exe 可能只是启动器。保留句柄并按本次 PID 结束进程树。
        tool = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        try:
            stopped = subprocess.run(
                [str(tool), "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
            process.wait()
            raise
        if stopped.returncode and process.poll() is None:
            process.kill()
            process.wait()
            raise RuntimeError(f"无法完整回收测试进程树 {process.pid}，退出码 {stopped.returncode}")
    elif process.poll() is None:
        process.kill()
    process.wait()


def stop_timed_out_test(process: subprocess.Popen) -> str:
    """保留系统回收失败原因。调用者始终将原脚本记为超时失败。"""
    try:
        stop_test_process(process)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        # 原生工具已尽力回收进程树，不让回收错误越过任务边界丢弃其他结果。
        detail = f"[清理失败] 测试进程 {process.pid}，{exc}"
        if process.poll() is None:
            try:
                process.kill()
                process.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired) as retry:
                detail += f"，终止启动器也失败，{retry}"
        return detail
    return ""


def _output(stream: BinaryIO) -> str:
    # 截止到退出或超时的已写字节。即使其他进程仍持有文件句柄，也不等待管道 EOF。
    size = os.fstat(stream.fileno()).st_size
    stream.seek(0)
    return stream.read(size).decode("utf-8", errors="replace").replace("\r\n", "\n")


def _collect(
    process: subprocess.Popen, name: str, started: float, timeout: float | None,
    out: BinaryIO, err: BinaryIO,
) -> tuple[TestResult, str]:
    """子进程独立计时，超时后回收进程并保留截止时已经写出的完整日志。"""
    timed_out = False
    cleanup = ""
    with out, err:
        try:
            remaining = None if timeout is None else max(0.0, timeout - (time.monotonic() - started))
            process.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            timed_out = True
            cleanup = stop_timed_out_test(process)
        stdout, stderr = _output(out), _output(err)
    code = 124 if timed_out else process.returncode
    reason = None
    lines = stdout.strip().splitlines()
    if code == 0 and len(lines) == 1 and lines[0].startswith("[跳过] "):
        reason = lines[0].removeprefix("[跳过] ").strip() or None
    output = "\n".join(s.rstrip("\n") for s in (stdout, stderr, cleanup) if s)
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
    exclusive: Sequence[str] = (),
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

    # 独占选项只改变调度，不能减少实际运行的脚本。分组文件的所有分组均须独占。
    if len(exclusive) != len(set(exclusive)):
        raise ValueError("独占脚本重复")
    unknown = set(exclusive) - {path.name for path in tests}
    if unknown:
        raise ValueError(f"独占脚本不在本次清单内，请使用完整文件名 {sorted(unknown)}")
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
        if exclusive:
            # 独占项优先，按指定顺序逐项运行。首错即停及单路执行始终保持发现顺序。
            rank = {name: i for i, name in enumerate(exclusive)}
            order.sort(key=lambda i: rank.get(cases[i][1].name, len(rank)))
    pending = order
    solo = {i for i, (_, path, _) in enumerate(cases) if path.name in exclusive}
    devices = [_DEVICE_TESTS.get(path.stem.removeprefix("test_")) for _, path, _ in cases]
    results: dict[int, TestResult] = {}
    with TemporaryDirectory(prefix="uik-") as scratch, ThreadPoolExecutor(max_workers=workers) as pool:
        running = {}
        try:
            while True:
                while len(running) < workers:
                    if running and solo:
                        if any(i in solo for i, _ in running.values()) or (pending and pending[0] in solo):
                            break
                    index = _take_ready(pending, devices, running)
                    if index is None:
                        break
                    name, test_path, arguments = cases[index]
                    # 不改工作目录。QSS 图标、Mermaid 页面和临时文件不能跨进程共用写入路径。
                    folder = Path(scratch) / str(index)
                    folder.mkdir()
                    env = dict(environment, TMPDIR=str(folder), TEMP=str(folder), TMP=str(folder))
                    print(f"START {name}", file=sys.stderr, flush=True)
                    started = time.monotonic()
                    # 文件由收集线程接管，子进程启动失败时立即关闭。两条流仍分别收集。
                    with ExitStack() as resources:
                        out = resources.enter_context(TemporaryFile())
                        err = resources.enter_context(TemporaryFile())
                        process = subprocess.Popen(
                            [sys.executable, "-X", "faulthandler", "-u", str(test_path), *arguments],
                            cwd=root, env=env, start_new_session=os.name == "posix",
                            stdout=out, stderr=err,
                        )
                        try:
                            future = pool.submit(_collect, process, name, started, timeout_seconds, out, err)
                        except BaseException:
                            stop_test_process(process)
                            raise
                        resources.pop_all()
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
            # 用户中断或调度失败时，先停止仍在运行的子进程，再等线程回收日志文件。
            for _, process in running.values():
                if process.poll() is None:
                    stop_test_process(process)
    return [results[i] for i in range(len(cases))]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--platform", default=None, help="传给 QT_QPA_PLATFORM 的值")
    parser.add_argument("--font-dir", default=None, help="传给 QT_QPA_FONTDIR 的系统字体目录")
    parser.add_argument("--pattern", default="test_*.py", help="tests 目录中的 glob 模式")
    parser.add_argument("-j", "--jobs", type=int, help="并行进程数，默认使用当前可用的逻辑核心数")
    parser.add_argument("--exclusive", action="append", default=[], metavar="文件名",
                        help="仅将指定脚本的各项单独执行，其余并行。可重复传入不同文件名")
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
        exclusive=args.exclusive,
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
    if args.exclusive:
        payload["exclusive"] = args.exclusive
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
