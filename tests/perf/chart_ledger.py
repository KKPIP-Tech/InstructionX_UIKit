# -*- coding: utf-8 -*-
"""只读转换图表测量证据，保留工作负载、窗口和视口各自的版本与时间口径。"""

from collections import Counter
import csv
import json

from demo.chart_lab.atlas.catalog import ENTRIES

FIELDS = """
run_id source_sha test_sha workload_id atlas_id series_id profile round target_id metric
platform gpu driver graphics_api backend quality resolution_px viewport_px plot_px refresh_hz
dpr physical_4k theme seed input_ref warmup_s start_ns end_ns duration_s input_hz qt_submit_hz
qt_fresh_hz fresh_display_count fresh_display_fps interval_p50_ms interval_p95_ms interval_p99_ms
max_interval_ms start_gap_ms end_gap_ms long_tasks_ge_100ms stale_draws dropped_frames merged_batches
rejected_batches lost_samples missed_batches capture_p50_ms capture_p95_ms capture_p99_ms receive_p50_ms
receive_p95_ms receive_p99_ms max_age_ms first_interactive_ms peak_ram_mib peak_vram_mib
external_presentation_verified correctness_ok evidence_dir status notes
""".split()

KEY = ("run_id", "workload_id", "profile", "round", "target_id", "metric")
NUMBERS = {entry.key:f"{entry.number:03}" for entry in ENTRIES}
UHD = [3840,2160]
NS = 1_000_000_000
PANELS = {"L01_surface":"surface3D line3D", "L01_plan":"scalarField line", "L01_profile":"line"}
OVERLAY = "fieldOverlay scalarField contour vectorField line"
KINDS = {
    "C03":"rangeArea rangeBar histogram waterfall", "D01":"line rangeArea markLine",
    "E02":"heatmap", "E03":"spectrogram", "G01":"priceVolume candlestick line rangeArea bar",
    "H04":"vectorField", "H05":"spectrogram", "I01":"scalarField", "I02":"scalarField",
    "I03":"vectorField", "I04":"vectorField", "I05":OVERLAY, "I06":OVERLAY,
    "L01":"surface3D line3D scalarField line"
}


def read(path):
    return json.loads(path.read_bytes())


def ms(ns):
    return round(ns/1_000_000,6) if ns is not None else None


def mib(value):
    return round(value/2**20,4) if value is not None else None


def size(pixels):
    return "x".join(f"{v:g}" for v in pixels) if pixels else ""


def identity(row):
    return tuple(row[name] for name in KEY)


def write_rows(path, rows, fields=FIELDS):
    """不允许后一次重复测量覆盖前一次记录。调用方另取目录。"""
    if fields == FIELDS:
        duplicates = [key for key,n in Counter(map(identity,rows)).items() if n>1]
        if duplicates:
            raise ValueError(f"重复的实测主键 {duplicates[:3]}")
    with path.open("x",encoding="utf-8-sig",newline="") as output:
        table = csv.DictWriter(output,fieldnames=fields)
        table.writeheader()
        table.writerows(rows)


def series(key, settings, target):
    per_target = settings.get("charts",{}).get(target,{})
    kinds = (per_target.get("kind") or settings.get("entry") or settings.get("kind")
             or settings.get("type") or PANELS.get(target) or KINDS.get(key,"line"))
    return dict(series_id=kinds, atlas_id=" ".join(NUMBERS[k] for k in kinds.split() if k in NUMBERS))


def driver(env,card):
    hw = env.get("hardware")
    cards = hw.get("graphics",[]) if isinstance(hw,dict) else []
    return next((g.get("DriverVersion") for g in cards if g.get("Name")==card),None)


def device_fields(env, devices, target, surface):
    group = target=="window"
    use = list(devices.values()) if group else [devices[target]]

    def values(name):
        return " / ".join(dict.fromkeys(v[name] for v in use if v.get(name)))

    drivers = dict.fromkeys(driver(env,v.get("device")) for v in use)
    return dict(gpu=values("device"),driver=" / ".join(d for d in drivers if d),
                graphics_api=values("api"),backend=values("backend"),
                viewport_px=size(surface if group else use[0].get("target_pixels")),
                plot_px="" if group else size(use[0].get("plot_pixels")))


