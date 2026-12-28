# -*- coding: utf-8 -*-
"""测试统一测试墙的发现、摘要和超时边界。"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.run_test_wall import discover_tests, main as wall_main, run_test_wall


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def check_qt_lock() -> None:
    """锁文件是版本来源。已安装的包与实际加载的 Qt 都要核对。"""
    from tools.check_qt_lock import QT_PACKAGES, QT_VERSION, check_pins, check_versions

    expected, other = "6.12.0", "6.12.1"
    check(QT_VERSION == expected, "开发与下游项目必须保持同一版本")
    installed = dict.fromkeys(QT_PACKAGES, expected)
    installed.update({"pyside6-pdf": "6.12.0.140", "pyside6-webengine": "6.12.0.140"})
    packages = [{"name": name, "version": build} for name, build in installed.items()]
    check_versions(packages, installed, expected, expected)
    case = TestCase()
    deps = ["pyside6==6.12.0"]
    pip_text = "PySide6==6.12.0\nPySide6-Addons==6.12.0\n"
    check_pins({"project": {"dependencies": deps}}, pip_text)
    for bad in ([], ["pyside6>=6.12.0"], ["PySide6==6.11.1"], deps * 2):
        with case.assertRaisesRegex(ValueError, "pyproject.toml"):
            check_pins({"project": {"dependencies": bad}}, pip_text)
    for bad in ("", pip_text.splitlines()[0], pip_text.replace("==", ">=", 1),
                pip_text.replace("Addons==", "Addons>="), pip_text * 2):
        with case.assertRaisesRegex(ValueError, "requirements.txt"):
            check_pins({"project": {"dependencies": deps}}, bad)
    # 即使整个运行环境和锁文件一起漂移，也必须拒绝。
    with case.assertRaisesRegex(ValueError, "pyside6"):
        check_versions([dict(p, version=other) for p in packages], dict.fromkeys(QT_PACKAGES, other), other, other)
    for name in QT_PACKAGES:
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


def check_parallel() -> None:
    """首个子进程等待所有脚本启动，验证第二个名额释放后第三项能立即补位。"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        tests_dir = root / "tests"
        tests_dir.mkdir()
        for key in "abc":
            (tests_dir / f"test_{key}.py").write_text(
                "from pathlib import Path\n"
                "from tempfile import gettempdir\n"
                "import time, sys\n"
                "key = Path(__file__).stem[-1]\n"
                "folder = Path(gettempdir())\n"
                "(folder / 'shared.tmp').touch(exist_ok=False)\n"
                "Path(key).write_text(str(folder), encoding='utf-8')\n"
                "try:\n"
                "    Path('first').touch(exist_ok=False)\n"
                "except FileExistsError:\n"
                "    pass\n"
                "else:\n"
                "    end = time.monotonic() + 10\n"
                "    while not all(Path(k).exists() for k in 'abc'):\n"
                "        assert time.monotonic() < end, '未能并行补位'\n"
                "        time.sleep(.01)\n"
                "print('输出' + key)\n"
                "print('诊断' + key, file=sys.stderr)\n", encoding="utf-8")
        output, diagnostics = StringIO(), StringIO()
        with patch("tools.run_test_wall.os.process_cpu_count", return_value=2), \
                redirect_stdout(output), redirect_stderr(diagnostics):
            code = wall_main(["--root", str(root), "--json"])
        log = diagnostics.getvalue()
        report = json.loads(output.getvalue())
        check(code == 0 and report["jobs"] == 2 and report["passed"] == 3, log)
        check(report["elapsed_seconds"] > 0, "应记录整轮实际耗时")
        check([r["name"] for r in report["results"]] == [f"tests/test_{key}.py" for key in "abc"],
              "并行完成顺序不得改变报告顺序")
        events = [s.split()[0] for s in log.splitlines() if s.startswith(("START ", "END "))]
        check(events == ["START", "START", "END", "START", "END", "END"], "按可用名额实时补位")
        for key in "abc":
            check(f"输出{key}\n诊断{key}\nEND tests/test_{key}.py" in log, "脚本日志被打散")
        folders = {Path((root / key).read_text(encoding="utf-8")) for key in "abc"}
        check(len(folders) == 3 and not any(p.exists() for p in folders), "每项应隔离并回收临时目录")
        with TestCase().assertRaises(ValueError):
            run_test_wall(root, jobs=0)
        with redirect_stderr(StringIO()), TestCase().assertRaises(SystemExit) as error:
            wall_main(["--root", str(root), "--jobs", "-1"])
        check(error.exception.code == 2, "无效并行度应在命令行解析阶段被拒绝")
    print("[通过] CPU 核数、并行补位、结果顺序、日志隔离与并行度校验")


