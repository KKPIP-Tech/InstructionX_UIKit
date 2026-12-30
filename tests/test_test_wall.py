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


def check_shared_devices() -> None:
    """两个真实 Canvas 和一套视频后端并行，未占设备的任务可越过等待项。"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        scripts = root / "tests"
        scripts.mkdir()
        groups = {
            "video": ["medical_video_demo", "medical_video_reader", "medical_dicom_video"],
            "canvas": ["canvas_heatmap", "canvas_bar", "canvas_factory", "canvas_financial"],
            "normal": ["z_ordinary"],
        }
        actions = """from pathlib import Path
import time
group = {group!r}
name = Path(__file__).stem
Path(group + '-' + name).touch(exist_ok=False)
deadline = time.monotonic() + 15
while not all(len(list(Path('.').glob(key + '-*'))) >= count
              for key, count in [('canvas', 2), ('video', 1), ('normal', 1)]):
    assert time.monotonic() < deadline, '空闲名额未能补位'
    time.sleep(.01)
print(name)
"""
        group_of = {}
        for group, names in groups.items():
            for name in names:
                script = scripts / f"test_{name}.py"
                script.write_text(actions.format(group=group), encoding="utf-8")
                group_of["tests/" + script.name] = group
        log = StringIO()
        with redirect_stderr(log):
            rows = run_test_wall(root, jobs=6, timeout_seconds=30)
        check([row.name for row in rows] == sorted(group_of), "任务缺失、重复或乱序")
        check(all(not row.returncode for row in rows), log.getvalue())
        active = dict.fromkeys(groups, 0)
        peak = active.copy()
        for line in log.getvalue().splitlines():
            if line.startswith(("START ", "END ")):
                event, path = line.split()[:2]
                group = group_of[path]
                active[group] += 1 if event == "START" else -1
                peak[group] = max(peak[group], active[group])
        check(peak == dict(video=1, canvas=2, normal=1) and not any(active.values()), str(peak))
        # 没有可搭配的其他任务时仍须排空最后一类，失败也要释放设备名额。
        for i, name in enumerate(groups["video"]):
            (scripts / f"test_{name}.py").write_text(f"raise SystemExit({int(i == 2)})", encoding="utf-8")
        with redirect_stderr(StringIO()):
            tasks = run_test_wall(root, pattern="test_medical_*.py", jobs=3)
        check([row.returncode for row in tasks] == [1, 0, 0], "失败丢失或名额没有释放")
    print("[通过] 限制同时争用视频与绘图设备的进程，保留独立任务并行与失败证据")


def check_exclusive() -> None:
    """独占检查不与任何脚本重叠，其余脚本仍并行。保留失败、分组与发现顺序。"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        scripts = root / "tests"
        scripts.mkdir()
        for name in ("a", "b", "solo", "visual_compat"):
            script = scripts / f"test_{name}.py"
            script.write_text(
                "from pathlib import Path\nimport sys,time\n"
                "name = Path(__file__).stem\n"
                "print('执行',name)\n"
                "if name == 'test_solo': sys.exit(9)\n"
                "if name in ('test_a','test_b'):\n"
                "    Path(name).touch()\n"
                "    deadline = time.monotonic() + 10\n"
                "    while not all(Path(n).exists() for n in ('test_a','test_b')):\n"
                "        assert time.monotonic() < deadline, '独占任务结束后未恢复并发'\n"
                "        time.sleep(.01)\n", encoding="utf-8")
        names = ["test_solo.py", "test_visual_compat.py"]
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = wall_main(["--root", str(root), "-j", "3", "--json",
                              "--exclusive", names[0], "--exclusive", names[1]])
        data = json.loads(out.getvalue())
        check(code == 1 and data["failed"] == 1 and data["passed"] == 8, "独占失败未保留")
        check(data["exclusive"] == names and data["jobs"] == 3, "独占清单或并发上限错误")
        rows = data["results"]
        check([r["name"] for r in rows[:3]] == ["tests/test_a.py", "tests/test_b.py", "tests/test_solo.py"]
              and rows[2]["returncode"] == 9, "独占不能改变汇总顺序或退出码")
        active = set()
        peak = count = 0
        for line in err.getvalue().splitlines():
            if line.startswith("START "):
                name = line[6:]
                active.add(name)
                peak = max(peak, len(active))
                if any(s[6:].split("[", 1)[0] in names for s in active):
                    check(len(active) == 1, "独占任务执行时有其他任务在跑")
                    count += 1
            elif line.startswith("END "):
                active.remove(line.split()[1])
        check((peak, count, active) == (2, 7, set()), "普通脚本未并行或独占分组缺失")
        with redirect_stderr(StringIO()):
            for invalid in (["test_missing.py"], ["test_solo.py"] * 2, ["../test_a.py"]):
                with TestCase().assertRaises(ValueError):
                    run_test_wall(root, exclusive=invalid)
            with TestCase().assertRaises(ValueError):
                run_test_wall(root, pattern="test_a.py", exclusive=names)
            first = run_test_wall(root, exclusive=names, fail_fast=True, jobs=3)
        check([r.name for r in first] == [r["name"] for r in rows[:3]], "首错即停必须按发现顺序执行")
    print("[通过] 指定脚本独占、分组与普通并发、失败保留和无效文件名检查")


