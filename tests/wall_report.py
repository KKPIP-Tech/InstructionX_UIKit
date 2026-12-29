# -*- coding: utf-8 -*-
"""交叉核对 run_test_wall 的 JSON 与独立脚本日志。只读，保留每个主题的独立结果。"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys


_END = re.compile(r"END (.+) exit=(-?\d+) seconds=(\d+\.\d+)")
_RAN = re.compile(r"^Ran (\d+) tests? in [^\n]+$", re.M)
_SUMMARY = re.compile(r"^(OK|FAILED)(?: \(([^)\n]+)\))?$", re.M)
_EXCEPTIONS = re.compile(
    r"(?m)^(?:Exception in thread |Exception ignored in:|Error calling Python override of |"
    r"Traceback \(most recent call last\):|\s*\[失败\]|Windows fatal exception:|Fatal Python error:)"
)


def read_text(path):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def collect_logs(rows, log):
    """允许进程交错启动。运行器收齐子进程输出后，才连续写出该块和结束行。"""
    active, done, timed_out = set(), {}, set()
    current, body = None, []
    for line in log.splitlines():
        if line.startswith(("START ", "OUTPUT ")):
            action, name = line.split(" ", 1)
            if current or name not in rows or name in done:
                raise ValueError(f"日志块错位或重复 {line}")
            if action == "START":
                if name in active:
                    raise ValueError(f"重复启动 {name}")
                active.add(name)
            elif name not in active:
                raise ValueError(f"输出缺少启动记录 {name}")
            else:
                current = name
        elif line.startswith("TIMEOUT "):
            name = line.removeprefix("TIMEOUT ").rsplit(" after ", 1)[0]
            if name not in active or name in timed_out or current not in (None, name):
                raise ValueError(f"超时记录不匹配 {name}")
            timed_out.add(name)
        elif match := _END.fullmatch(line):
            name, code, seconds = match.groups()
            if name not in active or current not in (None, name):
                raise ValueError(f"结束记录不匹配 {name}")
            row = rows[name]
            if row["returncode"] != int(code) or f'{row["duration_seconds"]:.3f}' != seconds:
                raise ValueError(f"退出码或耗时与记录不符 {name}")
            if row["timed_out"] != (name in timed_out) or row["timed_out"] and int(code) != 124:
                raise ValueError(f"超时标记与状态不符 {name}")
            active.remove(name)
            done[name] = "\n".join(body)
            current, body = None, []
        elif current:
            body.append(line)
    missing = rows.keys() - done.keys()
    if missing:
        raise ValueError(f"缺少 {len(missing)} 份结束记录，例如 {min(missing)}")
    return done


def audit(payload, log):
    if not isinstance(payload["results"], list):
        raise ValueError("结果列表无效")
    rows = {r["name"]: r for r in payload["results"]}
    if not rows or len(rows) != len(payload["results"]) or len(rows) != payload["total"]:
        raise ValueError("空报告、重复名称或总数不符")
    logs = collect_logs(rows, log)
    failures, skipped, notices, issues = [], {}, {}, {}
    unit = Counter()
    for name, row in rows.items():
        body = logs[name]
        if row["returncode"]:
            failures.append(name)
        if reason := row["skip_reason"]:
            if row["returncode"] or "[跳过] " + reason not in body:
                raise ValueError(f"跳过记录与输出不符 {name}")
            skipped[name] = reason
        if not row["returncode"] and _EXCEPTIONS.search(body):
            issues[name] = "退出码为零但日志包含异常或失败标记"
        markers = re.findall(r"(?m)^[ \t]*\[跳过\] (.+)$", body)
        if markers and not row["skip_reason"]:
            notices[name] = {"partial": markers}
        runs = _RAN.findall(body)
        if not runs:
            continue
        summaries = _SUMMARY.findall(body)
        if len(runs) != len(summaries):
            issues[name] = "unittest 运行数与结论数不符"
            continue
        for number, (status, summary) in zip(runs, summaries, strict=True):
            counts = {key.strip(): int(value) for key, value in re.findall(r"([\w ]+?)=(\d+)", summary)}
            if not int(number) or sum(counts.values()) > int(number):
                issues[name] = "unittest 未执行用例或计数不一致"
            if not row["returncode"] and (status != "OK" or counts.keys() - {"skipped", "expected failures"}):
                issues[name] = "退出码为零但 unittest 未通过"
            unit["ran"] += int(number)
            for kind, count in counts.items():
                unit[kind] += count
                info = notices.setdefault(name, {})
                info[kind] = info.get(kind, 0) + count
    if (len(failures), len(skipped), len(rows) - len(failures) - len(skipped)) != (
        payload["failed"], payload["skipped"], payload["passed"]
    ):
        raise ValueError("逐项状态与统计不符")
    return dict(total=len(rows), failed=failures, skipped=skipped, unittest=dict(unit),
                notices=notices, issues=issues)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path, help="测试墙 --json 的标准输出")
    parser.add_argument("log", type=Path, help="同一轮的标准错误日志")
    parser.add_argument("--strict", action="store_true", help="有跳过或已知失败时也返回非零")
    parser.add_argument("--json", action="store_true", help="输出分项 JSON")
    args = parser.parse_args(argv)
    try:
        report = audit(json.loads(read_text(args.summary)), read_text(args.log))
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        print(f"无法核对测试证据，{exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"任务 {report['total']}，失败 {len(report['failed'])}，整项跳过 {len(report['skipped'])}")
        print("仅统计明确报告的 unittest 用例", report["unittest"])
        for name in report["failed"]:
            print("[失败]", name)
        for key, label in (("issues", "核查"), ("skipped", "跳过"), ("notices", "分项")):
            for name, details in report[key].items():
                print(f"[{label}]", name, details)
    return int(bool(report["failed"] or report["issues"] or
                    (args.strict and (report["skipped"] or report["notices"]))))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
