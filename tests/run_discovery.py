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
from time import monotonic
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.formal.jobs import completed, workers
from tests.formal.protocol import VERSION, validate
from tests.run_lean import executable, invoke, revision, write

SOURCES = {
    "Handles": ("spatial/device.py", "spatial/bins_gpu.py", "spatial/gaussian_gpu.py"),
    "Callbacks": ("desktop/commands.py", "desktop/shortcuts.py"),
    "Publishing": ("desktop/persistence.py",),
    "Notification": ("charts/inbox.py", "charts/channel.py"),
}
# 保留最先发现问题的途径。旧模型现在能复现，并不意味着当时由 Lean 首先发现。
ORIGINS = {
    "Handles": "native",
    "Callbacks": "search",
    "Publishing": "search",
    "Notification": "search",
}
LAWS = {
    "Handles": ("Subject.keeps_alias", "Subject.retained_on_resize"),
    "Callbacks": ("Subject.latest_and_close", "Subject.leak_persists"),
    "Publishing": ("Subject.cleanup_takes_other", "Subject.own_removal"),
    "Notification": ("Subject.nested_delivery", "Subject.fresh_once"),
}
REPAIRS = {
    "Handles": ("Subject.isolated", "Subject.no_resurrection", "Subject.retained_on_resize",
                "Subject.release_twice", "Subject.safe"),
    "Notification": ("Subject.idempotent", "Subject.nested_once", "Subject.pause_ok",
                     "Subject.silence_ok", "Subject.incoming_ok", "Subject.safe"),
    "Callbacks": ("Subject.after_close", "Subject.installed", "Subject.notify_clean",
                  "Subject.after_refresh", "Subject.safe"),
    "Publishing": ("Subject.publication", "Subject.advance_owns", "Subject.isolated", "Subject.safe"),
}
DEPTH = 6