def intervals(score):
    """最大年龄需包含上一帧还留在屏幕上的时间，不能直接取首次显示延迟最大值。"""
    interval = score["display_interval_ns"]
    result = dict(fresh_display_count=score["unique"],fresh_display_fps=score["fps"],
                  max_interval_ms=ms(interval["maximum"]),start_gap_ms=ms(score.get("head_ns")),
                  end_gap_ms=ms(score.get("tail_ns")),stale_draws=score.get("stale"),
                  missed_batches=(score.get("source") or {}).get("missing",score.get("missed")))
    for name, group in [("capture","capture_ns"),("receive","arrival_ns"),("interval","display_interval_ns")]:
        for q in ("p50","p95","p99"):
            result[f"{name}_{q}_ms"] = ms(score[group][q])
    return result


def timing_faults(score, profile):
    """帧率和时延分列。按纳秒原值判定，任何显示异常均不能由平均值抹平。"""
    issues = []
    audit = score.get("source") or {}
    if any(score.get(k) for k in ("reverse","stale","qt_reverse","mixed","invalid_group")):
        issues.append("版本")
    if audit and (audit["invalid"] or not audit["produced"]):
        issues.append("归属")
    if profile=="source":
        if audit.get("missing",score.get("missed")):
            issues.append("遗漏")
    elif profile!="demo":
        if score["fps"]<60:
            issues.append("帧率")
        for key,limit in (("p95",16_670_000),("p99",33_330_000),("maximum",99_999_999)):
            value = score["display_interval_ns"][key]
            if value is not None and value>limit:
                issues.append(key)
    arrival = score["arrival_ns"]
    durations = [arrival]
    if profile=="source" and audit:
        durations.append(audit["arrival_ns"])
    if any((v.get("p95") is not None and v["p95"]>50_000_000)
           or (v.get("p99") is not None and v["p99"]>100_000_000) for v in durations):
        issues.append("延迟")
    return issues


def proof_gaps(report):
    """采集与时序分开判定。缺少外部记录时不会把 0 FPS 当成观测到的显示。"""
    gaps = []
    if not report.get("external_verified") or report.get("issues") or report.get("lost")!=0:
        gaps.append("外部时序未确认")
    if "first_ns" in report:
        devices = {"cold":report["device"]}
        if report["device"].get("target_pixels")!=UHD:
            gaps.append("非物理满幅")
    else:
        devices = report["devices"]
        shots = report.get("shots",[])
        if len(shots)<2 or any(shot.get("physical")!=UHD for shot in shots):
            gaps.append("无法确认客户区")
        scores = [*report["displays"].values(),*report.get("groups",{}).values()]
        if not scores or any(not v["covered"] for v in scores):
            gaps.append("缺边界")
        if any(v["arrival_ns"]["samples"]!=v["unique"] for v in scores):
            gaps.append("缺延迟")
        if any(not v["unique"] for v in scores):
            gaps.append("无新内容证据")
        if len(devices)>1 and not report.get("groups"):
            gaps.append("缺整窗归属")
    if not devices or any(not v.get("device") or v.get("api") in (None,"","Null","Unknown")
                          or v.get("backend") not in ("Surface","canvas-widget")
                          or not v.get("target_pixels") for v in devices.values()):
        gaps.append("设备未确认")
    for v in devices.values():
        if v.get("expected") and v.get("target_pixels") and any(
                abs(a-b)>1 for a,b in zip(v["expected"],v["target_pixels"])):
            gaps.append("物理目标偏差")
    return gaps


def split_profile(key, settings, args):
    if "operation" in settings and key.startswith("A03_"):
        return "window/"+settings["operation"]
    label = settings.get("profile","first")
    if settings.get("queued_geometry") or "--queued" in args:
        label += "/queued"
    return label


