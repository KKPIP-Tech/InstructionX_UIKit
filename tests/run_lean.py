# -*- coding: utf-8 -*-
"""独立核对 Lean 定理与 UIKit 的双向操作轨迹。默认严格执行，不安装工具或下载依赖。"""

import argparse
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.formal.jobs import completed, workers
from tests.formal.obligations import LAWS, check_known, check_laws
from tests.formal.protocol import VERSION, audit, compare, source, validate
from tests.run_invariants import revision

MODELS = tuple(LAWS)


def write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def executable(value):
    # 显式路径优先。本地解压版不进入组件库，外部工具链可用环境变量指定。
    folder = ROOT / "temp" / "lean-verification"
    local = (folder / f"lean-{VERSION}-windows/bin/lean.exe" if sys.platform == "win32"
             else folder / f"lean-{VERSION}-linux/bin/lean")
    program = value or os.environ.get("UIKIT_LEAN") or (str(local) if local.is_file() else "lean")
    path = shutil.which(program)
    if not path:
        raise ValueError(f"未找到 Lean {VERSION}，请用 --lean 指定本机可执行文件")
    # 不改写 elan 的代理链接，不在测试脚本内执行安装命令。
    return os.path.abspath(path)


def invoke(program, args, evidence, payload=b"", *, timeout=120):
    output = subprocess.run([program, *args], cwd=ROOT, input=payload, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout)
    evidence.write_bytes(output.stdout)
    evidence.with_suffix(".exit").write_text(str(output.returncode)+"\n", encoding="ascii")
    if output.returncode != 0:
        raise ValueError(f"Lean 退出码 {output.returncode}，见 {evidence}")
    return output.stdout.decode("utf-8")


