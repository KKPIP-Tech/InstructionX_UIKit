# -*- coding: utf-8 -*-
"""在离屏环境复用并行测试墙，按轮次保存原始日志、执行清单和独立核对结果。"""

import argparse
from datetime import datetime, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.wall_report import audit, expected_names, read_text

WALL = ROOT / "tools" / "run_test_wall.py"


def revision(root):
    """源码包没有 Git 元数据时仍可测试。只记录当前版本及是否有未提交改动。"""
    if not (root / ".git").exists():
        return None
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, timeout=10, stderr=subprocess.DEVNULL,
                                       encoding="utf-8", errors="replace").strip()

    try:
        return dict(commit=git("rev-parse", "HEAD"),
                    dirty=bool(git("--no-optional-locks", "status", "--porcelain", "--untracked-files=normal")))
    except (OSError, subprocess.SubprocessError):
        return None


def evidence_id(directory):
    """记录原始文件的摘要。即使只改动格式或换行，补测前也须重新核对。"""
    values = {}
    for name in ("summary.json", "wall.log"):
        with (directory / name).open("rb") as stream:
            values[name] = file_digest(stream, "sha256").hexdigest()
    return values


def child_environment(no_samples, output):
    env = os.environ.copy()
    # 启动器覆盖整个声明范围，不让上一次图鉴单测的筛选或输出目录污染本轮。
    for key in ("IX_CHART_KEYS", "IX_MOTION_KEYS", "IX_RECOVERY_KEYS", "IX_CHART_EVIDENCE", "UIKIT_REAL"):
        env.pop(key, None)
    env.update(QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    if no_samples:
        if env.get("UIKIT_WST_REQUIRE_LOCAL") == "1" or env.get("UIKIT_SEG_READER"):
            raise ValueError("已要求机构变体或独立分割读取器，不能同时使用 --no-samples")
        empty = output / "empty"
        empty.mkdir()
        env.update(UIKIT_MEDICAL_SAMPLE_ROOT=str(empty), UIKIT_SPATIAL_DATA=str(empty))
        for key in ("UIKIT_VIDEO_REFERENCES", "UIKIT_WST_REFERENCES", "UIKIT_ECG_REFERENCES",
                    "UIKIT_SPATIAL_WORKLOADS", "UIKIT_SPATIAL_REFERENCE", "UIKIT_DCMTK"):
            env.pop(key, None)
    return env


def run(args, root, output):
    pattern = "test_*.py" if args.full else "test_invariant_*.py"
    expected = expected_names(root, pattern)
    if (len(args.exclusive) != len(set(args.exclusive))
            or set(args.exclusive) - {path.name for path in (root / "tests").glob(pattern) if path.is_file()}):
        raise ValueError("独占文件名不能重复，且必须在本轮清单中")
    env = child_environment(args.no_samples, output)
    summary, log = output / "summary.json", output / "wall.log"
    command = [sys.executable, str(WALL), "--root", str(root), "--pattern", pattern,
               "--platform", "offscreen", "--json"]
    if args.jobs is not None:
        command.extend(["--jobs", str(args.jobs)])
    for name in args.exclusive:
        command.extend(["--exclusive", name])
    if args.font_dir:
        command.extend(["--font-dir", args.font_dir])
    started = datetime.now(timezone.utc).isoformat()
    source = revision(root)
    print(f"按 {pattern} 执行 {len(expected)} 项，证据目录 {output}", flush=True)
    # 文件由子进程直接写入，避免不同终端的重定向转码。即使原脚本失败，也保留证据。
    with summary.open("xb") as stdout, log.open("xb") as stderr:
        status = subprocess.run(command, cwd=root, env=env, stdout=stdout, stderr=stderr).returncode
    payload = json.loads(read_text(summary))
    text = read_text(log)
    if payload.get("exclusive", []) != args.exclusive:
        raise ValueError("运行器返回的独占文件清单与请求不一致")
    report = audit(payload, text, expected=expected)
    if source != revision(root):
        raise ValueError("测试期间 Git 版本或工作区状态发生变化，请用同一份源码重新验证")
    if args.no_samples and any(Path(env["UIKIT_MEDICAL_SAMPLE_ROOT"]).iterdir()):
        raise ValueError("测试写入了预留空目录，无法确认样本隔离")
    report.update(started_utc=started, revision=source, environment=text.splitlines()[0],
                  evidence=evidence_id(output),
                  pattern=pattern, no_samples=args.no_samples, wall_exit=status,
                  python=sys.version.split()[0], platform=sys.platform, strict=args.strict,
                  jobs=payload["jobs"], elapsed_seconds=payload["elapsed_seconds"])
    (output / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"{payload['jobs']} 路并行，{payload['elapsed_seconds']:.2f} 秒，脚本任务通过 {payload['passed']}，"
          f"失败 {len(report['failed'])}，整项跳过 {len(report['skipped'])}")
    unit = report["unittest"]
    print("unittest 报告运行", unit.get("ran", 0), "项，内部跳过", unit.get("skipped", 0),
          "项，预期失败", unit.get("expected failures", 0), "项")
    for name in report["failed"]:
        print("[失败]", name)
    for label, field in (("核查", "issues"), ("分项", "notices")):
        for name, info in report[field].items():
            print(f"[{label}]", name, info)
    if report["skipped"]:
        print("整项跳过的具体原因见 audit.json 的 skipped 字段")
    incomplete = report["skipped"] or report["notices"]
    return int(bool(status or report["failed"] or report["issues"] or (args.strict and incomplete)))


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="运行全部独立脚本，默认仅运行不变量专项")
    parser.add_argument("--no-samples", action="store_true", help="为医疗和空间样本指定空目录，解除外部对照")
    parser.add_argument("--strict", action="store_true", help="遇到跳过、静默、未验证和已知失败也返回 1")
    parser.add_argument("-j", "--jobs", type=int, help="并行数，默认使用可用逻辑核心数")
    parser.add_argument("--exclusive", action="append", default=[], metavar="文件名",
                        help="逐个独占运行指定文件，其他脚本仍并行。可传入多个 --exclusive")
    parser.add_argument("--font-dir", default=os.getenv("QT_QPA_FONTDIR") or
                        ("C:/Windows/Fonts" if sys.platform == "win32" else None))
    args = parser.parse_args(argv)
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE", "0") not in ("", "0"):
        parser.error("测试必须启用 Python 断言，请移除 -O 和 PYTHONOPTIMIZE")
    if args.jobs is not None and args.jobs < 1:
        parser.error("并行数必须为正整数")
    try:
        folder = root / "temp" / "invariant-runs"
        folder.mkdir(parents=True, exist_ok=True)
        output = Path(mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=folder))
        return run(args, root, output)
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as error:
        print(f"本轮执行或证据核对未完成，{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
