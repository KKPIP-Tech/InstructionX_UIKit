# -*- coding: utf-8 -*-
"""从已关闭的测量生成图表逐轮台账。支持中断重跑和同版本的分批采集。"""

import argparse
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

from tests.perf.chart_ledger import (FIELDS, NS, legacy_rows, ms, proof_gaps,
                                     read, rows_for, timing_faults, write_rows)
from tests.perf.chart_trace import inspect_trace
from tests.perf.media_capture import lost_events
from tests.perf.run_chart_matrix import jobs

PERF = Path("temp/performance")
JOBS = {j.name:j for j in jobs()}
BUILD = ("source_sha","test_sha","build_id","patch_digest")


def signature(meta):
    return tuple(meta[k] for k in BUILD)


def entries(paths):
    """只消费已经写入索引的项目，缺轮与实际超限分别保留。"""
    build = None
    unique = set()
    for path in paths:
        meta = read(path/"plan.json")
        if not build:
            build = signature(meta)
        if signature(meta)!=build or meta["patch_digest"]:
            raise ValueError("矩阵的源码或测试提交不一致，或存在工作副本改动")
        requested = meta["jobs"]
        if len(set(requested))!=len(requested) or set(requested)-JOBS.keys():
            raise ValueError("采集计划包含重复或未知负载")
        with (path/"index.jsonl").open(encoding="utf8") as stream:
            for n,line in enumerate(stream):
                row = json.loads(line)
                if n>=len(requested) or row["job"]!=requested[n]:
                    raise ValueError(f"{path} 的索引与计划不一致")
                folder = row.get("folder")
                if folder:
                    resolved = (PERF/folder).resolve()
                    if (resolved.parent!=(PERF/meta["source_sha"]/"realtime").resolve()
                            or resolved in unique or not resolved.name.startswith("charts-")):
                        raise ValueError("重复或不属于本版本的原始目录")
                    unique.add(resolved)
                yield path,build,row


def scores(report):
    yield from report["displays"].items()
    for field,value in report.get("groups",{}).items():
        yield "window."+field,value


def check_round(job, report, collector):
    """对完整工作负载做独立结构检查。缩放测试的初始客户区和操作中的真实尺寸分别记录。"""
    clock,s = report["clock"],report["settings"]
    if clock["stop_ns"]-clock["start_ns"]<job.seconds*NS or clock["end_ns"]<clock["stop_ns"]:
        raise ValueError("测量窗口不完整")
    if s["profile"]!=job.profile or s["key"]!=job.key.split("_")[0]:
        raise ValueError("负载或模式不一致")
    if job.profile=="window" and s.get("operation")!=job.key[4:].replace("_","-"):
        raise ValueError("窗口操作不符")
    expected = {"A01":2,"A02":2,"A03":2,"C02":16,"C03":16,"L01":3}.get(s["key"],1)
    names = report["devices"]
    fields = {"view":{"view"},"both":{"data","view"}}.get(job.profile,{"data"})
    if len(names)!=expected or set(report["displays"])!={n+"."+f for n in names for f in fields}:
        raise ValueError("单图或指标遗漏")
    if set(report.get("groups",{}))!=(fields if expected>1 else set()):
        raise ValueError("整窗指标遗漏")
    if expected==1 and next(iter(names.values()))["target_pixels"]!=[3840,2160]:
        raise ValueError("单图不满足满幅")
    gaps = proof_gaps(report)
    if lost_events(collector["before"],collector["after"],clock)!=0:
        gaps.append("采集服务丢失计数不可用或有丢失")
    if not gaps:
        for _,v in scores(report):
            span = clock["stop_ns"]-clock["start_ns"]
            if abs(v["unique"]*NS/span-v["fps"])>1e-8:
                raise ValueError("实显帧率与版本数不符")
    return gaps


def extremes(report):
    """多视口/多指标不取均值。各项最差值可能来自不同视口。"""
    items = list(scores(report))
    key,low = min(items,key=lambda pair:pair[1]["fps"])
    result = dict(slowest=key,min_fps=low["fps"])
    for name,group,stat in (("p95","display_interval_ns","p95"),("p99","display_interval_ns","p99"),
                            ("maximum","display_interval_ns","maximum"),
                            ("arrival_p95","arrival_ns","p95"),("arrival_p99","arrival_ns","p99")):
        values = [(v[group][stat],k) for k,v in items if v[group][stat] is not None]
        if values:
            val,target = max(values)
            result[name+"_ms"] = ms(val)
            result[name+"_target"] = target
    missing = [v["source"]["missing"] for k,v in items if v.get("source")]
    result.update(missing_max=max(missing,default=None),stale_max=max(x["stale"] for k,x in items),
                  mixed_max=max((v["mixed"] for v in report.get("groups",{}).values()),default=None))
    return result


