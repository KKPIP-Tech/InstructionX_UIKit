# -*- coding: utf-8 -*-
"""全幅高斯压力场景的确定性采样与离线双精度对照。计时路径不运行本脚本。"""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import sys
from uuid import uuid4

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, GaussianPolicy, SpatialScene
from InstructionX_UIKit.spatial.render import snapshot
from tests.perf.medical_capture import expose, screen4k
from tests.perf.medical_display import UHD, save
from tests.perf.native_screen import read_window_client
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose
from tests.perf.spatial_capture import device, environment
from tests.perf.spatial_freshness import table
from tests.perf.spatial_gaussians import GAUSSIANS, gaussian_camera
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_pages import Reader

# 在正式读取前冻结相机、像素网格、门槛。参考统计始终遍历可见块的每个原始 SH3 数据行。
VIEWS = (0., 22.5, 33.25, 35.5)
LIMITS = dict(mean_abs=.25, fraction_over_two=.0008, fraction_count=.0001)
STEP = 32


def sample_grid(size):
    """每 32 像素取一点。每格都使用独立的固定偏移，以覆盖不同分区内位置。"""
    w, h = size
    rng = np.random.default_rng(2507)
    y, x = np.mgrid[0:h:STEP, 0:w:STEP]
    xy = np.column_stack([x.ravel(), y.ravel()])
    return np.minimum(xy+rng.integers(0, STEP, xy.shape), [w-1, h-1])