def engine(skill=None):
    """随测试分支保存可复现的搜索器，允许显式对照另一份经过审阅的实现。"""
    base = (skill.resolve() / "scripts" if skill is not None
            else ROOT / "tests" / "discovery" / "engine")
    for name in ("find_invariant.py", "InvariantSearch.lean", "Alternatives.lean"):
        if not (base/name).is_file():
            raise ValueError(f"缺少搜索器文件 {base/name}，请检查测试分支或 --skill 路径")
    return base / "find_invariant.py"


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
    if (not isinstance(ids, list) or not ids or len(ids) > DEPTH or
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


def search(driver, lean, fragment, folder, *, actual=None, choices=None):
    args = [sys.executable, "-B", str(driver), str(fragment), "--lean", lean, "--depth", str(DEPTH),
            "--out", str(folder)]
    laws = sorted((REPAIRS if fragment.parent.name == "repaired" else LAWS)[fragment.stem])
    for theorem in laws:
        args.extend(["--require-theorem", theorem])
    args.extend(["--prove-bound"] if actual is None else ["--actual", str(actual)])
    if choices:
        args.extend(["--choices", str(choices)])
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
    if choices and data["alternatives_sha256"] != digest(driver.with_name("Alternatives.lean")):
        raise ValueError("多分支核对器版本不匹配")
    return directory.name, data


def validate_repaired(record, actions):
    search = record["search"]
    if (type(record["exit"]) is int and record["exit"] == 1 and record["differences"]
            and search["status"] == "bounded_clear"):
        raise AssertionError(f"实际操作与模型首次分歧 {record['differences'][0]}")
    if (type(record["exit"]) is not int or record["exit"] != 0
            or search["status"] != "bounded_clear" or search["trace"] != []
            or search["labels"] != list(actions) or record["differences"]
            or "Subject.safe" not in record["additional_audits"]):
        raise ValueError("修复模型缺少安全证明、发现反例或与实际操作不符")


def check_hidden(driver, lean, folder, model, adapter, rows):
    """按可见历史重新核对全部实测记录。人工负对照另建目录，不算作真实缺陷。"""
    hidden = folder / "hidden"
    repaired = hidden / "repaired"
    repaired.mkdir(parents=True)
    fragment = repaired / model.name
    body = model.read_text(encoding="utf8")
    marker = "def includeListener := true"
    if body.count(marker) != 1:
        raise ValueError("模型的观察开关不唯一")
    fragment.write_text(body.replace(marker, "def includeListener := false"), encoding="utf8")
    choices = hidden / "choices.json"
    mapping = {"listen": list(adapter.HOOKS)}
    write(choices, mapping)

    def align(subdir, samples):
        target = hidden / subdir
        target.mkdir()
        actual = target / "observed.json"
        write(actual, samples)
        key, record = search(driver, lean, fragment, target, actual=actual, choices=choices)
        result = target / key
        if (record["actual_count"] != len(samples)
                or json.loads((result / "actual.json").read_bytes()) != samples
                or json.loads((result / "choices.json").read_bytes()) != mapping):
            raise ValueError("隐去监听器后的观察或映射不完整")
        predictions = json.loads((result / "predictions.json").read_bytes())
        return record, {r["name"]: v for r, v in zip(samples, predictions, strict=True)}

    observed = adapter.visible_traces(rows)
    result, predictions = align("observed", observed)
    validate_repaired(result, adapter.ACTIONS)
    counts = {k: predictions[k]["counts"] for k in (adapter.FIRST, adapter.SECOND)}
    if counts != {adapter.FIRST: [1, 4, 3, 4, 1, 1], adapter.SECOND: [1, 4, 1, 4, 3, 1]}:
        raise AssertionError(f"未保留所有与历史相容的内部状态 {counts}")
    control = adapter.splice_control(observed)
    wrong, _ = align("negative", [control])
    actual = control["states"][-1]
    allowed = next(row["states"][-1] for row in observed if row["name"] == adapter.FIRST)
    expected = dict(status="mismatch", name=control["name"], step=5, prefix=control["events"],
                    actual=actual, possible=[allowed])
    if (type(wrong["exit"]) is not int or wrong["exit"] != 1
            or wrong["search"] != result["search"] or wrong["differences"] != [expected]):
        raise AssertionError("未能在第 5 步排除跨历史拼接，检查逐步去重与前缀约束")
    return dict(samples=len(observed), observations=sum(len(r["states"]) for r in observed),
                retained=counts, rejected_control=expected)


def run_case(name, driver, lean, folder):
    folder.mkdir()
    base = ROOT / "tests" / "discovery"
    fragment = base / (name+".lean")
    files = [fragment, base / (name.lower()+".py"), driver, driver.with_name("InvariantSearch.lean")]
    files.extend(ROOT / "InstructionX_UIKit" / p for p in SOURCES[name])
    current = base / "repaired" / fragment.name
    files.append(current)
    if name == "Callbacks":
        files.append(driver.with_name("Alternatives.lean"))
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
        if i == len(states) - 1:
            if observed == predicted or adapter.violates(observed) or not adapter.violates(predicted):
                raise AssertionError("原反例在当前实现未得到明确修复")
        elif observed != predicted:
            raise AssertionError(f"第 {i} 步首次分歧。实测 {observed}，模型 {predicted}")
    if name == "Notification":
        fresh = adapter.observe(witness["events"], live=True)
        write(folder / "real-timer.json", fresh)
        if any(result[field] != fresh[field] for field in ("states", "applied", "stale")):
            raise AssertionError("受控时钟与 Qt 定时器回放不符，须检查调度条件")
    if any(map(adapter.violates, states[:-1])):
        raise AssertionError("修复后的较短路径已有违规")
    rows = [dict(name="旧模型最短反例", events=witness["events"], states=states)]
    for key, events in adapter.samples().items():
        real = adapter.observe(events)
        validate(real["states"])
        rows.append(dict(name=key, events=events, states=real["states"]))
    actual = folder / "observed.json"
    write(actual, rows)
    reverse, record = search(driver, lean, current, folder, actual=actual)
    validate_repaired(record, adapter.ACTIONS)
    if any(adapter.violates(s) for r in rows for s in r["states"]):
        raise AssertionError("实际操作违反独立判据")
    if (not rows or record["actual_count"] != len(rows)
            or json.loads((folder/reverse/"actual.json").read_bytes()) != rows):
        raise ValueError("实际样本缺失或被预筛")
    hidden = (check_hidden(driver, lean, folder, current, adapter, rows)
              if name == "Callbacks" else None)
    if digests != {str(p): digest(p) for p in files}:
        raise ValueError("检查期间源码或搜索器发生变化")
    return dict(origin=ORIGINS[name], search=path, reverse=reverse, events=witness["events"],
                reproduced=False, hidden=hidden,
                current_laws=record["additional_audits"], current_search=record["search"]["status"],
                proof=first["proofs"], laws=first["required_theorems"],
                shorter_safe_through=first.get("proven_depth"),
                attempts=first["search"]["attempts"], distinct=first["search"]["states"],
                samples=len(rows), observations=sum(len(r["states"]) for r in rows),
                violating_samples=sum(any(map(adapter.violates, r["states"])) for r in rows))


def _run(name, driver, lean, out):
    return run_case(name, driver, lean, out / name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", type=Path, help="可选，改用已审阅的 check-invariants 技能目录")
    parser.add_argument("--lean", help="本机 Lean 4 可执行文件")
    parser.add_argument("--model", choices=SOURCES)
    parser.add_argument("-j", "--jobs", type=int, help="并发搜索的模型数，默认按可用逻辑核心数")
    args = parser.parse_args(argv)
    if args.jobs is not None and args.jobs < 1:
        parser.error("并行数必须为正整数")
    if not __debug__ or os.getenv("PYTHONOPTIMIZE", "0") not in ("", "0"):
        parser.error("真实回放必须开启 Python 断言")
    folder = ROOT / "temp" / "lean-runs"
    folder.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix="discovery-", dir=folder))
    print("证据目录", out, flush=True)
    selection = [args.model] if args.model else list(SOURCES)
    started = monotonic()
    info = dict(revision=revision(ROOT), python=sys.version.split()[0], selected=selection,
                jobs=workers(selection, args.jobs), models={}, errors={}, failures={})
    try:
        driver = engine(args.skill)
        info["engine"] = str(driver)
        lean = executable(args.lean)
        info["lean"] = invoke(lean, ["--version"], out / "version.log", timeout=20).strip()
        if not info["lean"].startswith(f"Lean (version {VERSION},"):
            raise ValueError(f"需要 Lean {VERSION}，实际为 {info['lean']}")
        from tools.check_qt_lock import verify_environment
        info["environment"] = verify_environment()
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        if sys.platform == "win32":
            os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
        print(f"并行上限 {info['jobs']}，共 {len(selection)} 组独立搜索", flush=True)
        for name, task in completed(selection, info["jobs"], _run, driver, lean, out):
            try:
                case = task.result()
                info["models"][name] = case
                origin = {"native": "原生诊断", "search": "Lean 搜索"}[case["origin"]]
                print(f"{name}（{origin}）已修复 {case['events']}。反向核对 {case['samples']} 条，"
                      f"共 {case['observations']} 个状态", flush=True)
            except Exception as exc:
                bucket = "failures" if isinstance(exc, AssertionError) else "errors"
                info[bucket][name] = f"{type(exc).__name__} {exc}"
                (out / f"{name}.error").write_text(traceback.format_exc(), encoding="utf8")
                print(f"[核查] {name} {exc}", file=sys.stderr)
            write(out / "summary.json", info)
        if set(info["models"]) | set(info["errors"]) | set(info["failures"]) != set(selection):
            raise ValueError("搜索结果缺失或超出选择范围")
        if info["revision"] != revision(ROOT):
            raise ValueError("版本或工作区状态发生变化")
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
        info["errors"]["environment"] = str(exc)
        print(f"[配置] {exc}", file=sys.stderr)
    info["elapsed_seconds"] = round(monotonic() - started, 3)
    info["exit"] = 2 if info["errors"] else 1 if info["failures"] else 0 if info["models"] else 2
    write(out / "summary.json", info)
    return info["exit"]


if __name__ == "__main__":
    raise SystemExit(main())
