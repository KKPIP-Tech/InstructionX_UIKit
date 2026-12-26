# -*- coding: utf-8 -*-
"""验证压力输入的完整点数、采样节拍、最新快照、增量保序及可靠事件。"""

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

from tempfile import TemporaryDirectory
from time import perf_counter_ns

from InstructionX_UIKit.spatial import FrameMeta, RuntimePolicy
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_stream import MS, Stream, dynamic_scene, scan_ring


def fixed_parts(v):
    from InstructionX_UIKit.spatial import Entity, Joint, Pose, SpatialFrame, SpatialScene

    v.set_scene(SpatialScene(entities=(Entity("holder", pose=Pose((1, 0, 0))),
                                      Entity("static", parent="holder", pose=Pose((2, 0, 0))),
                                      Entity("joint", parent="static", joint=Joint("prismatic", (1, 0, 0))),
                                      Entity("payload", parent="joint", pose=Pose((0, 1, 0))))))
    saved = v._parts
    assert v.set_frame(SpatialFrame(FrameMeta(), 1, 0, joint_values={"joint": 3.}))
    assert saved[:2] == v._parts[:2] and saved[2] is not v._parts[2]
    assert np.allclose(v._parts[3].transform[:3, 3], (6, 1, 0))
    assert v.set_frame(SpatialFrame(FrameMeta(), 2, 0, part_poses={"holder": Pose((3., 0., 1.))}))
    assert np.allclose(v._parts[3].transform[:3, 3], (5, 1, 1))
    assert v.set_frame(SpatialFrame(FrameMeta(), 3, 0))
    assert saved[:2] == v._parts[:2]
    v.reset_stream()
    assert not v._fixed_parts


def matrix_batch():
    from types import SimpleNamespace
    from InstructionX_UIKit.spatial import Camera, FrameMeta, MeshAsset, SpatialScene, Entity, Pose, TransformTree
    from InstructionX_UIKit.spatial.mesh_gpu import _instances
    from InstructionX_UIKit.spatial.mesh import instance
    from InstructionX_UIKit.spatial.twin import _transform_parts

    offset = 1.e8
    mesh = MeshAsset("m", np.eye(3), [[0, 1, 2]])
    scene = SpatialScene(FrameMeta(), meshes=(mesh,), entities=tuple(
        Entity(str(i), mesh.mesh_id, pose=Pose((offset+i, 2, 3), (i, .3, .4, .5)), scale=.01+i*.002)
        for i in range(112)))
    parts = _transform_parts(scene, None, TransformTree(()), 0, {}, {})
    frame = SimpleNamespace(camera=Camera(2560, 1440, target=(offset+20, 1, 3)), middle=.2, far=120., selected="32")
    for y_up in (True, False):
        for zero in (True, False):
            buf = _instances(frame, parts, y_up, zero)
            for i, part in enumerate(parts):
                matrix, color, light = instance(frame, part)
                if not y_up:
                    matrix[1] *= -1
                if zero:
                    matrix[2] = .5*(matrix[2]+matrix[3])
                np.testing.assert_allclose(buf[i, :4], matrix.T, atol=1.e-7)
                np.testing.assert_allclose(buf[i, 4, :3], color)
                np.testing.assert_allclose(buf[i, 5, :3], light)


def point_uniforms():
    from types import SimpleNamespace
    from PySide6.QtCore import QSize
    from InstructionX_UIKit.spatial import Camera, CloudBlock, Pose
    from InstructionX_UIKit.spatial.render import CloudDraw, _visible_items, visible, camera_matrix, palette
    from InstructionX_UIKit.spatial.device import _point_params

    rng = np.random.default_rng(1024)
    cam = Camera(2560, 1440, target=(1e8, 3., -42.))
    items = tuple(CloudDraw.make(CloudBlock(str(i), rng.normal(size=(80, 3)),
                                           intensity=np.ones(80) if i % 2 else None),
                                 Pose((1e8+i*.4, 3., -42.), (i, 1., .1, .8)).matrix()) for i in range(88))
    assert _visible_items(cam, items, 2) == tuple(b for b in items if visible(cam, b.bounds, 2))
    frame = SimpleNamespace(camera=cam, clouds=items, middle=3., far=72., diameter=2., colors=palette(None),
                            height_range=(-60., 2.), intensity_range=(.1, .5))
    for y_up in (True, False):
        for zero in (True, False):
            for mode in ("height", "mono", "rgb", "intensity"):
                frame.mode = mode
                buf = _point_params(frame, QSize(3840, 2160), y_up, zero)
                for i, item in enumerate(items):
                    matrix = camera_matrix(cam, item.rotation, item.origin, frame.far, frame.middle)
                    if not y_up:
                        matrix[1] *= -1
                    if zero:
                        matrix[2] = .5*(matrix[2]+matrix[3])
                    np.testing.assert_allclose(buf[i, :4], matrix.T, atol=1.e-7)
                    assert buf[i, 5, 2] == {"mono": 2, "rgb": 2, "intensity": 1 if i % 2 else 2, "height": 0}[mode]


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    fixed_parts(v)
    matrix_batch()
    point_uniforms()
    v.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True))
    meta = FrameMeta(source="simulation", session="test")
    blocks, _ = Inputs("S1", limit=120000).static()
    scene = dynamic_scene(meta, blocks, robot=True)
    assert sum(len(b.xyz) for b in scene.clouds) == 120000
    assert np.array_equal(np.concatenate([b.xyz for b in scene.clouds]), np.concatenate([b.xyz for b in blocks]))
    assert len(scene.entities) == 112
    v.set_scene(scene)
    scans = scan_ring()
    start = perf_counter_ns()+25*MS
    stream = Stream(v.open_inbox(), scene, scans, start, start+300*MS)
    v.event_received.connect(stream.receive)
    stream.start()
    stream.join(timeout=5)
    assert not stream.is_alive()
    v.drain_inbox()
    assert v.frame.stamp_ns == start+290*MS and v.frame.scan_stamp_ns == start+200*MS
    assert v.frame.scans[0] is scans[2] and len(v._parts) == 112
    assert not v.diagnostics()["rejected"] and v.frame.revision == v.scene.revision
    assert v.scene.clouds[0].revision == v.frame.revision
    assert len(v.scene.clouds[0].xyz) == 50000
    with TemporaryDirectory() as name:
        report = stream.summary(Path(name))
        assert not report["issues"] and report["inbox"]["superseded"] >= 29
        assert (report["poses"], report["scans"], report["deltas"], report["received"]) == (30, 3, 2, 1)
    v.close()
    v.deleteLater()
    QTest.qWait(5)
    print("[通过] 动态负载、姿态与扫描的独立时间、地图增量、关节和告警")


if __name__ == "__main__":
    main()