def reference(frame, size, xy, background):
    """分块累计某一像素所在区块的有序候选，无需一次分配整幅排序记录。"""
    w, h = size
    camera, policy = frame.camera, frame.gaussian_policy
    if frame.clouds or frame.parts or frame.grid is not None:
        raise ValueError("该独立外观对照不含不透明几何及覆盖层")
    pitch = (w+15)//16
    sample_tiles = xy[:, 0]//16+pitch*(xy[:, 1]//16)
    if len(set(map(int, sample_tiles))) != len(xy):
        raise ValueError("每个分区只应抽取一个位置")
    lookup = np.full(pitch*((h+15)//16), -1, np.int32)
    lookup[sample_tiles] = np.arange(len(sample_tiles), dtype=np.int32)
    axes = np.asarray(camera.basis)
    projection = np.array([camera.scale*w/camera.width, -camera.scale*h/camera.height, -1./frame.far])[:, None]*axes
    v = k = source = 0
    sizes = np.zeros(len(lookup), np.int64)
    matches = []
    for block in sorted(frame.gaussians, key=lambda b: b.block_id):
        source += len(block.centers)
        offset = projection @ (np.array(block.origin)-camera.center)+(w*.5, h*.5, frame.middle/frame.far)
        for j in range(0, len(block.centers), 65536):
            sub = slice(j, j+65536)
            center = block.centers[sub] @ projection.T+offset
            covariance = projection[:2] @ block.covariance(sub) @ projection[:2].T
            covariance[:, 0, 0] += policy.min_variance
            covariance[:, 1, 1] += policy.min_variance
            radius = policy.support*np.sqrt(covariance.diagonal(axis1=1, axis2=2))
            lower, upper = center[:, :2]-radius, center[:, :2]+radius
            alpha = block.opacity[sub].astype(float)*policy.opacity
            idx = np.flatnonzero((alpha >= policy.min_alpha) & (np.abs(center[:, 2]) <= 1.)
                                 & (lower < size).all(axis=1) & (upper >= 0).all(axis=1))
            if not len(idx):
                continue
            lo = np.maximum(0, lower[idx].astype(int))//16
            hi = np.minimum([w-1, h-1], upper[idx].astype(int))//16
            spans = hi-lo+1
            totals = np.cumsum(spans[:, 0]*spans[:, 1], dtype=np.int64)
            v += len(idx)
            k += int(totals[-1])
            if k > policy.record_limit:
                raise RuntimeError("参照分区数量超出画质上限")
            # 每批至多 131072 条。只在目标像素上精算二次型及颜色，排序用稳定源行号。
            for first in range(0, int(totals[-1]), 131072):
                rows = np.arange(first, min(first+131072, totals[-1]))
                ids = np.searchsorted(totals, rows, side="right")
                sx = spans[ids, 0]
                num = rows-totals[ids]+sx*spans[ids, 1]
                tiles = lo[ids, 0]+num%sx+pitch*(lo[ids, 1]+num//sx)
                sizes += np.bincount(tiles, minlength=len(sizes))
                hits = lookup[tiles]
                selected = hits >= 0
                if not np.any(selected):
                    continue
                points = idx[ids[selected]]
                pick = hits[selected]
                # 大批屏幕区块内多数记录不覆盖此采样点。先按轴包围盒精简。
                delta = xy[pick]+.5-center[points, :2]
                keep = (abs(delta) <= radius[points]).all(axis=1)
                points, pick, delta = points[keep], pick[keep], delta[keep]
                if not len(points):
                    continue
                inv = np.linalg.inv(covariance[points])
                power = np.einsum("ij,ijk,ik->i", delta, inv, delta)
                attenuation = np.minimum(.99, alpha[points]*np.exp(-.5*power))
                keep = (power <= policy.support**2) & (attenuation >= policy.min_alpha)
                if not np.any(keep):
                    continue
                points = points[keep]
                rgb = block.colors(-axes[2], j+points)
                matches.append(np.column_stack((pick[keep], center[points, 2], attenuation[keep], rgb)))

    base = np.asarray(background)/255.
    out = np.broadcast_to(base, (len(xy), 3)).copy()
    contributions = np.zeros(len(xy), np.int64)
    if matches:
        candidates = np.concatenate(matches)
        order = np.lexsort((candidates[:, 1], candidates[:, 0]))
        rows = candidates[order]
        delimiters = np.flatnonzero(np.diff(rows[:, 0]))+1
        for group in np.split(rows, delimiters):
            n = int(group[0, 0])
            trans = np.cumprod(1-group[:, 2])
            before = np.r_[1., trans[:-1]]
            count = np.count_nonzero(before > policy.min_transmittance)
            if count:
                contributions[n] = count
                out[n] = (group[:count, 2]*before[:count]) @ group[:count, 3:]+base*trans[count-1]
    measured = dict(rows=source, V=v, K=k, longest=int(sizes.max(initial=0)),
                    touched=int((contributions > 0).sum()), contributions=int(contributions.sum()))
    return np.rint(np.clip(out, 0, 1)*255).astype(np.uint8), contributions, measured


def difference(actual, expected, active):
    if actual.shape != expected.shape or actual.shape != (len(active), 3) or not np.any(active):
        raise ValueError("采样点或贡献覆盖不完整")
    diff = np.abs(actual.astype(np.int16)-expected)
    result = {}
    for key, values in (("all", diff), ("covered", diff[active])):
        result[key] = dict(count=len(values), mean_abs=float(np.mean(values)), maximum=int(values.max()),
                           fraction_over_two=float(np.mean(values > 2)), p99=float(np.percentile(values, 99)))
    result["pixels_ok"] = all(result[tag]["mean_abs"] < LIMITS["mean_abs"] and
                              result[tag]["fraction_over_two"] < LIMITS["fraction_over_two"]
                              for tag in ("all", "covered"))
    return result


def evaluate(view, reader, camera, path):
    path.mkdir(parents=True)
    reader.prepare(camera)
    QTest.qWait(150)
    for _ in range(20):
        state = view.diagnostics()
        gs = state["gaussians"]
        if gs.get("contribution_version") == state["version"]:
            break
        view._surface.update()
        QTest.qWait(55)
    else:
        raise RuntimeError("没有与固定视角匹配的回读")
    if view.camera != camera or state["pages"]["holes"] or gs["overflow"] or gs["invalid"]:
        raise RuntimeError("固定视角、页面或高斯统计异常")
    snap = snapshot(view)
    image = read_window_client(view)
    assert image.size().toTuple() == UHD
    assert image.format() == QImage.Format_RGBA8888 and image.save(str(path/"client.png"))
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(UHD[1], UHD[0], 4)[:, :, :3]
    xy = sample_grid(UHD)
    # 排除纯外观模式的固定提示框并明确列出排除区域。
    dpr = view.devicePixelRatioF()
    excluded = np.array((0., (view.height()-42)*dpr, 340*dpr, UHD[1]))
    xy = xy[(xy[:, 0] >= excluded[2]) | (xy[:, 1] < excluded[1])]
    actual = pixels[xy[:, 1], xy[:, 0]]
    background = ink("instrument.scope").getRgb()[:3]
    expected, contributing, stats = reference(snap, UHD, xy, background)
    score = difference(actual, expected, contributing > 0)
    rows = [dict(x=int(x), y=int(y), count=int(c), gpu=tuple(map(int, rgb)), cpu=tuple(map(int, ref)))
            for (x, y), c, rgb, ref in zip(xy, contributing, actual, expected)]
    table(path/"pixels.csv", rows)
    cpu, gpu = stats, {k: gs[k] for k in ("V", "K", "longest", "N", "R", "contributions", "contribution_version")}
    count_ok = all(abs(cpu[k]-gpu[k]) <= max(2, cpu[k]*LIMITS["fraction_count"]) for k in ("V", "K"))
    result = dict(camera=asdict(camera), quality=asdict(snap.gaussian_policy), reference=cpu, actual=gpu,
                  visible_blocks=[b.block_id for b in snap.gaussians], excluded=excluded.tolist(),
                  samples_sha256=sha256(xy.tobytes()).hexdigest(), score=score, count_ok=count_ok,
                  passed=bool(count_ok and score["pixels_ok"]), seconds_measured=False)
    save(path/"quality.json", result)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", choices=GAUSSIANS)
    parser.add_argument("--out", type=Path, default=Path("temp/spatial-evidence/quality"))
    parser.add_argument("--theme", choices=("light", "dark"), default="dark")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    ThemeManager.instance().set_mode(args.theme)
    failed = []
    with checked_callbacks():
        for case in args.cases:
            out = args.out/f"{case}-{args.theme}-{uuid4().hex[:8]}"
            out.mkdir(parents=True)
            source = Inputs(case)
            view = SpatialView()
            view.set_scene(SpatialScene(revision=1))
            view.set_gaussian_policy(GaussianPolicy(record_limit=(32 if case == "G1" else 64) << 20))
            reader = Reader(source, view)
            try:
                # Windows 在前一窗口关闭后可能重建 QScreen 包装对象。
                screen = screen4k(app)
                expose(view, screen)
                home = Camera(view.width(), view.height())
                env = dict(environment(app, args.theme, screen, source), device=device(view), case=case,
                           asset=reader.files.meta["sha256"], sample_step=STEP, cameras=VIEWS, limits=LIMITS)
                save(out/"environment.json", env)
                for t in VIEWS:
                    camera = gaussian_camera(home, case, t)
                    path = out/f"view-{t:g}"
                    print(f"[开始] {path}", flush=True)
                    result = evaluate(view, reader, camera, path)
                    print(f"[完成] {case}，{t:g} 秒视角，{result['score']}，"
                          f"计数一致 {result['count_ok']}", flush=True)
                    if not result["passed"]:
                        failed.append(str(path))
                save(out/"summary.json", dict(case=case, theme=args.theme, paths=[f"view-{t:g}" for t in VIEWS],
                                              failed=[s for s in failed if str(out) in s]))
            finally:
                reader.close()
                dispose(view)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