def detail(folder, env, job, collector, deep):
    report = read(folder/"report.json")
    gaps = check_round(job,report,collector)
    count = len(report["displays"])+len(report.get("groups",{}))
    stage = {}
    stats = {}
    ages = {}
    if deep and not gaps:
        stats,stage,ages = inspect_trace(folder,report)
    summaries = list(rows_for(folder,env,report,complete=True,ages=ages))
    if not gaps:
        for row in summaries:
            plot = stats.get(row["target_id"],{}).get("plot_px")
            if plot:
                row["plot_px"] = plot
                row["notes"] = row["notes"].replace("未采集绘图区物理尺寸 / ","")
    else:
        for row in summaries:
            row["status"] = "unverified"
            row["external_presentation_verified"] = False
            for key in FIELDS[FIELDS.index("fresh_display_count"):FIELDS.index("long_tasks_ge_100ms")]:
                row[key] = None
            for key in FIELDS[FIELDS.index("capture_p50_ms"):FIELDS.index("first_interactive_ms")]:
                row[key] = None
            row["notes"] = " / ".join([*gaps,row["notes"]])[:550]
    base = dict(job=job.name,run_id=folder.parent.name,round=folder.name[:2],evidence_dir=folder.as_posix())
    if gaps:
        result = dict(base,verified=False,sampled=report["sampled"],long_tasks=report["long_tasks"],
                      error=" / ".join(gaps))
        return result,summaries,[]
    flags = set()
    for k,v in scores(report):
        flags.update(timing_faults(v,job.profile))
    if report["long_tasks"]:
        flags.add("长事件")
    if report["faults"] and not flags:
        flags.add("原校验")
    if stage.get("geometry_valid") is False or stage.get("positions_valid") is False:
        flags.add("几何")
    result = dict(base,verified=True,targets=len(report["devices"]),measurements=count,sampled=report["sampled"],
                  merged=report["settings"].get("merged"),dropped=report.get("dropped"),
                  long_tasks=report["long_tasks"],faults=" / ".join(sorted(flags)),
                  original_faults=len(report["faults"]),**extremes(report),**stage)
    devices = [dict(base,target=k,**v) for k,v in stats.items()]
    return result,summaries,devices


def analyze(path, build, index, deep=False):
    """当前分组不完整或进程异常时，禁止把已收集的一部分当作完整的五轮。"""
    job = JOBS[index["job"]]
    result = dict(matrix=path.name,job=job.name,run_id="",verified=0,rounds=0,timing_ok=None,
                  error=index.get("error",""),elapsed=index.get("elapsed"),exit_code=index.get("exit_code"))
    if index.get("error") or index.get("exit_code")!=0 or not index.get("folder"):
        result["error"] = index.get("error") or "采集进程异常"
        return result,[],[],[]
    folder = PERF/index["folder"]
    result["run_id"] = folder.name
    env,collector = read(folder/"environment.json"),read(folder/"collector.json")
    if signature(env)!=build or env["pyside"]!="6.12.0":
        raise ValueError("采集版本不一致")
    if env["command"][1:]!=job.arguments():
        raise ValueError("运行命令或参数与工况不一致")
    cases,rows,devices = [],[],[]
    for n in range(1,6):
        d = folder/f"{n:02}-{job.key}"
        sample,records,stats = detail(d,env,job,collector,deep)
        cases.append(sample)
        rows.extend(records)
        devices.extend(stats)
    valid = [x for x in cases if x["verified"]]
    issues = [v["error"] for v in cases if not v["verified"]]
    if len(valid)!=index["external"]:
        issues.append("采集器记录的有效轮数与复核不一致")
    result.update(verified=len(valid),rounds=len(cases),error=" / ".join(dict.fromkeys(issues)),
                  long_tasks=sum(x["long_tasks"] for x in cases))
    if valid:
        low = min(valid,key=lambda x:x["min_fps"])
        result.update(worst_round=low["round"],slowest=low["slowest"],
                      failed=sum(bool(x["faults"]) for x in valid),min_fps=low["min_fps"],
                      faults=" / ".join(sorted({v for x in valid for v in x["faults"].split(" / ") if v})))
        for k in ("p95_ms","p99_ms","maximum_ms","arrival_p95_ms","arrival_p99_ms","missing_max",
                  "stale_max","mixed_max","working_set_mib","shared_bytes_mib","dedicated_bytes_mib"):
            result[k] = max((x[k] for x in valid if x.get(k) is not None),default=None)
        if not issues and len(valid)==5:
            result["timing_ok"] = not result["failed"]
            result["latency_ok"] = all("延迟" not in v["faults"] for v in valid)
            result["pacing_ok"] = all(not (set(v["faults"].split(" / ")) &
                {"帧率","p95","p99","maximum","长事件","遗漏"}) for v in valid)
        if result["failed"]!=index.get("failed") and len(valid)==5:
            result["error"] += " 复核与原脚本超限结论不一致"
            result["timing_ok"] = None
    return result,cases,rows,devices