def rows_for(folder, env, report, *, complete=False, ages=None):
    """每轮的整窗状态和分视口数据。complete 只用于同一运行的完整五轮。"""
    n, key = folder.name.split("-",1)
    settings, clock = report["settings"],report["clock"]
    workload = "A03" if key.startswith("A03_") else f"Demo/{key}" if settings.get("entry") else key
    args = env["command"]
    profile = split_profile(key,settings,args)
    gaps = proof_gaps(report)
    faults = report.get("faults",[])
    proof = bool(report.get("external_verified")) and not report.get("issues") and report.get("lost")==0
    notes = [*gaps,*report.get("issues",[]),*faults]
    if env.get("patch_digest"):
        notes.append("工作副本 "+env["patch_digest"][:12])
    start,stop = clock["start_ns"],clock["stop_ns"]
    span = (stop-start)/NS
    if span<=0:
        raise ValueError(f"{folder} 非正测量时长")
    base = dict(run_id=folder.parent.name,source_sha=env["source_sha"],test_sha=env["test_sha"],
                workload_id=workload,profile=profile,round=n,platform=env.get("os"),
                theme="dark" if "--dark" in args else "light",
                seed=settings.get("generator_seed",settings.get("seed")),
                input_ref=(folder/"report.json").as_posix()+"#settings",start_ns=start,end_ns=stop,
                duration_s=span,refresh_hz=env.get("refresh",report.get("hz")),
                dpr=env.get("dpr",report.get("dpr")),external_presentation_verified=proof,
                evidence_dir=folder.as_posix(),quality=settings.get("transfer","原始输入"))
    if "first_ns" in report:
        correct = bool(report["proof"]["valid"] and report["proof"]["ink"]>0)
        surface = report["device"].get("target_pixels")
        if not env.get("os"):
            notes.append("启动器未记录系统版本")
        status = "unverified" if gaps or not report.get("first_interactive_ns") else (
            "fail" if not correct else "pass" if complete and not env.get("patch_digest") else "unverified")
        yield dict(base,**series(key,settings,key),target_id=key,metric="first",
                   **device_fields(env,{key:report["device"]},key,surface),resolution_px=size(surface),
                   physical_4k=surface==UHD,first_interactive_ms=ms(report.get("first_interactive_ns")),
                   peak_ram_mib=mib(report.get("peak_working_set")),correctness_ok=correct,
                   status=status,notes=" / ".join(notes+["仅核对首帧、缺口、尖峰及拾取，未采集显存和绘图区尺寸"]))
        return
    surface = report["shots"][0]["physical"] if report.get("shots") else None
    peaks = report.get("peaks",{})
    minimum = 30 if workload=="A03" else 60
    if span<minimum:
        notes.insert(0,"短测")
    if not complete:
        notes.append("未纳入完整分组")
    if report.get("coverage_only"):
        notes.insert(0,"仅测时序，视觉、恢复及资源另列")
    if workload=="A03":
        notes.insert(0,"Qt 驱动窗口变化，FPS 为新图内容，窗口几何另核")
    if not all(d.get("plot_pixels") for d in report["devices"].values()):
        notes.insert(0,"未采集绘图区物理尺寸")
    if peaks.get("dedicated_bytes") is None:
        notes.insert(0,"未采集专用显存")
    base.update(resolution_px=size(surface),physical_4k=surface==UHD,
                warmup_s=(start-clock["origin_ns"])/NS,input_hz=report["sampled"]/span,
                long_tasks_ge_100ms=report["long_tasks"],dropped_frames=report.get("dropped"),
                merged_batches=settings.get("merged"),peak_ram_mib=mib(peaks.get("working_set")),
                peak_vram_mib=mib(peaks.get("dedicated_bytes")))
    scores = [(k.rsplit(".",1),v) for k,v in report["displays"].items()]
    scores.extend((("window",k),v) for k,v in report.get("groups",{}).items())
    for (target,metric),v in scores:
        row = dict(base,**series(key,settings,target),target_id=target,metric=metric,
                   **device_fields(env,report["devices"],target,surface),
                   qt_submit_hz=v["qt_submitted"]/span,qt_fresh_hz=v["qt_hz"])
        reasons = timing_faults(v,settings["profile"])
        if proof:
            row.update(intervals(v))
            if ages and metric=="data":
                row["max_age_ms"] = ms(ages.get(target))
        status = "unverified"
        if not gaps:
            if faults or reasons or report["long_tasks"]:
                status = "fail"
            elif (complete and span>=minimum and not env.get("patch_digest")
                  and not report.get("coverage_only",True) and report.get("correctness_ok") is True):
                status = "pass"
        detail = ["本视口超限 "+"、".join(reasons)] if proof and reasons else []
        if faults and not reasons:
            detail.append("同轮存在其他超限项")
        yield dict(row,status=status,notes=" / ".join(detail+notes)[:550])


