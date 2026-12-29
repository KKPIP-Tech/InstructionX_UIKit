# -*- coding: utf-8 -*-
"""在全新临时目录分别检查正常模型、单处语义变更、目标定理和独立的具体反例。"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.formal.obligations import LAWS
from tests.formal.protocol import VERSION, audit_laws
from tests.run_lean import executable, invoke, revision, write


# 原文、单次替换、应被拦截的定理、仅变更后成立的观察、用户影响。
CONTROLS = {
    "History": ("min s.cap (s.past + 1), 0⟩", "min s.cap (s.past + 1), s.future⟩",
               "append_discards_future", "(step ⟨3,1,1⟩ .append).future ≠ 0", "撤销后另写未清空重做"),
    "Feed": ("f.epoch != 0 && f.epoch == s.epoch", "f.epoch != 0 && f.epoch ≤ s.epoch",
            "stale_unchanged", "accept ⟨false,false⟩ ⟨2,false,none,none⟩ ⟨1,7⟩ = true", "旧世代回执被接纳"),
    "Hold": ("if d ≠ owner then s", "if d ≠ owner then finish p s",
            "foreign_release", "(step ⟨false,0,800⟩ {phase := .held 1 0 0, starts := 1} (.release 2 10)).confirmed = 1", "非当前按键抬起触发确认"),
    "Chart": (":= ceilDiv (c * n) m", ":= (c * n) / m",
             "column_iff", "cut 3 2 1 = 1 ∧ column 3 2 1 = 0", "像素分桶向下取整"),
    "Buffer": ("⟨[],s.total,s.lost,s.removed + s.newest.length⟩", "⟨[],s.total,s.lost,s.removed⟩",
              "valid_clear", "(clear (write 3 empty [7])).removed = 0", "主动清空漏记一个元素"),
    "Store": ("put (put s dst (s src)) src 0", "put (put s dst (s src)) src 1",
             "consumed", "publish (fun _ => 7) 3 1 3 ≠ 0", "替换后残留源文件"),
    "Layout": ("| .integer n => some n\n  | _ => none", "| .integer n => some n\n  | .flag true => some 1\n  | _ => none",
              "only_integer", "strict (.flag true) = some 1", "版本字段接纳布尔值"),
    "Binding": ("then ⟨false,false,true⟩", "then ⟨true,false,true⟩",
               "semantic_conflict", "(bind Key.chord ⟨1,1⟩ ⟨2,1⟩ true true).a = true", "冲突仍绑定一个命令"),
    "Editor": (":= min budget total", ":= min (budget-1) total",
              "exact_until", "shown 3 3 = 2", "上限以内少统计一个命中"),
    "Graph": ("∧ e.src ∉ ns ∧ e.dst ∉ ns,", "∧ e.src ∉ ns,",
             "exact_edges", "(erase ⟨[1,2],[⟨0,1,2⟩],[]⟩ [2] []).edges.length = 1", "删除终点遗留悬空边"),
    "Time": ("decide (s ≤ t ∧ t < e)", "decide (s ≤ t ∧ t ≤ e)",
            "excluded_end", "inside 0 1 1 = true", "半开区间错误接纳末端"),
    "Transport": ("if old.serial < k then ⟨k,n⟩", "if old.serial ≤ k then ⟨k,n⟩",
                 "repeat_ignored", "(patch ⟨8,1⟩ 8 (some 3)).value = 3", "重复序号覆盖已确认值"),
    "Spatial": (":= index % capacity", ":= index % capacity + 1",
               "paging", "offset 65536 65536 = 1", "恰好翻页时偏移一行"),
}


def compile_copy(lean, folder, name, data):
    path = folder / (name+".lean")
    path.write_bytes(data.encode("utf-8"))
    completed = subprocess.run([lean, "-j1", "-DwarningAsError=true", path], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240)
    path.with_suffix(".log").write_bytes(completed.stdout)
    path.with_suffix(".exit").write_text(str(completed.returncode)+"\n", encoding="ascii")
    return completed.returncode, completed.stdout.decode("utf-8")


def must_fail(body, theorem, log, code):
    """只认指定定理范围内的失败。失败日志中的占位是 Lean 的错误恢复，不接受为证明。"""
    match = re.search(r"(?m)^theorem " + re.escape(theorem.split(".")[-1]) + r"\b", body)
    if not match or code != 1:
        raise AssertionError("没有正常拒绝目标定理")
    start = body.count("\n", 0, match.start()) + 1
    end = start + body[match.start():].split("\n\n", 1)[0].count("\n")
    lines = [int(n) for n in re.findall(r"\.lean:(\d+):\d+: error", log)]
    if not any(start <= n <= end for n in lines):
        raise AssertionError("失败发生在目标定理以外")
    if not any(f"'{theorem}' " in row and "sorryAx" in row for row in log.splitlines()):
        raise AssertionError("缺少目标定理未能建立的记录")
    if any(w in log.lower() for w in ("unexpected token", "unknown identifier", "unknownidentifier",
                                       "unknown constant", "heartbeat", "maximum recursion",
                                       "out of memory", "timeout")):
        raise AssertionError("语法、工具或资源错误不能当作有效对照")


def check_case(lean, directory, name):
    before, after, law, bad, meaning = CONTROLS[name]
    path = ROOT / "tests" / "formal" / (name+".lean")
    raw = path.read_bytes()
    body = raw.decode("utf-8").replace("\r\n", "\n")
    if body.count(before) != 1:
        raise ValueError(f"{name} 无法唯一定位操作，须重新核对对照")
    folder = directory / name
    folder.mkdir()
    prefix = "IX"+name+"."
    theorem = prefix+law
    laws = [prefix+n for n in LAWS[name].split()]
    if theorem not in laws:
        raise ValueError(f"未知目标定理 {theorem}")

    # 同一输入必须在原模型与变体间产生不同结果，两个方向都须经内核确认。
    end = "end IX" + name
    if not body.rstrip().endswith(end):
        raise ValueError("无法定位命名空间结尾")
    normal = (body.rstrip().removesuffix(end) + f"\ntheorem baseline : ¬ ({bad}) := by decide\n"
              f"#print axioms baseline\n{end}\n")
    status, log = compile_copy(lean, folder, "Control", normal)
    if status:
        raise AssertionError("原定理或原模型对照未能建立")
    original = audit_laws([*laws, prefix+"baseline"], log)
    changed = body.replace(before, after)
    status, log = compile_copy(lean, folder, "Mutant", changed)
    must_fail(changed, theorem, log, status)

    # 失败的定理不能作为反证。重新抽出变更后的定义，独立编译反例。
    definitions = changed.split("\ntheorem ", 1)[0]
    if name == "Time":
        definitions += "\n" + next(s for s in changed.splitlines() if s.startswith("def inside "))
    text = definitions + f"\ntheorem broken : {bad} := by decide\n#print axioms broken\n{end}\n"
    status, log = compile_copy(lean, folder, "Witness", text)
    if status:
        raise AssertionError("具体反例未能另行建立")
    witness = audit_laws([prefix+"broken"], log)
    write(folder / "axioms.json", {**original, **witness})
    if path.read_bytes() != raw:
        raise ValueError("检查过程中模型被修改")
    return dict(changed=meaning, law=theorem, observed=bad, declared=len(laws),
                sha256=sha256(raw).hexdigest())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=CONTROLS)
    parser.add_argument("--lean", help="本机 Lean 4 可执行文件")
    parser.add_argument("--jobs", "-j", type=int, default=os.process_cpu_count() or 1,
                        help="并发模型数，默认按可用逻辑核心数，最多每个模型一个进程")
    args = parser.parse_args(argv)
    if not __debug__:
        parser.error("请启用 Python 断言")
    if args.jobs < 1 or set(CONTROLS) != LAWS.keys():
        parser.error("模型清单不一致或并行数非法")
    base = ROOT / "temp" / "lean-runs"
    base.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix="controls-", dir=base))
    print("证据目录", out, flush=True)
    selected = [args.model] if args.model else list(CONTROLS)
    workers = min(args.jobs, len(selected))
    report = dict(revision=revision(ROOT), models={}, errors={}, jobs=workers)
    try:
        lean = executable(args.lean)
        report["lean"] = invoke(lean, ["--version"], out/"version.log", timeout=20).strip()
        if not report["lean"].startswith(f"Lean (version {VERSION},"):
            raise ValueError(f"需要 Lean {VERSION}")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            tasks = {pool.submit(check_case, lean, out, k): k for k in selected}
            for job in as_completed(tasks):
                name = tasks[job]
                try:
                    result = report["models"][name] = job.result()
                    print(name, result["changed"], result["law"], flush=True)
                except Exception as exc:
                    report["errors"][name] = f"{type(exc).__name__} {exc}"
                    print(f"[核查] {name} {exc}", file=sys.stderr)
                write(out/"summary.json", report)
        if report["revision"] != revision(ROOT):
            raise ValueError("版本或工作区状态发生变化")
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        report["errors"]["environment"] = str(exc)
        print(f"[配置] {exc}", file=sys.stderr)
    report["exit"] = 2 if report["errors"] or not report["models"] else 0
    write(out/"summary.json", report)
    return report["exit"]


if __name__ == "__main__":
    raise SystemExit(main())
