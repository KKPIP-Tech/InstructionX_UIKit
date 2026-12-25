# -*- coding: utf-8 -*-
"""测试统一测试墙的发现、摘要和超时边界。"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import subprocess
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.run_test_wall import discover_tests, main as wall_main, run_test_wall


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def check_qt_lock() -> None:
    """锁文件是版本来源。已安装的包与实际加载的 Qt 都要核对。"""
    from unittest import TestCase

    from tools.check_qt_lock import check_versions

    names = ("pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6")
    expected, other = "1.2.3", "2.0.0"
    packages = [{"name": name, "version": expected} for name in names]
    installed = dict.fromkeys(names, expected)
    check_versions(packages, installed, expected, expected)
    case = TestCase()
    for name in names:
        with case.assertRaisesRegex(ValueError, name):
            check_versions(packages, installed | {name: other}, expected, expected)
        with case.assertRaisesRegex(ValueError, name):
            check_versions([p for p in packages if p["name"] != name], installed, expected, expected)
        with case.assertRaisesRegex(ValueError, name):
            check_versions(packages + [{"name": name, "version": other}], installed, expected, expected)
    for binding, qt in ((other, expected), (expected, other)):
        with case.assertRaisesRegex(ValueError, "实际加载"):
            check_versions(packages, installed, binding, qt)

    # 模拟 Windows 的西文日志管道，使用当前环境和真实锁文件复核命令行入口。
    script = Path(__file__).resolve().parents[1] / "tools" / "check_qt_lock.py"
    result = subprocess.run(
        [sys.executable, str(script)], capture_output=True, encoding="utf-8",
        env=dict(os.environ, PYTHONIOENCODING="cp1252"), timeout=30)
    check(result.returncode == 0 and "[通过] PySide6" in result.stdout, result.stderr or result.stdout)
    print(result.stdout.strip())


def main() -> int:
    check_qt_lock()
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        tests_dir = root / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_fast.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        (tests_dir / "test_slow.py").write_text(
            "import time\nprint('等待超时')\ntime.sleep(3)\n", encoding="utf-8"
        )

        discovered = discover_tests(root)
        check([path.name for path in discovered] == ["test_fast.py", "test_slow.py"], "发现顺序错误")
        diagnostics = StringIO()
        with redirect_stderr(diagnostics):
            results = run_test_wall(root, timeout_seconds=1)
        check(results[0].returncode == 0 and not results[0].timed_out, "快速脚本应通过")
        check(results[1].returncode == 124 and results[1].timed_out, "超时脚本应返回 124")
        check("等待超时" in diagnostics.getvalue(), "超时前的中文输出应保留")
        (tests_dir / "test_slow.py").unlink()
        (tests_dir / "test_native.py").write_text("print('[跳过] 仅限桌面')\n", encoding="utf-8")
        (tests_dir / "test_mixed.py").write_text(
            "print('[跳过] 次要检查')\nprint('[通过] 其余检查')\n", encoding="utf-8")
        args = ["--root", str(root), "--platform", "offscreen", "--json"]
        for extra, expected in (([], 0), (["--require-all"], 1)):
            output = StringIO()
            with redirect_stdout(output), redirect_stderr(StringIO()):
                code = wall_main(args + extra)
            report = json.loads(output.getvalue())
            check(code == expected, "严格模式应拒绝跳过项")
            check((report["total"], report["passed"], report["skipped"], report["failed"])
                  == (3, 2, 1, 0), "跳过项不得计入通过或失败")
            check(report["results"][2]["skip_reason"] == "仅限桌面", "跳过原因错误")
            check(report["platform"] == "offscreen", "未记录运行平台")
        (tests_dir / "test_native.py").write_text(
            "print('[跳过] 仅限桌面')\nraise SystemExit(1)\n", encoding="utf-8")
        with redirect_stderr(StringIO()):
            result = run_test_wall(root, pattern="test_native.py")[0]
        check(result.returncode == 1 and result.skip_reason is None, "失败优先于跳过标记")
        # 模拟没有机会刷新缓冲区的退出，不触发系统崩溃或转储。
        (tests_dir / "test_exit.py").write_text(
            "import faulthandler, os\nassert faulthandler.is_enabled()\n"
            "print('最后一次窗口检查')\nos._exit(13)\n", encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        env.pop("PYTHONUNBUFFERED", None)
        env.pop("PYTHONFAULTHANDLER", None)
        script = Path(__file__).resolve().parents[1] / "tools" / "run_test_wall.py"
        run = subprocess.run(
            [sys.executable, str(script), *args, "--pattern", "test_exit.py"],
            env=env, capture_output=True, encoding="utf-8", timeout=15)
        result = json.loads(run.stdout)
        check(run.returncode == 1 and result["results"][0]["returncode"] == 13,
              "异常退出码必须保留")
        check("最后一次窗口检查" in run.stderr, "异常退出前的中文进度必须原样保留")
        (tests_dir / "test_visual_compat.py").write_text(
            "import sys\nassert sys.argv[1] == '--modes' and len(sys.argv) == 3\n"
            "raise SystemExit({'light': 7, 'dark': 0}[sys.argv[2]])\n", encoding="utf-8")
        with redirect_stderr(StringIO()):
            groups = run_test_wall(root, pattern="test_visual_compat.py")
            first = run_test_wall(root, pattern="test_visual_compat.py", fail_fast=True)
        check([(case.name, case.returncode) for case in groups] == [
            ("tests/test_visual_compat.py[light]", 7),
            ("tests/test_visual_compat.py[dark]", 0),
        ], "两个主题必须分别执行，某组失败也应保留另一组结果")
        check(len(first) == 1 and first[0].returncode == 7, "按主题分组后仍须支持首错即停")
    print("[通过] 测试墙发现、退出码和超时边界")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
