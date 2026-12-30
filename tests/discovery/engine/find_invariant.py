# -*- coding: utf-8 -*-
"""运行本机 Lean 4，搜索违规轨迹，再单独编译具体的反证或有界证明。只运行已审阅的 Lean 源码。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ALLOWED = {"propext", "Classical.choice", "Quot.sound"}
MARKER = "INVARIANT-SEARCH "
BASE = """
#print axioms InvariantSearch.refute
#print axioms InvariantSearch.bounded
#print axioms InvariantSearch.inductiveSafety
"""
ENTRY = """
open Lean InvariantSearch

def main : IO Unit := do
  let .ok actual := (Json.parse (← (← IO.getStdin).getLine)).bind
    (fromJson? (α := List (List String))) | throw (IO.userError "输入格式无效")
  let labels := Subject.model.labels
  let observations := actual.map fun events =>
    observe Subject.model Subject.view (events.map fun e => labels.idxOf e)
  let r := search Subject.model ⟨DEPTH,STATES,ATTEMPTS⟩
  let path := observe Subject.model Subject.view r.trace
  IO.println ("INVARIANT-SEARCH " ++
    (toJson [toJson r, toJson path, toJson observations]).compress)
"""


ALTERNATIVE_ENTRY = """
open Lean InvariantSearch

def main : IO Unit := do
  let .ok (choices, actual) := (Json.parse (← (← IO.getStdin).getLine)).bind
      (fromJson? (α := Alternatives.Choices × List Alternatives.Sample))
    | throw (IO.userError "多分支输入格式无效")
  let bounds : Limits := ⟨DEPTH,STATES,ATTEMPTS⟩
  let observations := Alternatives.explainAll Subject.model Subject.view bounds choices actual
  let r := search Subject.model bounds
  let path := observe Subject.model Subject.view r.trace
  IO.println ("INVARIANT-SEARCH " ++
    (toJson [toJson r, toJson path, toJson observations]).compress)