def legacy_rows(path):
    """保留 A01、B01、C01 原脚本各自定义的统计。系统实显和延迟列一律留空。"""
    r = read(path)
    common = dict(profile="legacy",metric="legacy",source_sha=r["source_sha"],test_sha=r["test_sha"],
                  input_ref=path.as_posix(),evidence_dir=path.parent.as_posix(),
                  external_presentation_verified=False,platform=r.get("os"),seed=r.get("seed"),
                  dpr=r.get("dpr"),refresh_hz=r.get("refresh_rate",r.get("hz")),
                  **series("A01",{},"line"))
    if path.parent.name=="large-chart":
        for case in r["cases"]:
            note = f"离屏诊断 {case['count']} 点，重绘均值 {case['frame_mean_ms']:.4f} ms"
            valid = (len(case["frame_ms"])==r["frames"]>0 and case["geometry"]["rendered_points"]>0)
            yield dict(common,workload_id="B01",run_id="large-chart-"+r["time_utc"],
                       round="01",target_id=str(case["count"]),quality="离屏",
                       duration_s=case["wall_ms"]/1000,status="pass" if valid else "fail",
                       notes=note+"。仅核对原诊断，不判定实显或后端")
    elif "fresh_chart_metrics" in r:
        span = r["elapsed_seconds"]
        raw = {v["viewport"]:v for v in r["metrics"]}
        for score in r["fresh_chart_metrics"]:
            k = score["viewport"]
            yield dict(common,run_id=path.parent.name,workload_id="A01",round=f"{r['round']:02}",
                       target_id=k,**device_fields({},r["devices"],k,None),
                       resolution_px=size(r["physical_size"]),physical_4k=r["physical_4k"],
                       duration_s=span,input_hz=r["producer_ticks"]/span,
                       qt_submit_hz=raw[k]["frames"]/span,qt_fresh_hz=score["frames"]/span,
                       stale_draws=score["stale_paints"],long_tasks_ge_100ms=len(r["long_tasks_ms"]),
                       correctness_ok=r["functional_pass"],status="pass" if r["pass"] else "fail",
                       notes=f"原脚本 Qt 新提交间隔 P95 {score['p95_ms']:.4f} ms，P99 {score['p99_ms']:.4f} ms")
    else:
        pixels = [round(x*r["dpr"]) for x in r["window"]]
        for case in r["cases"]:
            for index,v in case["metrics"].items():
                dev = r["devices"][int(index)]
                yield dict(common,run_id=path.parent.name,workload_id="C01",round=f"{case['round']:02}",
                           target_id=v["viewport"],**device_fields({},{index:dev},index,None),
                           resolution_px=size(pixels),physical_4k=pixels==UHD,
                           warmup_s=r["warmup_seconds"],duration_s=case["elapsed_seconds"],
                           input_hz=case["producer_ticks"]/case["elapsed_seconds"],
                           qt_submit_hz=v["average_fps"],correctness_ok=case["functional_pass"],
                           status="pass" if case["pass"] else "fail",
                           notes=f"原脚本 Qt 提交间隔 P95 {v['p95_ms']:.4f} ms，未确认每帧的新数据")