def gather(paths, deep=False):
    jobs_out,rounds,rows,stats = [],[],[],[]
    for path,build,index in entries(paths):
        try:
            group,samples,records,devices = analyze(path,build,index,deep)
        except (OSError,TypeError,ValueError,IndexError,KeyError) as exc:
            group = dict(job=index["job"],matrix=path.name,verified=0,rounds=0,
                         timing_ok=None,error=f"{type(exc).__name__} {exc}",
                         run_id=Path(index.get("folder","")).name)
            samples,records,devices = [],[],[]
        jobs_out.append(group)
        rounds.extend(samples)
        rows.extend(records)
        stats.extend(devices)
    return jobs_out,rounds,rows,stats


def add_supplement(rows, directories, legacy):
    """单独记录冷启动和小规模预演。绝不拿补测填矩阵的工况或轮数。"""
    existing = {r["run_id"] for r in rows}
    for path in directories:
        if path.name in existing:
            continue
        env = read(path/"environment.json")
        collector = read(path/"collector.json")
        reports = {f.parent:read(f) for f in sorted(path.glob("*/report.json"))}
        complete = set()
        if path.name.startswith("charts-cold-"):
            for key in ("B02","B04"):
                items = [r for d,r in reports.items() if d.name.endswith("-"+key)]
                if len(items)>=5 and all(not proof_gaps(r) and r["proof"]["valid"] and r["proof"]["ink"]
                                          and r.get("first_interactive_ns")
                                          and lost_events(collector["before"],collector["after"],r["clock"])==0
                                          for r in items):
                    complete.add(key)
        for d,r in reports.items():
            rows.extend(rows_for(d,env,r,complete=d.name.split("-",1)[1] in complete))
        existing.add(path.name)
    for path in legacy:
        rows.extend(legacy_rows(path))


def table(path, records):
    fields = list(dict.fromkeys(k for row in records for k in row))
    if fields:
        write_rows(path,records,fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrices",type=Path,nargs="+",help="同一候选的 matrix-* 目录，可分批")
    parser.add_argument("--extra",type=Path,nargs="+",default=[],help="补测的 charts-* 目录")
    parser.add_argument("--legacy",type=Path,nargs="+",default=[],help="A01/B01/C01 原版报告文件")
    parser.add_argument("--output",type=Path,required=True,help="新目录，不覆盖已有文件")
    parser.add_argument("--deep",action="store_true",help="复核外部映射、年龄、传输和资源曲线")
    parser.add_argument("--enforce",action="store_true",help="缺工况、实显证据或时序未达标时返回非零")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("输出目录已存在")
    groups,rounds,rows,devices = gather(args.matrices,args.deep)
    add_supplement(rows,args.extra,args.legacy)
    args.output.mkdir(parents=True)
    write_rows(args.output/"per_run.csv",rows)
    table(args.output/"groups.csv",groups)
    table(args.output/"rounds.csv",rounds)
    table(args.output/"views.csv",devices)
    missing = sorted(set(JOBS)-{r["job"] for r in groups})
    audit = dict(runs=len(groups),rounds=len(rounds),observations=len(rows),missing=missing,
                 verified=sum(v["verified"] for v in groups),
                 timing_ok=sum(v["timing_ok"] is True for v in groups),
                 timing_failed=sum(v["timing_ok"] is False for v in groups),
                 incomplete=[v["job"] for v in groups if v["error"] or v["timing_ok"] is None],
                 command=sys.argv,note="仅统计取证与时序。完整验收还需核对数值、视觉、恢复和资源。")
    (args.output/"audit.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding="utf8")
    print(f"分组 {len(groups)}，实显确认 {audit['verified']} 轮，时序满足 {audit['timing_ok']} 组，"
          f"超限 {audit['timing_failed']} 组，未完成 {len(missing)} 组")
    if audit["incomplete"] or (args.enforce and missing):
        raise SystemExit(2)
    if args.enforce and audit["timing_failed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