"""


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("JSON 字段重复 " + name)
        result[name] = value
    return result


def natural(n):
    return type(n) is int and n >= 0


def states(rows):
    if not (isinstance(rows, list) and rows and all(
        isinstance(row, list) and row and all(natural(v) for v in row) for row in rows
    )):
        raise ValueError("逐步观察必须是非空自然数行的数组")


def read_actual(file):
    if file is None:
        return []
    rows = json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(rows, list) or not rows:
        raise ValueError("提供了回放文件但缺少实际轨迹")
    names = set()
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str) or not r["name"].strip():
            raise ValueError("缺少样本名称")
        if r["name"] in names:
            raise ValueError("样本重名")
        names.add(r["name"])
        events = r.get("events")
        if not isinstance(events, list) or not all(isinstance(e, str) and e.strip() for e in events):
            raise ValueError("事件应为按发生顺序记录的标签")
        states(r.get("states"))
        if len(r["states"]) != len(events) + 1:
            raise ValueError("须保留初态及每次操作后的状态，包括拒绝与无变化")
    return rows


def read_choices(file, actual):
    if file is None:
        return None
    choices = json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not actual or not isinstance(choices, dict) or not choices:
        raise ValueError("多分支核对需要非空映射和独立实际轨迹")
    for event, actions in choices.items():
        if (not event.strip() or not isinstance(actions, list) or not actions
                or not all(isinstance(a, str) and a.strip() for a in actions)
                or len(set(actions)) != len(actions)):
            raise ValueError("动作映射必须是非空且无重复的名称列表")
    return choices


def alternative_difference(sample, prediction):
    counts, status = prediction["counts"], prediction["status"]
    expected = prediction["expected"]
    if not isinstance(counts, list) or not all(natural(n) and n > 0 for n in counts):
        raise ValueError("存活状态数无效")
    if counts and counts[0] != 1:
        raise ValueError("起始状态数无效")
    i = len(counts)
    if status == "matched":
        if i != len(sample["states"]) or expected != []:
            raise ValueError("多分支回放缺少观察")
        return None
    if (status not in ("rejected", "mismatch", "inconclusive")
            or i >= len(sample["states"]) or (i == 0 and status != "mismatch")):
        raise ValueError("多分支回放的结果或位置无效")
    result = dict(name=sample["name"], step=i, status=status, prefix=sample["events"][:i],
                  actual=sample["states"][i])
    if status == "mismatch":
        states(expected)
        if result["actual"] in expected:
            raise ValueError("实际观察在允许结果中")
        result["possible"] = expected
    elif expected != []:
        raise ValueError("无后继或未完成时不能声称已有完整预测")
    return result


def first_difference(sample, prediction):
    real = sample["states"]
    expected = prediction["states"]
    states(expected)
    rejected = prediction["rejected"]
    if rejected is not None and (not natural(rejected) or not 1 <= rejected < len(real)):
        raise ValueError("拒绝位置不合法")
    if len(expected) != (len(real) if rejected is None else rejected):
        raise ValueError("模型回放长度与拒绝位置不符")
    for i, row in enumerate(expected):
        if row != real[i]:
            return dict(name=sample["name"], step=i, status="mismatch", prefix=sample["events"][:i],
                        actual=real[i], predicted=row)
    if rejected is not None:
        return dict(name=sample["name"], step=rejected, status="rejected",
                    prefix=sample["events"][:rejected], actual=real[rejected])
    return None


def check_log(log, required, search):
    found = {}
    data = None
    for line in log.splitlines():
        if not line.strip():
            continue
        if line.startswith(MARKER) and search and data is None:
            data = json.loads(line[len(MARKER):], object_pairs_hook=unique)
            continue
        m = re.fullmatch(r"'(.+)' (?:does not depend on any axioms|depends on axioms: \[([^\]]+)\])", line)
        if not m:
            raise ValueError("未核实的 Lean 输出 " + line[:200])
        name, deps = m.groups()
        uses = deps.split(", ") if deps else []
        if name in found or not set(uses) <= ALLOWED:
            raise ValueError(f"重复或存在未许可依赖 {name} {uses}")
        found[name] = uses
    if not set(required).issubset(found):
        raise ValueError("缺少公理核对 " + str(set(required) - set(found)))
    if search and (not isinstance(data, list) or len(data) != 3):
        raise ValueError("缺少完整的搜索输出")
    return found, data


def invoke(options, directory, name, args, payload=b""):
    proc = subprocess.run([options.lean, *args], input=payload, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=options.timeout)
    (directory / (name + ".log")).write_bytes(proc.stdout)
    (directory / (name + ".exit")).write_text(str(proc.returncode)+"\n", encoding="ascii")
    if proc.returncode:
        raise ValueError(f"Lean 检查未完成，见 {name}.log")
    return proc.stdout.decode("utf-8")


def execute(options, directory, info):
    tool = shutil.which(options.lean)
    if not tool:
        raise ValueError("找不到 Lean 4，未执行搜索或证明")
    options.lean = os.path.abspath(tool)
    version = invoke(options, directory, "version", ["--version"]).strip()
    info["lean"] = version
    if not version.startswith("Lean (version 4.") or len(version.splitlines()) != 1:
        raise ValueError("需要 Lean 4")
    kernel = (HERE / "InvariantSearch.lean").read_bytes()
    subject = options.model.read_bytes()
    info.update(model=options.model.name, model_sha256=hashlib.sha256(subject).hexdigest(),
                kernel_sha256=hashlib.sha256(kernel).hexdigest())
    code = kernel.decode("utf-8-sig")+"\n"+subject.decode("utf-8-sig")+"\n"+BASE
    actual = read_actual(options.actual)
    save(directory/"actual.json", actual)
    choices = read_choices(options.choices, actual)
    if choices:
        save(directory/"choices.json", choices)
        extra = (HERE/"Alternatives.lean").read_bytes()
        info["alternatives_sha256"] = hashlib.sha256(extra).hexdigest()
        code += "\n"+extra.decode("utf-8-sig")+"\n"
    if re.search(r"\b(sorry|admit|axiom|unsafe|native_decide)\b", code):
        raise ValueError("模板内不使用占位证明、未审查公理或本机求值证明")
    template = ALTERNATIVE_ENTRY if choices else ENTRY
    entry = (template.replace("DEPTH", str(options.depth)).replace("STATES", str(options.states))
             .replace("ATTEMPTS", str(options.attempts)))
    cmd = ["-DwarningAsError=true", "-j2"]
    search = directory/"Search.lean"
    search.write_bytes((code+entry).encode("utf-8"))
    rows = ([list(choices.items()), [[r["events"], r["states"]] for r in actual]]
            if choices else [r["events"] for r in actual])
    payload = (json.dumps(rows, ensure_ascii=False)+"\n").encode("utf-8")
    (directory/"input.json").write_bytes(payload)
    output = invoke(options, directory, "search", cmd+["--run", str(search)], payload)
    core = {"InvariantSearch.refute", "InvariantSearch.bounded", "InvariantSearch.inductiveSafety"}
    if choices:
        core.update({"InvariantSearch.Alternatives.mem_unique", "InvariantSearch.Alternatives.survives_iff"})
    required = set(options.require_theorem)
    axioms, (report, path, predictions) = check_log(output, core | required, True)
    info["required_theorems"] = sorted(required)
    info["additional_audits"] = sorted(set(axioms) - core)
    save(directory/"search-axioms.json", axioms)
    save(directory/"predictions.json", predictions)
    info["search"] = report
    labels, ids, status = report["labels"], report["trace"], report["status"]
    if status not in ("counterexample", "bounded_clear", "inconclusive"):
        raise ValueError("搜索状态无效")
    if not isinstance(labels, list) or not all(isinstance(s, str) and s.strip() for s in labels):
        raise ValueError("无效事件标签")
    if len(set(labels)) != len(labels):
        raise ValueError("不同动作的标签重复，无法反向重放")
    if choices:
        for event, actions in choices.items():
            if event in labels or not set(actions).issubset(labels):
                raise ValueError("映射不可改写原有动作或指向未知动作 " + event)
    if not isinstance(ids, list) or not all(natural(i) and i < len(labels) for i in ids):
        raise ValueError("动作编号超出定义")
    if len(ids) > options.depth or (status != "counterexample" and ids):
        raise ValueError("反例深度或状态无效")
    if not isinstance(predictions, list) or len(predictions) != len(actual):
        raise ValueError("遗漏实际操作")
    info["actual_count"] = len(actual)
    check = alternative_difference if choices else first_difference
    diffs = [check(a, b) for a, b in zip(actual, predictions)]
    info["differences"] = [d for d in diffs if d is not None]
    info["proofs"] = []
    if status == "counterexample":
        states(path["states"])
        if path["rejected"] is not None or len(path["states"]) != len(ids)+1:
            raise ValueError("候选不能从初态回放")
        events = [labels[i] for i in ids]
        info["candidate"] = dict(events=events, states=path["states"])
        save(directory/"candidate.json", info["candidate"])
        # 单独的 Lean 进程重新归约输入。只有搜索产生的自然数进入定理，外部标签仅作为数据。
        proof = ("theorem violationFound : ¬ InvariantSearch.Safe Subject.model :=\n"
                 f"  InvariantSearch.refute (ids := {json.dumps(ids)}) (by decide)\n"
                 "#print axioms violationFound\n")
        certify(options, directory, cmd, code, proof, "violationFound", info)
    if options.prove_bound and status != "inconclusive":
        bound = options.depth if status == "bounded_clear" else len(ids)-1
        if bound >= 0:
            proof = (f"theorem smallerSafe : InvariantSearch.Bounded Subject.model {bound} :=\n"
                     "  InvariantSearch.bounded (by decide)\n#print axioms smallerSafe\n")
            certify(options, directory, cmd, code, proof, "smallerSafe", info)
            info["proven_depth"] = bound
    if options.model.read_bytes() != subject or (HERE/"InvariantSearch.lean").read_bytes() != kernel:
        raise ValueError("检查期间模型内容发生变化")
    if choices and (HERE/"Alternatives.lean").read_bytes() != extra:
        raise ValueError("检查期间多分支模块发生变化")
    if status == "inconclusive" or any(d["status"] == "inconclusive" for d in info["differences"]):
        return 2
    return int(status == "counterexample" or bool(info["differences"]))


def certify(options, directory, cmd, code, proof, name, info):
    path = directory/(name+".lean")
    path.write_bytes((code+"\n"+proof).encode("utf-8"))
    output = invoke(options, directory, name, cmd+[str(path)])
    axioms, _ = check_log(output, {name}, False)
    save(directory/(name+"-axioms.json"), axioms)
    info["proofs"].append(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="受信任的 Subject 模型片段")
    parser.add_argument("--lean", default="lean", help="本机 Lean 4 可执行文件")
    parser.add_argument("--actual", type=Path, help="从真实实现独立采集的操作 JSON")
    parser.add_argument("--choices", type=Path, help="可见事件到内部动作列表的 JSON 映射，和 --actual 配合")
    parser.add_argument("--require-theorem", action="append", default=[], metavar="NAME",
                        help="要求出现对应的 #print axioms 完整名称，可重复。仅做输出核对")
    parser.add_argument("--out", type=Path, required=True, help="用于存放各轮独立证据的目录")
    parser.add_argument("--depth", type=int, default=8)
    parser.add_argument("--states", type=int, default=10000)
    parser.add_argument("--attempts", type=int, default=100000)
    parser.add_argument("--timeout", type=int, default=120, help="每个 Lean 进程的最长等待秒数")
    parser.add_argument("--prove-bound", action="store_true", help="让内核检查更短层无反例或完整深度内安全，适合小模型")
    opts = parser.parse_args()
    if min(opts.depth, opts.states, opts.attempts, opts.timeout) < 1:
        parser.error("搜索预算及超时必须为正")
    opts.out.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="check-", dir=opts.out))
    info = {"native": "需另行在真实实现复现，模型不能代替实际证据"}
    try:
        status = execute(opts, directory, info)
    except (ValueError, TypeError, KeyError, IndexError, OSError, RecursionError, subprocess.SubprocessError) as exc:
        info["error"] = str(exc)
        status = 2
    info["exit"] = status
    save(directory/"result.json", info)
    print(json.dumps(dict(directory=str(directory), **info), ensure_ascii=True))
    return status


if __name__ == "__main__":
    sys.exit(main())
