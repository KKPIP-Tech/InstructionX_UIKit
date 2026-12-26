# -*- coding: utf-8 -*-
"""隔离测量高斯绘制的各阶段。强制队列同步产生额外开销，严禁计入实显成绩。"""

from argparse import ArgumentParser
from contextlib import contextmanager
from pathlib import Path
import sys
from time import perf_counter_ns as now
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6.QtGui import QRhi, QRhiReadbackResult
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, GaussianPolicy, SpatialScene
from InstructionX_UIKit.spatial import bins_gpu
from tests.perf.medical_capture import expose, screen4k
from tests.perf.medical_display import save, UHD
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose
from tests.perf.spatial_capture import device, environment
from tests.perf.spatial_freshness import periods, table
from tests.perf.spatial_gaussians import GAUSSIANS, gaussian_camera
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_pages import Reader
from tests.perf.spatial_quality import VIEWS

FIELDS = ("empty", "opaque_project_bin", "sort", "compose_readback", "combined")


def summarize(rows):
    if not rows:
        raise ValueError("没有独立阶段测量")
    for row in rows:
        if any(row[k] < 0 for k in FIELDS):
            raise ValueError("阶段时间不得为负")
        if not 0 < row["V"] <= row["K"] or row["contributions"] <= 0:
            raise ValueError("缺少可见贡献或分区数量")
        if row["combined"] != row["opaque_project_bin"]+row["sort"]+row["compose_readback"]:
            raise ValueError("阶段时间无法与完整时间段对应")
    return dict(samples=len(rows), timing={k: periods([r[k] for r in rows]) for k in FIELDS},
                presentation=False, gpu_timestamp=False, synchronized=True)


@contextmanager
def boundaries(gs, rows):
    """仅在当前独立程序内拦截该视图。QRhi.finish 只能在绘制或计算遍次之外调用。"""
    original = gs.dispatch
    bins = gs.bins
    previous = bins.dispatch
    run = bins_gpu._run

    def measured(device, cb, version):
        def wait():
            # 以有序的 4 字节缓冲区回读核验设备执行进度，避免只量到命令提交。
            fence = QRhiReadbackResult()
            batch = device.nextResourceUpdateBatch()
            batch.readBackBuffer(gs.counters, 0, 4, fence)
            cb.resourceUpdate(batch)
            if device.finish() != QRhi.FrameOpResult.FrameOpSuccess:
                raise RuntimeError("QRhi 队列同步失败")
            if fence.data.size() != 4:
                raise RuntimeError("同步标记尚未回读")
            return now()

        def track(buffer, srb, pipe, x, y=1):
            if buffer is cb and pipe is bins.sort[1]:
                marks.append(wait())
            return run(buffer, srb, pipe, x, y)

        def sort(buffer):
            previous(buffer)
            marks.append(wait())

        # 不能在不透明遍次结束后、首次使用其颜色与深度附件前清空队列。
        # 从计算入口开始计时，首段还包含已排队的不透明遍次的完成等待。
        first = now()
        marks = []
        try:
            bins_gpu._run = track
            bins.dispatch = sort
            original(device, cb, version)
            last = wait()
            empty = wait()-last
        finally:
            bins_gpu._run = run
            del bins.dispatch
        gs._observe()
        if len(marks) != 2 or gs.status.get("contribution_version") != version:
            raise RuntimeError("排序阶段边界或回读版本不一致")
        if gs.status["overflow"] or gs.status["invalid"]:
            raise RuntimeError("分区溢出或无效协方差")
        begin, end = marks
        rows.append(dict(version=version, empty=empty, opaque_project_bin=begin-first, sort=end-begin,
                         compose_readback=last-end, combined=last-first,
                         **{k: gs.status[k] for k in ("V", "K", "longest", "contributions")}))

    gs.dispatch = measured
    try:
        yield
    finally:
        del gs.dispatch


def probe(view, reader, camera, repeats):
    reader.prepare(camera)
    QTest.qWait(80)
    ref = view.grab().toImage()
    target = ref.size().toTuple()
    if target != UHD or view.backend != "rhi" or view.diagnostics()["pages"]["holes"]:
        raise RuntimeError("目标尺寸、后端或页面覆盖不完整")
    gs = view._surface.gaussians
    gs._observe()
    keys = ("V", "K", "longest", "contributions", "contribution_version")
    expected = tuple(gs.status.get(k) for k in keys)
    if not expected[3] or expected[-1] != view.diagnostics()["version"]:
        raise RuntimeError("参考视角未就绪")
    rows = []
    with boundaries(gs, rows):
        for _ in range(repeats):
            n = len(rows)
            image = view.grab().toImage()
            if gs.readbacks or tuple(gs.status.get(k) for k in keys) != expected:
                raise RuntimeError("同步前后分区、贡献或版本不一致")
            if image != ref or len(rows) != n+1:
                raise RuntimeError(f"同步前后像素或提交次数不同 {len(rows)=} {n=} {image == ref=} "
                                   f"{view._surface.failure=} {view._surface.gaussians.failed=}")
    return rows


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cases", choices=GAUSSIANS, nargs="+")
    parser.add_argument("--repeats", type=int, default=12)
    parser.add_argument("--out", type=Path, default=Path("temp/spatial-evidence/stages"))
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error("重复次数超出范围")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    ThemeManager.instance().set_mode("dark")
    with checked_callbacks():
        for case in args.cases:
            path = args.out/f"{case}-{uuid4().hex[:8]}"
            path.mkdir(parents=True)
            v = SpatialView()
            source = Inputs(case)
            v.set_scene(SpatialScene(revision=1))
            v.set_gaussian_policy(GaussianPolicy(record_limit=(32 if case == "G1" else 64) << 20))
            reader = Reader(source, v)
            try:
                screen = screen4k(app)
                expose(v, screen)
                home = Camera(v.width(), v.height())
                env = dict(environment(app, "dark", screen, source), device=device(v),
                           case=case, repeats=args.repeats, trajectory=VIEWS, asset=reader.files.meta["sha256"])
                save(path/"environment.json", env)
                summary = {}
                for t in VIEWS:
                    key = f"view-{t:g}"
                    print(f"[开始] {path / key}", flush=True)
                    rows = probe(v, reader, gaussian_camera(home, case, t), args.repeats)
                    table(path/(key+".csv"), rows)
                    summary[key] = result = summarize(rows)
                    print("[中位耗时 ms]", {k: round(p["p50_ms"], 3)
                                          for k, p in result["timing"].items()}, flush=True)
                save(path/"stages.json", summary)
            finally:
                reader.close()
                dispose(v)


if __name__ == "__main__":
    main()