def check_cleanup_error() -> None:
    """当杀进程树的系统工具报告失败时，已完成项、超时与清理失败必须同时可见。"""
    from tools import run_test_wall as wall

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        scripts = root / "tests"
        scripts.mkdir()
        (scripts / "test_ready.py").write_text("print('正常结束')", encoding="utf-8")
        (scripts / "test_slow.py").write_text(
            "import time\nprint('已进入慢操作', flush=True)\ntime.sleep(15)", encoding="utf-8")
        stop = wall.stop_test_process

        def report_failure(child):
            stop(child)
            raise RuntimeError("模拟系统拒绝完整回收")

        report, trace = StringIO(), StringIO()
        with (redirect_stdout(report), redirect_stderr(trace),
              patch.object(wall, "stop_test_process", side_effect=report_failure)):
            code = wall.main(["--root", str(root), "--timeout", "2", "--jobs", "2", "--json"])
        data = json.loads(report.getvalue())
        check(code == 1 and data["failed"] == 1 and data["passed"] == 1, "清理错误丢失回归结果")
        fast, slow = data["results"]
        check(fast["returncode"] == 0 and not fast["timed_out"], "已通过项被覆盖")
        check(slow["returncode"] == 124 and slow["timed_out"], "超时未保留")
        for value in ("已进入慢操作", "模拟系统拒绝完整回收", "END tests/test_slow.py exit=124"):
            check(value in trace.getvalue(), f"缺少诊断 {value}")
    print("[通过] 清理失败保留原始输出、超时和其他脚本的汇总")


def check_inherited_log() -> None:
    """被系统延迟回收的其他句柄不应影响已有退出码。模拟日志还被只读观察者持有。"""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        scripts = root / "tests"
        scripts.mkdir()
        (scripts / "test_writer.py").write_text(
            "import sys\nprint('正文' * 65536)\nprint('警告', file=sys.stderr)\n", encoding="utf-8")
        saved = []
        launch = subprocess.Popen

        def observe(*args, **options):
            # 复制一个继承的写端，由测试本身负责关闭，不启动游离的后台任务。
            for stream in ("stdout", "stderr"):
                if hasattr(options.get(stream), "fileno"):
                    saved.append(os.dup(options[stream].fileno()))
            return launch(*args, **options)

        logs = StringIO()
        try:
            with patch("tools.run_test_wall.subprocess.Popen", side_effect=observe), redirect_stderr(logs):
                task, = run_test_wall(root, timeout_seconds=5, jobs=1)
            check(len(saved) == 2 and task.returncode == 0, "输出被其他句柄引用时未能正常回收")
            check("正文" * 65536 + "\n警告\nEND" in logs.getvalue(), "大块输出或诊断发生丢失")
        finally:
            for fd in saved:
                os.close(fd)


def main() -> int:
    check_qt_lock()
    check_parallel()
    check_shared_devices()
    check_exclusive()
    check_cleanup_error()
    check_inherited_log()
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        tests_dir = root / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_fast.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        from tests._test_descendants import check_released, script as sleeper
        (tests_dir / "test_slow.py").write_text(sleeper(), encoding="utf-8")

        with patch("tools.run_test_wall.verify_environment", side_effect=ValueError("版本漂移")), \
                patch("tools.run_test_wall.subprocess.Popen") as run, TestCase().assertRaisesRegex(ValueError, "版本漂移"):
            run_test_wall(root)
        run.assert_not_called()
        discovered = discover_tests(root)
        check([path.name for path in discovered] == ["test_fast.py", "test_slow.py"], "发现顺序错误")
        diagnostics = StringIO()
        with redirect_stderr(diagnostics):
            results = run_test_wall(root, timeout_seconds=3, jobs=2)
        check_released(root)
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
            "import sys\nassert sys.argv[1::2] == ['--modes','--shard','3'] and len(sys.argv) == 6\n"
            "raise SystemExit(7 if sys.argv[2:5:2] == ['light','1'] else 0)\n", encoding="utf-8")
        with redirect_stderr(StringIO()):
            groups = run_test_wall(root, pattern="test_visual_compat.py")
            first = run_test_wall(root, pattern="test_visual_compat.py", fail_fast=True, jobs=2)
        check([(case.name, case.returncode) for case in groups] == [
            (f"tests/test_visual_compat.py[{mode}-{i}/3]", 7 if (mode, i) == ("light", 1) else 0)
            for mode in ("light", "dark") for i in (1, 2, 3)
        ], "两个主题必须分别执行，某组失败也应保留另一组结果")
        check(len(first) == 1 and first[0].returncode == 7, "按主题分组后仍须支持首错即停")
    print("[通过] 测试墙发现、退出码和超时边界")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
