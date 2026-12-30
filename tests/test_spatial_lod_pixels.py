# -*- coding: utf-8 -*-
"""用薄杆、阶梯、斜边检测对应全精度像素的覆盖与细化切换。--desktop 核对真实 4K 客户区。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import BlockInfo, Camera, CloudBlock, PagingPolicy, RuntimePolicy, SceneIndex, SpatialScene
from tests.perf.medical_display import UHD, save

# 矩形边界点均来自叶块，保留可追溯行号。三种几何分列互不遮挡。
SHAPES = {
    "pole": ((-6., -3.), (-6., 3.)),
    "steps": ((-2., -3.), (-2., -1.), (-.5, -1.), (-.5, 1.), (1., 1.), (1., 3.)),
    "edge": ((4., -2.5), (7., 2.5), (4., 2.5), (4., -2.5)),
}
SAMPLES = 8192
STEP = 4
MIN_IOU = .965


def representatives(xy, protect):
    """同样的索引行数。混合轮廓将部分轴向冗余样点分给斜边，保持所有转角。"""
    baseline = np.arange(0, len(xy), STEP)
    if not protect:
        return baseline
    segments = xy[::SAMPLES]
    delta = np.diff(segments, axis=0)
    slanted = np.all(delta != 0, axis=1)
    weights = np.where(slanted, 4, 1)
    edges = np.rint(np.cumsum(np.r_[0, weights])*(len(baseline)-1)/weights.sum()).astype(int)
    ids = [np.linspace(i*SAMPLES, (i+1)*SAMPLES, count, endpoint=False, dtype=int)
           for i, count in enumerate(np.diff(edges))]
    chosen = np.r_[np.concatenate(ids), len(xy)-1]
    assert len(chosen) == len(baseline) and np.all(np.diff(chosen) > 0)
    assert np.isin(np.arange(0, len(xy), SAMPLES), chosen).all()
    return chosen


def scene(protect):
    assets = {}
    index = []
    for name, vertices in SHAPES.items():
        xy = np.concatenate([np.linspace(a, b, SAMPLES, endpoint=False)
                             for a, b in zip(vertices, vertices[1:])]+[np.asarray(vertices[-1:])])
        xyz = np.column_stack((xy, np.zeros(len(xy))))
        root, leaf = name+"-lod", name+"-exact"
        detail = assets[leaf] = CloudBlock.from_xyz(leaf, xyz)
        ids = representatives(xy, protect)
        proxy = assets[root] = CloudBlock.from_xyz(root, xyz[ids], source_ids=ids)
        # 粗块和原始块共享端点，误差由两点间实际距离给出保守上界。
        error = float(np.linalg.norm(np.diff(xyz[ids], axis=0), axis=1).max()*.5)+1.e-6
        index.extend((BlockInfo(root, detail.bounds, len(ids), error=error),
                      BlockInfo(leaf, detail.bounds, len(xyz), parent=root)))
        np.testing.assert_allclose(proxy.world_xyz(), detail.world_xyz()[ids], atol=1.e-6)
    return assets, SceneIndex(tuple(index))


def overlap(reference, tested):
    common = int(np.count_nonzero(reference & tested))
    union = int(np.count_nonzero(reference | tested))
    assert common > 0 and union > 0
    return dict(coverage=common/int(reference.sum()), iou=common/union, lost=int(reference.sum())-common,
                added=int(tested.sum())-common, count=int(reference.sum()))


def wait_for(v, ids):
    for _ in range(200):
        QTest.qWait(10)
        if set(v.diagnostics()["pages"]["display"]) == ids:
            QTest.qWait(65)
            return
    raise AssertionError(v.diagnostics()["pages"])


def test(view, out, protect):
    from tests.perf.native_screen import read_window_client
    desktop = out is not None
    if desktop:
        out.mkdir(parents=True)
    assets, index = scene(protect)
    v = view
    v.set_scene(SpatialScene())
    v.set_camera(Camera(v.width(), v.height(), span=(18., 10.)).view(1))
    v.set_config(point_size=2, color_mode="mono")
    v.set_runtime_policy(RuntimePolicy(quality="realtime", show_status=False))
    errors = []
    def accept(requests):
        n = v.submit_cloud_blocks([(r, assets[r.info.block_id]) for r in requests])
        if n != len(requests):
            errors.append(n)
    v.blocks_requested.connect(accept)
    leaves = {s+"-exact" for s in SHAPES}
    parents = {s+"-lod" for s in SHAPES}

    def mask(tag):
        image = read_window_client(v) if desktop else v.grab().toImage()
        if desktop:
            assert v.backend == "rhi" and image.size().toTuple() == UHD
            assert image.save(str(out/(tag+".png")))
        image = image.convertToFormat(QImage.Format_RGBA8888)
        pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
        empty = pixels[0, 0, :3]
        ink = np.any(pixels[:, :, :3] != empty, axis=2)
        # 工作状态行与几何分开比较。
        ink[:round(80*v.devicePixelRatioF())] = False
        return ink

    v.set_scene_index(index, policy=PagingPolicy(error_px=0))
    wait_for(v, leaves)
    reference = mask("reference")
    v.set_scene_index(index, policy=PagingPolicy(error_px=2))
    wait_for(v, parents)
    preview = mask("coarse")
    measurements = {}
    for name, target, sample in zip(SHAPES, np.array_split(reference, 3, 1), np.array_split(preview, 3, 1)):
        metrics = overlap(target, sample)
        measurements[name] = metrics
        if protect:
            assert metrics["iou"] >= MIN_IOU, (name, metrics)
    v.report_pressure(True)
    v.set_hotspots(((-6., 0., 0.), (-2., -2., 0.), (4., 0., 0.)))
    wait_for(v, leaves)
    assert not errors and not v.diagnostics()["pages"]["holes"]
    assert np.array_equal(mask("refined"), reference)
    for name in SHAPES:
        point = (*SHAPES[name][0], 0.)
        picked = v.pick(*v.camera.project(point))
        assert picked and not picked.approximate and picked.object_id == name+"-exact" and picked.source_id == 0
    v.report_pressure(False)
    v.set_hotspots(())
    wait_for(v, parents)
    assert np.array_equal(mask("restored"), preview)
    v.blocks_requested.disconnect(accept)
    return measurements


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    desktop = "--desktop" in sys.argv
    v = SpatialView(backend="rhi" if desktop else "raster")
    if desktop:
        from tests.perf.medical_capture import expose, screen4k
        from tests.perf.spatial_capture import device, identity
        from uuid import uuid4
        out = Path("temp/spatial-evidence/lod-images")/uuid4().hex[:8]
        out.mkdir(parents=True)
        expose(v, screen4k(app))
    else:
        v.resize(960, 540)
        v.show()
        app.processEvents()
    scores = {}
    for theme in ("dark", "light"):
        ThemeManager.instance().set_mode(theme)
        where = out/theme if desktop else None
        scores[theme] = {}
        for key in ("uniform", "protected"):
            v.reset_stream()
            result = test(v, where/key if desktop else None, key == "protected")
            scores[theme][key] = result
            print("[对照]", theme, key, {k: round(z["iou"], 5) for k, z in result.items()})
        baseline, protected = scores[theme].values()
        for name in SHAPES:
            assert protected[name]["iou"] >= baseline[name]["iou"]
            assert protected[name]["count"] == baseline[name]["count"]
    if desktop:
        save(out/"results.json", dict(**identity(), device=device(v), dpr=v.devicePixelRatioF(), scores=scores,
                                      threshold=MIN_IOU, pixels=UHD, step=STEP, samples=SAMPLES))
        print("[通过] 真实设备", out)
    v.close()
    v.deleteLater()
    QTest.qWait(40)


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 核对空间细化的物理 4K 像素需要 --desktop")
