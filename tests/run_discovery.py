# -*- coding: utf-8 -*-
"""用独立的 check-invariants 搜索，回放首个反例，再以实测事件检查模型遗漏。"""

import argparse
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.formal.protocol import VERSION, validate
from tests.run_lean import executable, invoke, revision, write

SOURCES = {
    "Callbacks": ("desktop/commands.py", "desktop/shortcuts.py"),
    "Publishing": ("desktop/persistence.py",),
    "Notification": ("charts/inbox.py", "charts/channel.py"),
}
LAWS = {
    "Callbacks": ("Subject.latest_and_close", "Subject.leak_persists"),
    "Publishing": ("Subject.cleanup_takes_other", "Subject.own_removal"),
    "Notification": ("Subject.nested_delivery", "Subject.fresh_once"),
}
REPAIRS = {
    "Callbacks": ("Subject.after_close", "Subject.installed", "Subject.notify_clean",
                  "Subject.after_refresh", "Subject.safe"),
    "Publishing": ("Subject.publication", "Subject.advance_owns", "Subject.isolated", "Subject.safe"),
}
DEPTH = 6


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def validate_witness(record, actions, *, prove):
    """从事件编号核实名称和深度。没有通过独立反证的输入不能作为已证候选回放。"""
    search = record["search"]
    if type(record["exit"]) is not int or record["exit"] != 1 or search["status"] != "counterexample":
        raise ValueError("没有得到可核验的反例，需检查模型范围、预算或新行为")
    if search["labels"] != list(actions):
        raise ValueError("动作表已变化，需重新核对实际映射")
    ids = search["trace"]
    if (not isinstance(ids, list) or len(ids) > DEPTH or
            any(type(i) is not int or not 0 <= i < len(actions) for i in ids)):
        raise ValueError("事件编号不合法")
    item = record["candidate"]
    validate(item["states"])
    if item["events"] != [actions[i] for i in ids] or len(item["states"]) != len(ids)+1:
        raise ValueError("事件与观察不对应")
    shorter = prove and bool(ids)
    if record["proofs"] != (["violationFound", "smallerSafe"] if shorter else ["violationFound"]):
        raise ValueError("反例核验不完整")
    if shorter and (type(record["proven_depth"]) is not int or record["proven_depth"] != len(ids)-1):
        raise ValueError("最短性核验深度不正确")
    return item


def search(driver, lean, fragment, folder, *, actual=None):
    args = [sys.executable, "-B", str(driver), str(fragment), "--lean", lean, "--depth", str(DEPTH),
            "--out", str(folder)]
    laws = sorted((REPAIRS if fragment.parent.name == "repaired" else LAWS)[fragment.stem])
    for theorem in laws:
        args.extend(["--require-theorem", theorem])
    args.extend(["--prove-bound"] if actual is None else ["--actual", str(actual)])
    process = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=420)
    tag = "first" if actual is None else "reverse"
    write(folder / (tag + "-command.json"), args)
    (folder / (tag + ".log")).write_bytes(process.stdout + process.stderr)
    data = json.loads(process.stdout)
    directory = Path(data.pop("directory")).resolve()
    if (directory.parent != folder.resolve() or data["exit"] != process.returncode
            or json.loads((directory/"result.json").read_bytes()) != data):
        raise ValueError("搜索命令状态或实际证据不匹配")
    if data.get("error") or data.get("exit") == 2:
        raise ValueError(f"工具无法核验，见 {directory} {data.get('error', '')}")
    if data["required_theorems"] != laws or data["additional_audits"] != laws:
        raise ValueError("请核对项目定理和实际公理清单")
    if (not data["lean"].startswith(f"Lean (version {VERSION},")
            or data["search"]["limits"]["depth"] != DEPTH):
        raise ValueError("工具链版本或搜索深度不一致")
    if (data["model_sha256"] != digest(fragment) or data["model"] != fragment.name
            or data["kernel_sha256"] != digest(driver.with_name("InvariantSearch.lean"))):
        raise ValueError("模型版本不匹配")
    return directory.name, data


def validate_repaired(record, actions):
    search = record["search"]
    if (type(record["exit"]) is not int or record["exit"] != 0
            or search["status"] != "bounded_clear" or search["trace"] != []
            or search["labels"] != list(actions) or record["differences"]
            or "Subject.safe" not in record["additional_audits"]):
        raise ValueError("修复模型缺少安全证明、发现反例或与实际操作不符")