def check_inherited_streams() -> None:
    """脚本已退出时，仍在关闭中的辅助进程不应延迟主进程返回。"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "tests").mkdir()
        (root / "tests" / "test_output.py").write_text(
            "import os, subprocess, sys\n"
            "from pathlib import Path\n"
            "print('脚本日志')\n"
            "print('另一条输出', file=sys.stderr)\n"
            "root = Path.cwd()\n"
            "env = {k: v for k, v in os.environ.items() if k.upper() not in ('TEMP', 'TMP', 'TMPDIR')}\n"
            "subprocess.Popen([sys.executable, '-u', str(root/'helper.py'), str(root)], "
            "cwd=root.parent, env=env, stdout=sys.stdout, stderr=sys.stderr)\n",
            encoding="utf-8")
        # 通过文件握手覆盖继承句柄的情况，辅助程序有独立退出期限。
        (root / "helper.py").write_text(
            "from pathlib import Path\n"
            "import sys, time\n"
            "root = Path(sys.argv[1])\n"
            "end = time.monotonic() + 6\n"
            "while not (root/'release').exists() and time.monotonic() < end:\n"
            "    time.sleep(.02)\n"
            "(root/'done').write_text('ok' if (root/'release').exists() else 'late')\n",
            encoding="utf-8")
        log = StringIO()
        with redirect_stderr(log):
            results = run_test_wall(root, timeout_seconds=4)
        (root / "release").touch()
        end = time.monotonic()+10
        while (not (root / "done").exists() or not (root / "done").stat().st_size) and time.monotonic() < end:
            time.sleep(.02)
        check((root / "done").read_text() == "ok", "已退出的测试不能等待辅助进程关闭输出流")
        check(results[0].returncode == 0 and not results[0].timed_out, "只按被测脚本的生命周期判定")
        check("脚本日志" in log.getvalue() and "另一条输出" in log.getvalue(), "两条日志应独立回收")
    print("[通过] 辅助进程仍持有输出流时可以收集脚本结果")


def main() -> int:
    check_qt_lock()
    check_parallel()
    check_inherited_streams()
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        tests_dir = root / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_fast.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        (tests_dir / "test_slow.py").write_text(
            "import time\nprint('等待超时')\ntime.sleep(3)\n", encoding="utf-8"
        )

        with patch("tools.run_test_wall.verify_environment", side_effect=ValueError("版本漂移")), \
                patch("tools.run_test_wall.subprocess.Popen") as run, TestCase().assertRaisesRegex(ValueError, "版本漂移"):
            run_test_wall(root)
        run.assert_not_called()
        discovered = discover_tests(root)
        check([path.name for path in discovered] == ["test_fast.py", "test_slow.py"], "发现顺序错误")
        diagnostics = StringIO()
        with redirect_stderr(diagnostics):
            results = run_test_wall(root, timeout_seconds=1, jobs=2)
        check(results[0].returncode == 0 and not results[0].timed_out, "快速脚本应通过")
        check(results[1].returncode == 124 and results[1].timed_out, "超时脚本应返回 124")
        check("等待超时" in diagnostics.getvalue(), "超时前的中文输出应保留")
        (tests_dir / "test_slow.py").unlink()
        (tests_dir / "test_native.py").write_text("print('[跳过] 仅限桌面')\n", encoding="utf-8")
        (tests_dir / "test_mixed.py").write_text(
            "print('[跳过] 次要检查')\nprint('[通过] 其余检查')\n", encoding="utf-8")
        args = ["--root", str(root), "--platform", "offscreen", "--jobs", "1", "--json"]
        for extra, expected in (([], 0), (["--require-all"], 1)):
            output = StringIO()
            with redirect_stdout(output), redirect_stderr(StringIO()):
                code = wall_main(args + extra)
            report = json.loads(output.getvalue())
            check(report["jobs"] == 1, "显式指定单进程必须生效")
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
            first = run_test_wall(root, pattern="test_visual_compat.py", fail_fast=True, jobs=2)
        check([(case.name, case.returncode) for case in groups] == [
            ("tests/test_visual_compat.py[light]", 7),
            ("tests/test_visual_compat.py[dark]", 0),
        ], "两个主题必须分别执行，某组失败也应保留另一组结果")
        check(len(first) == 1 and first[0].returncode == 7, "按主题分组后仍须支持首错即停")
    print("[通过] 测试墙发现、退出码和超时边界")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
