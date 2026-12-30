# -*- coding: utf-8 -*-
"""交叉核对 run_test_wall 的 JSON 与独立脚本日志。只读，保留每个主题的独立结果。"""

import argparse
from collections import Counter
import json
from math import isfinite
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


def collect_logs(rows, log, *, jobs=None, exclusive=frozenset()):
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
                if jobs is not None and len(active) >= jobs:
                    raise ValueError(f"任务超过声明的并发上限 {name}")
                if active and (name in exclusive or not active.isdisjoint(exclusive)):
                    raise ValueError(f"独占任务与其他脚本重叠 {name}")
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


def expected_names(root, pattern):
    """从检出的测试脚本独立重建预期清单，按约定拆开逐页亮暗对照。"""
    names = set()
    for path in (root / "tests").glob(pattern):
        if path.is_file():
            name = path.relative_to(root).as_posix()
            if name == "tests/test_visual_compat.py":
                names.update(f"{name}[{mode}-{part}/3]" for mode in ("light", "dark") for part in (1, 2, 3))
            else:
                names.add(name)
    if not names:
        raise ValueError(f"没有匹配的测试脚本 {pattern}")
    return names


def validate_schedule(payload, rows, log):
    fields = ("total", "failed", "skipped", "passed", "jobs")
    if any(type(payload[field]) is not int or payload[field] < 0 for field in fields):
        raise ValueError("调度统计须为非负整数")
    if not 1 <= payload["jobs"] <= len(rows):
        raise ValueError("并行数与任务数不符")
    elapsed = payload["elapsed_seconds"]
    if type(elapsed) not in (int, float) or not isfinite(elapsed) or elapsed < 0:
        raise ValueError("调度总耗时无效")
    for name, row in rows.items():
        duration, reason = row["duration_seconds"], row["skip_reason"]
        if (not isinstance(name, str) or not name.strip()
                or type(row["returncode"]) is not int or type(row["timed_out"]) is not bool
                or type(duration) not in (int, float) or not isfinite(duration) or duration < 0
                or reason is not None and (not isinstance(reason, str) or not reason.strip())):
            raise ValueError(f"任务元数据无效 {name}")
    planned = [line for line in log.splitlines() if line.startswith("[调度] ")]
    if planned != [f"[调度] {payload['jobs']} 路并行，共 {len(rows)} 项"]:
        raise ValueError("调度清单与已完成任务不符，请检查是否提前终止")


def visual_coverage(rows, logs):
    """只用本轮各脚本的实际执行日志重建覆盖，拒绝旧截图、错组和空清单。"""
    parts = [n for n in rows if n.startswith("tests/test_visual_compat.py[") and "/" in n.split("[")[-1]]
    if not parts or any(rows[name]["returncode"] for name in parts):
        return {}
    catalog = None
    coverage = {}
    for mode in ("light", "dark"):
        all_pages = []
        for index in (1, 2, 3):
            name = f"tests/test_visual_compat.py[{mode}-{index}/3]"
            if name not in parts:
                raise ValueError(f"缺少逐页对照分组 {name}")
            lines = [s for s in logs[name].splitlines() if s.startswith("[逐页对照] ")]
            if len(lines) != 1:
                raise ValueError(f"缺少逐页对照结果或结果重复 {name}")
            part = json.loads(lines[0].split(" ", 1)[1])
            if (not isinstance(part, dict) or part.get("settle_ms") != 300
                    or not isinstance(part.get("catalog"), list) or not part.get("pages")):
                raise ValueError(f"逐页对照条件错误或执行列表为空 {name}")
            if catalog is None:
                catalog = part["catalog"]
                if (not all(isinstance(p, str) and p.strip() for p in catalog)
                        or len(set(catalog)) != len(catalog)):
                    raise ValueError("逐页对照目录含空名称或重复项")
            expected = [{"mode": mode, "page": p} for n, p in enumerate(catalog) if n % 3 == index-1]
            if part["catalog"] != catalog or part["pages"] != expected:
                raise ValueError(f"逐页对照目录、主题或组内页面不符 {name}")
            all_pages.extend(p["page"] for p in part["pages"])
        if Counter(all_pages) != Counter(catalog):
            raise ValueError(f"逐页对照漏页或重复 {mode}")
        coverage[mode] = list(catalog)
    if len(parts) != 6:
        raise ValueError("逐页对照分组数量异常")
    return coverage


