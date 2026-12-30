# -*- coding: utf-8 -*-
"""根据同一次全量离屏回归补跑 Windows 实窗脚本。原始结果不覆盖、不重分类。"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp, TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.run_invariants import child_environment, evidence_id, revision
from tools.run_test_wall import stop_test_process, stop_timed_out_test
from tests.wall_report import audit, expected_names, inspect_outputs, read_text


# 只执行已核对过窗口交互方式的仓库脚本。日志或外部文件不提供命令、参数或可执行路径。
DESKTOP = frozenset("""
blueprint_drag_native blueprint_edge_groups blueprint_node_vectors blueprint_stationary_layer blueprint_zoom_input
canvas_default_pages canvas_gallery_window canvas_labels canvas_line_animation canvas_opaque
chart_atlas_motion chart_atlas_native chart_camera_batch chart_composition3d chart_edges3d
chart_gallery_features_native chart_gallery_gradients_native chart_gallery_native chart_geometry_stats
chart_grid3d chart_head_instances chart_indexed3d chart_lab_native chart_legend_damage chart_note_damage
chart_scissor3d chart_slices3d chart_surface3d chart_surface_edges chart_volume3d chart_volume_cache
chart_volume_uploads chart_wheel_window chat_window_activity demo_diff_window
instrument_dials_native instrument_echo_native instrument_live_native instrument_panels_native
instrument_sonar_native instrument_vision_native line_primitive_native loading_window_activity
massive_live_threading media_scope_compute media_texture medical_mesh_device
mermaid_live_vector mermaid_standalone_real mermaid_webengine_real page_switch_real
rhi_blueprint_input rhi_startup viewport_activity
""".split())
CLIENT = {"blueprint_drag_native", "mermaid_live_vector", "mermaid_standalone_real", "mermaid_webengine_real"}
REAL = {"chart_parent_paint", "scene_graph_chart"}
WINDOWS = frozenset("""
demo_component_workbench spatial_coexist spatial_compute spatial_footprint spatial_guides spatial_hints
spatial_mesh spatial_paging spatial_palette spatial_planes spatial_submission spatial_sync spatial_timeline
spatial_trail spatial_transfer spatial_viewport
""".split())
UHD = {"spatial_lod_pixels"}
READ_ALL = {"spatial_data", "spatial_gallery"}
EXHIBITS = {"spatial_wall", "spatial_gallery_demo"}
EXTRA = {"chart_atlas_hover", "chart_atlas_recovery"}
DESKTOP = DESKTOP | WINDOWS | REAL

# 仅把已检查过的独立窗口列入并行集合。它们不抢系统焦点，取样限定到
# 自己的 Qt 视口或 Win32 客户区。新脚本默认独占，复核输入和资源后再加入。
SHARED = frozenset("""
blueprint_edge_groups blueprint_node_vectors blueprint_stationary_layer blueprint_zoom_input
canvas_default_pages canvas_labels canvas_line_animation canvas_opaque
chart_atlas_hover chart_atlas_native chart_atlas_recovery chart_camera_batch chart_composition3d
chart_edges3d chart_gallery_features_native chart_gallery_gradients_native chart_gallery_native
chart_geometry_stats chart_grid3d chart_head_instances chart_indexed3d chart_lab_native
chart_legend_damage chart_note_damage chart_parent_paint chart_scissor3d chart_slices3d
chart_surface3d chart_surface_edges chart_volume3d chart_volume_cache chart_volume_uploads chart_wheel_window
demo_diff_window instrument_dials_native instrument_echo_native instrument_live_native
instrument_panels_native instrument_sonar_native instrument_vision_native
media_scope_compute media_texture medical_mesh_device mermaid_live_vector
mermaid_webengine_real page_switch_real rhi_blueprint_input rhi_startup scene_graph_chart
spatial_coexist spatial_compute spatial_footprint spatial_guides spatial_hints spatial_mesh spatial_paging
spatial_palette spatial_planes spatial_submission spatial_sync spatial_trail spatial_transfer spatial_viewport
""".split())
# 长时间逐图操作优先启动，避免最后只剩一份图鉴占用整个队列。
LONG_RUNS = ("chart_gallery_features_native", "chart_atlas_native", "chart_gallery_native",
             "instrument_dials_native", "chart_atlas_hover", "instrument_live_native",
             "blueprint_edge_groups", "instrument_panels_native", "chart_gallery_gradients_native",
             "chart_atlas_recovery", "mermaid_live_vector", "mermaid_webengine_real")


def script(name):
    return f"tests/test_{name}.py"


def make_plan(report, *, uhd=False, spatial_samples=False):
    """整项跳过和内部跳过都要查看。未识别的项目单列，不能当作已补测。"""
    candidates = set(report["skipped"]) | set(report["notices"])
    if spatial_samples and report["no_samples"]:
        raise ValueError("无样本回归不能用于真实数据验收，请选择有样本的全量目录")
    available = DESKTOP | (UHD if uhd else set()) | (READ_ALL | EXHIBITS if spatial_samples else set())
    selected = {name for name in available if script(name) in candidates}
    if spatial_samples:
        # 即使只找到一件藏品、首件已经读完，也要执行独立的逐件核对。
        selected |= READ_ALL | EXHIBITS
    excluded = sorted(candidates - {script(name) for name in selected})
    if not selected:
        raise ValueError("未找到可补测的桌面脚本")
    return sorted(selected | EXTRA), excluded


def verify_run(base, root):
    from tools.check_qt_lock import verify_environment

    saved = json.loads(read_text(base / "audit.json"))
    summary = json.loads(read_text(base / "summary.json"))
    log = read_text(base / "wall.log")
    if saved["pattern"] != "test_*.py" or summary["platform"] != "offscreen":
        raise ValueError("请选择 run_invariants.py --full 生成的完整离屏回归目录")
    if saved["revision"] != revision(root):
        raise ValueError("不能混用不同版本或工作区状态的证据")
    env = "[环境] " + verify_environment()
    if (saved["environment"] != env or not log.startswith(env) or saved["python"] != sys.version.split()[0]
            or saved["platform"] != sys.platform):
        raise ValueError("补测与离屏回归使用的环境不一致")
    if (saved["evidence"] != evidence_id(base) or saved["jobs"] != summary["jobs"]
            or saved["elapsed_seconds"] != summary["elapsed_seconds"]
            or saved["wall_exit"] != int(bool(summary["failed"]))
            or saved["no_samples"] is not (base / "empty").is_dir()):
        raise ValueError("原始文件、调度信息或样本模式不一致")
    observed = audit(summary, log, expected=expected_names(root, "test_*.py"))
    if any(saved[key] != value for key, value in observed.items()):
        raise ValueError("核查报告与原始证据不一致")
    return saved


def run_one(name, root, output, env, *, timeout=360):
    if name not in DESKTOP | EXTRA | UHD | READ_ALL | EXHIBITS:
        raise ValueError("未知的实窗任务")
    program = root / script(name)
    if program.resolve().parent != (root / "tests").resolve() or not program.is_file():
        raise ValueError(f"实窗脚本路径错误 {name}")
    folder = output / name
    folder.mkdir()
    args = []
    if name in CLIENT:
        args.append("--client")
    if name in WINDOWS | UHD | EXHIBITS:
        args.append("--desktop")
    if name in READ_ALL:
        args.append("--full")
    if name == "spatial_wall":
        # 同进程交替释放和创建，验证新窗口不会借到前一代视图的资源。
        args.extend(["--cycles", "8", "--out", str(folder)])
    command = [sys.executable, "-X", "faulthandler", "-u", str(program), *args]
    started = time.monotonic()
    log = folder / "process.log"
    timed_out = False
    with TemporaryDirectory() as tmp, log.open("xb") as stream:
        child = dict(env, TEMP=tmp, TMP=tmp, TMPDIR=tmp, IX_CHART_EVIDENCE=str(folder))
        if name in REAL:
            child["UIKIT_REAL"] = "1"
        else:
            child.pop("UIKIT_REAL", None)
        with subprocess.Popen(command, cwd=root, env=child, stdout=stream, stderr=subprocess.STDOUT,
                              start_new_session=os.name == "posix") as process:
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                cleanup = stop_timed_out_test(process)
                if cleanup:
                    stream.write(("\n" + cleanup + "\n").encode("utf-8"))
                code, timed_out = 124, True
            except BaseException:
                stop_test_process(process)
                raise
    row = dict(name=script(name), arguments=args, real=name in REAL, returncode=code, timed_out=timed_out,
               skip_reason=None, seconds=round(time.monotonic()-started, 3))
    text = log.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
    detail = inspect_outputs({row["name"]: row}, {row["name"]: text})
    row["outputs"] = detail
    row["passed"] = not (code or detail["issues"] or detail["notices"])
    if row["passed"] and name.startswith("chart_"):
        from tests._chart_evidence import FILES, audit_chart
        if name in FILES:
            try:
                row["records"] = audit_chart(name, folder)
            except (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError) as error:
                row.update(passed=False, evidence_error=str(error))
    (folder / "result.json").write_text(json.dumps(row, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return row


def schedule(plan, jobs):
    """先并行处理独立脚本，等待全部退出后再执行独占脚本。单路保留原顺序。"""
    if len(plan) != len(set(plan)) or not plan or jobs < 1:
        raise ValueError("补测计划为空、任务重复或并行数非法")
    if jobs == 1:
        return [], list(plan)
    priority = {name: index for index, name in enumerate(LONG_RUNS)}
    shared = sorted((n for n in plan if n in SHARED), key=lambda n: priority.get(n, len(priority)))
    return shared, [n for n in plan if n not in SHARED]


def execute(plan, root, out, env, jobs):
    shared, exclusive = schedule(plan, jobs)
    results = {}

    def launch(name):
        return run_one(name, root, out, env, timeout=840 if name in EXHIBITS | READ_ALL else 360)

    def collect(name, row):
        if row["name"] != script(name):
            raise ValueError(f"结果与任务不匹配 {name}")
        results[name] = row
        status = "通过" if row["passed"] else "失败，见 result.json 与 process.log"
        print(f"[{len(results)}/{len(plan)}] {name} {status}", flush=True)

    if shared:
        # 图鉴的证据检查依赖 Qt 和目录模块，在主线程先完成导入。
        from tests._chart_evidence import FILES
        if not FILES.keys() <= DESKTOP | EXTRA:
            raise ValueError("图表证据清单与实窗脚本不一致")
        with ThreadPoolExecutor(max_workers=min(len(shared), jobs)) as pool:
            tasks = {pool.submit(launch, name): name for name in shared}
            for task in as_completed(tasks):
                collect(tasks[task], task.result())
    for name in exclusive:
        print(f"[单独执行] {name}", flush=True)
        collect(name, launch(name))
    return [results[name] for name in plan]


def supplement(base, root, *, preview, uhd=False, spatial_samples=False, jobs=None):
    offline = verify_run(base, root)
    plan, other = make_plan(offline, uhd=uhd, spatial_samples=spatial_samples)
    print(f"实窗复测 {len(plan)-len(EXTRA)} 个脚本，增加悬停与重连，其他提醒 {len(other)} 项")
    requested = min(4, os.process_cpu_count() or 1) if jobs is None else jobs
    shared, exclusive = schedule(plan, requested)
    workers = min(requested, max(1, len(shared)))
    print(f"并行上限 {workers}，独立窗口 {len(shared)} 项，单独执行 {len(exclusive)} 项")
    if preview:
        print("任务", *plan)
        print("可并行", *shared)
        print("单独执行", *exclusive)
        print("另行检查", *other)
        return 0
    if sys.platform != "win32":
        raise ValueError("该补测组合依赖 Windows 客户区和图形设备，请在可用的 Windows 桌面执行")
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE", "0") not in ("", "0"):
        raise ValueError("实窗脚本必须启用断言")
    out = Path(mkdtemp(prefix="desktop-", dir=base))
    env = child_environment(offline["no_samples"], out)
    env.update(QT_QPA_PLATFORM="windows", IX_CHART_KEYS="all", IX_RECOVERY_KEYS="all")
    for key in ("IX_MOTION_MS", "UIKIT_CHART_BACKEND", "UIKIT_BLUEPRINT_BACKEND", "UIKIT_INSTRUMENT_BACKEND"):
        env.pop(key, None)
    print("补测目录", out, flush=True)
    started = datetime.now(timezone.utc).isoformat()
    begin = time.monotonic()
    rows = execute(plan, root, out, env, requested)
    elapsed = time.monotonic() - begin
    if revision(root) != offline["revision"]:
        raise ValueError("实窗补测期间版本或工作区状态已变更")
    if offline["no_samples"] and any((out / "empty").iterdir()):
        raise ValueError("补测向预留样本目录写入了文件")
    ok = [row["name"] for row in rows if row["passed"]]
    report = dict(started_utc=started, revision=offline["revision"], environment=offline["environment"],
                  evidence=offline["evidence"], no_samples=offline["no_samples"],
                  platform="windows", uhd=uhd, spatial_samples=spatial_samples,
                  jobs=workers, elapsed_seconds=round(elapsed, 3), shared=shared, exclusive=exclusive,
                  total=len(plan), passed=len(ok), failed=len(rows)-len(ok),
                  remaining=other, results=rows)
    (out / "desktop.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"补测完成 {len(ok)}/{len(plan)}，耗时 {elapsed:.2f} 秒，原始结果与其余分项仍保留")
    return int(bool(offline["wall_exit"] or offline["failed"] or offline["issues"] or len(ok) < len(plan)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="全量离屏回归生成的证据目录")
    parser.add_argument("--list", action="store_true", help="只核对并列出补测清单，不打开窗口")
    parser.add_argument("--uhd", action="store_true", help="另需物理 3840×2160 屏幕，逐像素核对点云细化")
    parser.add_argument("--spatial-samples", action="store_true", help="另需本地测站与多份 PLY，逐站全读并核对展墙")
    parser.add_argument("-j", "--jobs", type=int, help="独立窗口的并行上限，默认最多 4 路，1 为原顺序")
    args = parser.parse_args(argv)
    if args.jobs is not None and args.jobs < 1:
        parser.error("并行数必须为正整数")
    try:
        return supplement(args.directory.resolve(strict=True), ROOT, preview=args.list,
                          uhd=args.uhd, spatial_samples=args.spatial_samples, jobs=args.jobs)
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as error:
        print(f"补测配置或证据无法核对，{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