def run_model(name, lean, root):
    from PySide6.QtWidgets import QApplication
    from InstructionX_UIKit import ThemeManager
    from tests.perf.qt_window_check import checked_callbacks

    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)

    adapter = import_module(f"tests.formal.{name.lower()}")
    folder = root / name
    folder.mkdir()
    cases = list(adapter.samples())
    if hasattr(adapter, "extended_samples"):
        cases.extend(adapter.extended_samples())
    if not cases or len({c.name for c in cases}) != len(cases):
        raise ValueError(f"{name} 真实用例为空或重复")
    check_known(name, cases)
    real, generated, defects = [], [], []
    # 先独立执行真实入口。即使 Lean 拒绝解析，原始事件也会留在证据目录中。
    with checked_callbacks():
        for case in cases:
            validate(case.events)
            row = dict(label=case.name, events=case.events, known=case.defect)
            real.append(row)
            try:
                actual = row["actual"] = adapter.observe(case.events)
                validate(actual)
            except Exception:
                write(folder / "native.json", real)
                raise
    write(folder / "native.json", real)
    module = ROOT / "tests" / "formal" / f"{name}.lean"
    original = module.read_bytes()
    names, code = source(name, original.decode("utf-8"))
    check_laws(name, names)
    path = folder / "Check.lean"
    path.write_bytes(code.encode("utf-8"))
    inputs = json.dumps([r["events"] for r in real], separators=(",", ":")).encode("ascii") + b"\n"
    (folder / "input.json").write_bytes(inputs)
    output = invoke(lean, ["-j2", "-DwarningAsError=true", "--run", str(path)], folder / "lean.log", inputs)
    axioms, (predictions, requests, forecasts) = audit(names, output)
    write(folder / "axioms.json", axioms)
    if not all(isinstance(v, list) and v for v in (predictions, requests, forecasts)):
        raise ValueError(f"{name} 缺少单向或双向轨迹")
    if len(predictions) != len(real) or len(requests) != len(forecasts):
        raise ValueError(f"{name} 丢失模型输出")
    if len(set(map(json.dumps, requests))) != len(requests):
        raise ValueError(f"{name} 生成路径重复")
    for row, expected in zip(real, predictions, strict=True):
        row["predicted"] = expected
    write(folder / "native.json", real)
    for row in real:
        compare(row["label"], row["events"], row["actual"], row["predicted"])
        defect = adapter.violation(row["actual"])
        if defect != row["known"]:
            raise AssertionError(f"{name} {row['label']} 反例发生变化，期望 {row['known']}，实际 {defect}")
        if defect:
            defects.append(dict(case=row["label"], issue=defect))
    with checked_callbacks():
        for index, (events, predicted) in enumerate(zip(requests, forecasts, strict=True), 1):
            validate(events)
            label = f"{name} 生成轨迹 {index}"
            row = dict(events=events, predicted=predicted)
            generated.append(row)
            try:
                actual = row["actual"] = adapter.observe(events)
                compare(label, events, actual, predicted)
                if error := adapter.violation(actual):
                    raise AssertionError(f"{label} 出现违规效果 {error}")
            except Exception:
                write(folder / "generated.json", generated)
                raise
    write(folder / "generated.json", generated)
    summary = dict(theorems=len(axioms), native=len(real), generated=len(generated), defects=defects,
                   observations=sum(len(r["actual"]) for r in real+generated),
                   sha256=sha256(original).hexdigest())
    if original != module.read_bytes():
        raise ValueError("证明文件在执行期间被修改")
    print(f"{name} 定理 {len(axioms)}，实际到模型 {len(real)}，模型到实际 {len(generated)}，"
          f"已知反例 {len(defects)}", flush=True)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", help="本地 Lean 可执行文件路径")
    parser.add_argument("--model", choices=MODELS, action="append", help="只执行指定模型，可重复")
    parser.add_argument("--allow-known", action="store_true", help="兼容旧命令，已修复的反例一律严格检查")
    parser.add_argument("-j", "--jobs", type=int, help="并发的模型数，默认按可用逻辑核心数")
    args = parser.parse_args(argv)
    if args.jobs is not None and args.jobs < 1:
        parser.error("并行数必须为正整数")
    if not __debug__ or os.getenv("PYTHONOPTIMIZE", "0") not in ("", "0"):
        parser.error("真实回放必须开启 Python 断言")
    selection = args.model or MODELS
    if len(set(selection)) != len(selection):
        parser.error("重复选择模型")
    folder = ROOT / "temp" / "lean-runs"
    folder.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix="run-", dir=folder))
    print("证据目录", out, flush=True)
    started = monotonic()
    info = dict(revision=revision(ROOT), selected=selection, jobs=workers(selection, args.jobs),
                allow_known=args.allow_known,
                python=sys.version.split()[0], models={}, errors={})
    try:
        lean = executable(args.lean)
        info["lean"] = invoke(lean, ["--version"], out / "version.log", timeout=20).strip()
        if not info["lean"].startswith(f"Lean (version {VERSION},") or len(info["lean"].splitlines()) != 1:
            raise ValueError(f"需要 Lean {VERSION}，实际为 {info['lean']}")
        from tools.check_qt_lock import verify_environment
        info["environment"] = verify_environment()
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        if sys.platform == "win32":
            os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
        print(f"并行上限 {info['jobs']}，共 {len(selection)} 组模型", flush=True)
        for name, task in completed(selection, info["jobs"], run_model, lean, out):
            try:
                info["models"][name] = task.result()
            except Exception as exc:
                import traceback
                (out / f"{name}.error").write_text(traceback.format_exc(), encoding="utf8")
                info["errors"][name] = f"{type(exc).__name__} {exc}"
                print(f"[核查] {name} {exc}", file=sys.stderr)
            write(out / "summary.json", info)
        if set(info["models"]) | set(info["errors"]) != set(selection):
            raise ValueError("模型结果缺失或超出选择范围")
        if info["revision"] != revision(ROOT):
            raise ValueError("版本或工作区状态发生变化")
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
        info["errors"]["environment"] = str(exc)
        print(f"[配置] {exc}", file=sys.stderr)
        code = 2
    else:
        known = {d["issue"] for r in info["models"].values() for d in r["defects"]}
        if known:
            print("[保留反例]", ", ".join(sorted(known)))
        code = 2 if info["errors"] else int(bool(known))
    info["elapsed_seconds"] = round(monotonic() - started, 3)
    info["exit"] = code
    write(out / "summary.json", info)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