def run_case(name, driver, lean, folder):
    folder.mkdir()
    base = ROOT / "tests" / "discovery"
    fragment = base / (name+".lean")
    files = [fragment, base / (name.lower()+".py"), driver, driver.with_name("InvariantSearch.lean")]
    files.extend(ROOT / "InstructionX_UIKit" / p for p in SOURCES[name])
    fixed = name in REPAIRS
    current = base / "repaired" / fragment.name if fixed else fragment
    if fixed:
        files.append(current)
    digests = {str(p): digest(p) for p in files}
    write(folder / "inputs.json", digests)
    # 先保存无实际样本、无预设操作的搜索，之后才载入 Qt 或双线程回放。
    path, first = search(driver, lean, fragment, folder)
    adapter = import_module(f"tests.discovery.{name.lower()}")
    if first["actual_count"] != 0 or first["differences"]:
        raise ValueError("首轮搜索不得引用回放结果")
    witness = validate_witness(first, adapter.ACTIONS, prove=True)
    result = adapter.observe(witness["events"])
    write(folder / "replay.json", dict(events=witness["events"], **result))
    states = result["states"]
    validate(states)
    if len(states) != len(witness["states"]):
        raise AssertionError("未能实际回放全部操作")
    for i, (observed, predicted) in enumerate(zip(states, witness["states"], strict=True)):
        if fixed and i == len(states) - 1:
            if observed == predicted or adapter.violates(observed) or not adapter.violates(predicted):
                raise AssertionError("原反例在当前实现未得到明确修复")
        elif observed != predicted:
            raise AssertionError(f"第 {i} 步首次分歧。实测 {observed}，模型 {predicted}")
    if name == "Notification":
        fresh = adapter.observe(witness["events"], live=True)
        write(folder / "real-timer.json", fresh)
        if any(result[field] != fresh[field] for field in ("states", "applied", "stale")):
            raise AssertionError("受控时钟与 Qt 定时器回放不符，须检查调度条件")
    if any(map(adapter.violates, states[:-1])) or (not fixed and not adapter.violates(states[-1])):
        raise AssertionError("实际效果不支持反例或其最短性")
    rows = []
    if fixed:
        rows.append(dict(name="旧模型最短反例", events=witness["events"], states=states))
    for key, events in adapter.samples().items():
        real = adapter.observe(events)
        validate(real["states"])
        rows.append(dict(name=key, events=events, states=real["states"]))
    actual = folder / "observed.json"
    write(actual, rows)
    reverse, record = search(driver, lean, current, folder, actual=actual)
    if fixed:
        validate_repaired(record, adapter.ACTIONS)
        if any(adapter.violates(s) for r in rows for s in r["states"]):
            raise AssertionError("实际操作违反独立判据")
    elif validate_witness(record, adapter.ACTIONS, prove=False) != witness:
        raise ValueError("检查真实输入时产生不同的候选")
    if (not rows or record["actual_count"] != len(rows)
            or json.loads((folder/reverse/"actual.json").read_bytes()) != rows):
        raise ValueError("实际样本缺失或被预筛")
    if record["differences"]:
        raise AssertionError(f"实际操作与模型首次分歧 {record['differences'][0]}")
    if digests != {str(p): digest(p) for p in files}:
        raise ValueError("检查期间源码或搜索器发生变化")
    return dict(search=path, reverse=reverse, events=witness["events"], reproduced=not fixed,
                current_laws=record["additional_audits"], current_search=record["search"]["status"],
                proof=first["proofs"], laws=first["required_theorems"],
                shorter_safe_through=first.get("proven_depth"),
                attempts=first["search"]["attempts"], distinct=first["search"]["states"],
                samples=len(rows), observations=sum(len(r["states"]) for r in rows),
                violating_samples=sum(any(map(adapter.violates, r["states"])) for r in rows))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", type=Path, default=ROOT / ".agents" / "skills" / "check-invariants",
                        help="已审阅的通用技能目录，不在测试时下载")
    parser.add_argument("--lean", help="本机 Lean 4 可执行文件")
    parser.add_argument("--model", choices=SOURCES)
    args = parser.parse_args(argv)
    if not __debug__ or os.getenv("PYTHONOPTIMIZE", "0") not in ("", "0"):
        parser.error("真实回放必须开启 Python 断言")
    folder = ROOT / "temp" / "lean-runs"
    folder.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix="discovery-", dir=folder))
    print("证据目录", out, flush=True)
    info = dict(revision=revision(ROOT), python=sys.version.split()[0], models={}, errors={})
    try:
        driver = args.skill.resolve() / "scripts" / "find_invariant.py"
        if not driver.is_file():
            raise ValueError("请用 --skill 指定带有搜索模块的 check-invariants 目录")
        lean = executable(args.lean)
        info["lean"] = invoke(lean, ["--version"], out / "version.log", timeout=20).strip()
        if not info["lean"].startswith(f"Lean (version {VERSION},"):
            raise ValueError(f"需要 Lean {VERSION}，实际为 {info['lean']}")
        from tools.check_qt_lock import verify_environment
        info["environment"] = verify_environment()
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        if sys.platform == "win32":
            os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
        for name in ([args.model] if args.model else SOURCES):
            try:
                case = run_case(name, driver, lean, out / name)
                info["models"][name] = case
                state = "仍复现" if case["reproduced"] else "已修复"
                print(f"{name} {state} {case['events']}。反向核对 {case['samples']} 条，"
                      f"共 {case['observations']} 个状态", flush=True)
            except Exception as exc:
                info["errors"][name] = f"{type(exc).__name__} {exc}"
                (out / f"{name}.error").write_text(traceback.format_exc(), encoding="utf8")
                print(f"[核查] {name} {exc}", file=sys.stderr)
            write(out / "summary.json", info)
        if info["revision"] != revision(ROOT):
            raise ValueError("版本或工作区状态发生变化")
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as exc:
        info["errors"]["environment"] = str(exc)
        print(f"[配置] {exc}", file=sys.stderr)
    open_case = any(row["reproduced"] for row in info["models"].values())
    info["exit"] = 2 if info["errors"] or not info["models"] else int(open_case)
    write(out / "summary.json", info)
    return info["exit"]


if __name__ == "__main__":
    raise SystemExit(main())