def audit(payload, log, *, expected=None):
    if not isinstance(payload, dict) or not isinstance(payload["results"], list):
        raise ValueError("结果列表无效")
    rows = {r["name"]: r for r in payload["results"]}
    if not rows or len(rows) != len(payload["results"]) or len(rows) != payload["total"]:
        raise ValueError("空报告、重复名称或总数不符")
    validate_schedule(payload, rows, log)
    if expected is not None and rows.keys() != expected:
        missing = sorted(expected - rows.keys())
        extra = sorted(rows.keys() - expected)
        raise ValueError(f"执行范围不符，缺少 {len(missing)} 项 {missing[:3]}，多出 {len(extra)} 项 {extra[:3]}")
    solo = payload.get("exclusive", [])
    if (not isinstance(solo, list) or not all(isinstance(s, str) and s for s in solo)
            or len(set(solo)) != len(solo)):
        raise ValueError("独占清单必须由不重复的脚本文件名组成")
    sources = {name: re.sub(r"\[(?:light|dark)-[123]/3\]$", "", name.removeprefix("tests/"))
               for name in rows}
    if set(solo) - set(sources.values()):
        raise ValueError("独占清单含未执行的脚本")
    isolated = {name for name in rows if sources[name] in solo}
    logs = collect_logs(rows, log, jobs=payload["jobs"], exclusive=isolated)
    report = inspect_outputs(rows, logs)
    if isolated:
        report["exclusive"] = solo
    if coverage := visual_coverage(rows, logs):
        report["visual_pages"] = coverage
    failed, skipped = len(report["failed"]), len(report["skipped"])
    if (failed, skipped, len(rows) - failed - skipped) != (
        payload["failed"], payload["skipped"], payload["passed"]
    ):
        raise ValueError("逐项状态与统计不符")
    return report


def inspect_outputs(rows, logs):
    """按进程核对原始输出。离屏调度与逐个实窗补测共用同一判据。"""
    if not rows or rows.keys() != logs.keys():
        raise ValueError("逐项输出为空或不完整")
    failures, skipped, notices, issues = [], {}, {}, {}
    unit = Counter()
    for name, row in rows.items():
        body = logs[name]
        if row["returncode"]:
            failures.append(name)
        elif not body.strip():
            notices[name] = {"silent": True}
        if reason := row["skip_reason"]:
            if row["returncode"] or not any(line.strip() == "[跳过] " + reason for line in body.splitlines()):
                raise ValueError(f"跳过记录与输出不符 {name}")
            skipped[name] = reason
        if not row["returncode"] and _EXCEPTIONS.search(body):
            issues[name] = "退出码为零但日志包含异常或失败标记"
        markers = re.findall(r"(?m)^[ \t]*\[跳过\] (.+)$", body)
        if markers and not row["skip_reason"]:
            notices[name] = {"partial": markers}
        unchecked = re.findall(r"(?m)^[ \t]*\[未验证\] (.+)$", body)
        if unchecked:
            notices.setdefault(name, {})["unverified"] = unchecked
        runs = _RAN.findall(body)
        summaries = _SUMMARY.findall(body)
        if not runs and not summaries:
            if not row["returncode"] and re.search(r"(?m)^(?:FAIL|FAILED|ERROR)(?::|\b)", body):
                issues[name] = "退出码为零但含失败记录"
            continue
        if len(runs) != len(summaries):
            issues[name] = "unittest 运行数与结论数不符"
            continue
        for number, (status, summary) in zip(runs, summaries, strict=True):
            parts = summary.split(", ") if summary else []
            counts = {}
            for part in parts:
                kind, sep, amount = part.partition("=")
                if not sep or not amount.isdecimal() or kind in counts:
                    issues[name] = "unittest 分类计数不完整或重复"
                    break
                counts[kind] = int(amount)
            if not int(number):
                issues[name] = "unittest 未执行用例"
            # 一个测试方法可产生多个 subTest 失败或跳过，不能拿分项之和限制方法数。
            if not row["returncode"] and (status != "OK" or counts.keys() - {"skipped", "expected failures"}):
                issues[name] = "退出码为零但 unittest 未通过"
            unit["ran"] += int(number)
            for kind, count in counts.items():
                unit[kind] += count
                info = notices.setdefault(name, {})
                info[kind] = info.get(kind, 0) + count
    return dict(total=len(rows), failed=failures, skipped=skipped, unittest=dict(unit),
                notices=notices, issues=issues)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path, help="测试墙 --json 的标准输出")
    parser.add_argument("log", type=Path, help="同一轮的标准错误日志")
    parser.add_argument("--expect-pattern", help="根据当前 tests 目录核对执行范围，例如 test_*.py")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="使用 --expect-pattern 时对应的项目根目录")
    parser.add_argument("--strict", action="store_true", help="有跳过、静默、未验证或已知失败时也返回非零")
    parser.add_argument("--json", action="store_true", help="输出分项 JSON")
    args = parser.parse_args(argv)
    try:
        expected = expected_names(args.root, args.expect_pattern) if args.expect_pattern is not None else None
        report = audit(json.loads(read_text(args.summary)), read_text(args.log), expected=expected)
    except (OSError, KeyError, ValueError, TypeError, OverflowError, NotImplementedError) as exc:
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
