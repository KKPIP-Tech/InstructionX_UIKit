# -*- coding: utf-8 -*-
"""验证计算着色器包。--desktop 额外比对真实合成纹理和同一相机的软件参照。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import numpy as np

from InstructionX_UIKit.components import SpatialView

from dataclasses import replace
from PySide6.QtGui import QImage, QShader

from InstructionX_UIKit.spatial import Camera, CloudBlock, GaussianBlock, GaussianPolicy, SpatialScene
from InstructionX_UIKit.spatial.device import shader
from InstructionX_UIKit.spatial.render import software_image, snapshot
from test_spatial_splat import atom


def pixels(image):
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[:, :, :3].astype(int)


def compare(view):
    q = view.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    info = {}
    r = software_image(snapshot(view), q.size().toTuple(), info)
    assert q.size() == r.size()
    stats = view.diagnostics()["gaussians"]
    assert stats["path"] == "compute" and not stats["overflow"], stats
    tile_count = ((q.width()+15)//16)*((q.height()+15)//16)
    assert sum(stats["tile_histogram"]) == tile_count == sum(info["tile_histogram"])
    assert len(stats["tile_histogram"]) == 33
    assert np.abs(np.subtract(stats["tile_histogram"], info["tile_histogram"])).sum() <= 4
    assert stats["V"] == info["V"] and abs(stats["K"]-info["K"]) <= 2
    err = np.abs(pixels(q)-pixels(r))
    assert err.mean() < .25 and np.mean(err > 2) < .0008, (err.mean(), err.max())
    if stats["capabilities"]["readback"] and stats["contribution_version"] == view.diagnostics()["version"]:
        assert abs(stats["contributions"]-info["contributions"]) <= max(12, info["contributions"]*.002)
    print(f"[通过] QRhi {q.width()}×{q.height()}，平均绝对差 {err.mean():.4f}，最大 {err.max()}")


def main():
    for name in ("project.comp", "prefix.comp", "scatter.comp", "order.comp", "merge.comp", "splat.comp", "resolve.vert", "resolve.frag"):
        pack = shader(name)
        assert pack.isValid()
        if name.endswith(".comp"):
            assert pack.stage() == QShader.Stage.ComputeStage
            required = {QShader.Source.HlslShader, QShader.Source.MslShader, QShader.Source.SpirvShader}
            assert required <= {key.source() for key in pack.availableShaders()}
    print("[通过] 计算包和合成着色器校验")
    if "--desktop" not in sys.argv:
        return
    app = QApplication.instance() or QApplication([])
    view = SpatialView()
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(481, 351)
    view.show()
    QTest.qWait(100)
    assert view.backend == "rhi"
    cloud = CloudBlock.from_xyz("c", [[0., 0., 0.], [.1, -.13, 0.]], rgb=np.array([[0., 0., 1.], [1., 1., 0.]]))
    atoms = (atom("red", -.3, (1., 0., 0.)), atom("green", .3, (0., 1., 0.), angle=.4),
             atom("other", .61, (.8, .25, .1), angle=.71, x=-.21))
    view.set_config(point_size=24, color_mode="rgb")
    view.set_camera(replace(Camera(300, 300).view(1), target=(0., 0., 0.), span=(2., 2.)))
    view.set_scene(SpatialScene(clouds=(cloud,), gaussians=atoms))
    for n in range(5):
        view.set_camera(view.camera.orbit(12, -6))
        QTest.qWait(35)
    compare(view)
    view.resize(381, 400)
    QTest.qWait(100)
    compare(view)
    view.rebuild_surface()
    QTest.qWait(100)
    compare(view)
    pipeline = view._surface.gaussians.bins
    # 连续加载 32 个不可变块，扩容次数应按比例收敛。
    previous = pipeline.bindings_generation
    for count in range(1, 33):
        sequence = tuple(replace(atoms[i % 3], block_id=str(i)) for i in range(count))
        view.set_scene(SpatialScene(gaussians=sequence))
        view.grab()
        assert pipeline.count == count and pipeline.capacity >= count
    assert pipeline.bindings_generation-previous < 12
    view.set_scene(SpatialScene(clouds=(cloud,), gaussians=atoms))
    view.set_gaussian_policy(GaussianPolicy(record_limit=1))
    QTest.qWait(90)
    assert view.diagnostics()["gaussians"]["overflow"] and pipeline.records == 1
    view.set_gaussian_policy(GaussianPolicy())
    QTest.qWait(100)
    compare(view)
    rng = np.random.default_rng(279)
    n = 1430
    centers = np.column_stack((np.zeros((n, 2)), rng.uniform(-.5, .5, n)))
    dense = GaussianBlock("many", centers, np.full((n, 3), .004), np.tile([0., 0., 0., 1.], (n, 1)),
                          rng.uniform(.004, .2, n), rng.normal(0, .25, (n, 16, 3)))
    view.set_camera(replace(Camera(300, 300).view(1), target=(0., 0., 0.), span=(2., 2.)))
    view.set_scene(SpatialScene(gaussians=(dense,), clouds=(cloud,)))
    view.set_config(point_size=1)
    QTest.qWait(150)
    compare(view)
    info = view.diagnostics()["gaussians"]
    assert info["longest"] == n and info["V"] == n and not info["invalid"]
    view.set_camera(view.camera.pan(25, 35))
    QTest.qWait(100)
    assert info["uploaded_bytes"] == view.diagnostics()["gaussians"]["uploaded_bytes"]
    compare(view)
    # 256 段、末段不满、连续归并以及跨页同深度并列。
    for n in (255, 256, 257, 513, 2051, 8239):
        centers = np.column_stack((np.zeros((n, 2)), rng.integers(-25, 25, n)/50))
        blocks = tuple(GaussianBlock.from_rgb(str(i), part, np.full((len(part), 3), .004),
                                              np.tile([0., 0., 0., 1.], (len(part), 1)),
                                              rng.uniform(.004, .2, len(part)), rng.random((len(part), 3)))
                       for i, part in enumerate(np.array_split(centers, 3)))
        # 与参照使用相同的不透明几何。保留画面内独立点，避免启用仅外观模式的提示覆盖层。
        marker = CloudBlock.from_xyz("marker", [[.6, -.4, 0.]])
        view.set_scene(SpatialScene(gaussians=blocks, clouds=(marker,)))
        QTest.qWait(50)
        compare(view)
        reference = view.grab().toImage()
        for _ in range(3):
            view._surface.update()
            QTest.qWait(30)
            assert view.grab().toImage() == reference, ("同一相机排序不稳定", n)
    view.close()
    view.deleteLater()
    QTest.qWait(40)


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
