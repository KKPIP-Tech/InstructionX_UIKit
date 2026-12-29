# -*- coding: utf-8 -*-
"""点云分列上传的缺列、格式切换、分帧偏移、内存与像素对照。--desktop 验证 QRhi。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, CloudBlock, SpatialScene
from InstructionX_UIKit.spatial.device import _point_layout, _point_planes
from InstructionX_UIKit.spatial.render import point_colors, snapshot


def sliced():
    rng = np.random.default_rng(507)
    for rgb in (None, rng.random((31, 3)), rng.integers(0, 256, (31, 3), np.uint8)):
        for intensity in (None, rng.random(31), rng.integers(0, 1000, 31, np.uint16)):
            block = CloudBlock("a", rng.random((31, 3)), rgb=rgb, intensity=intensity)
            stride, color, strength = _point_layout(block)
            columns = [np.asarray(c, np.float32).tobytes() for c in (block.xyz, block.rgb, block.intensity)
                       if c is not None]
            full = b"".join(columns)
            assert len(full) == stride*31
            data = bytearray(len(full))
            for first in range(0, 31, 3):
                for offset, part in _point_planes(block, first, min(31, first+3), color, strength):
                    assert part.dtype == np.float32 and part.flags.c_contiguous
                    data[offset:offset+part.nbytes] = part.tobytes()
            assert full == data


def main():
    sliced()
    app = QApplication.instance() or QApplication([])
    v = SpatialView()
    v.setAttribute(Qt.WA_ShowWithoutActivating)
    v.setWindowFlags(v.windowFlags() | Qt.WindowStaysOnBottomHint | Qt.WindowDoesNotAcceptFocus)
    v.resize(540, 360)
    v.show()
    QTest.qWait(60)
    dpr = v.devicePixelRatioF()
    camera = Camera(v.width(), v.height()).view(1)
    v.set_camera(camera)
    xy = [(i*20+60.25, 113.25+20*(i % 4)) for i in range(13)]
    points = [camera.ground(x/dpr, y/dpr, 1.+i*.25) for i, (x, y) in enumerate(xy)]
    total = quad = 0
    for revision, (n, stride) in enumerate(((13, 28), (9, 12), (7, 16), (9, 24), (13, 16), (3, 28))):
        b = CloudBlock.from_xyz("changed", points[:n], revision=revision,
                                rgb=np.linspace(.1, .9, 3*n).reshape(n, 3) if stride >= 24 else None,
                                intensity=np.arange(n, dtype=np.uint16)*10 if stride in (16, 28) else None)
        v.set_scene(SpatialScene(clouds=(b,), revision=revision))
        total += n*stride
        for mode, diameter in (("intensity", 1.), ("height", 3.), ("rgb", 4.), ("mono", 2.)):
            v.set_config(color_mode=mode, point_size=diameter, intensity_range=(0., 120.))
            QTest.qWait(22)
            image = v.grab().toImage()
            frame = snapshot(v)
            expected = point_colors(frame, frame.clouds[0], np.arange(n)).astype(float)
            actual = [image.pixelColor(int(x), int(y)).getRgb()[:3] for x, y in xy[:n]]
            np.testing.assert_allclose(actual, expected, atol=1.)
            if diameter > 1:
                quad = 32
            if "--desktop" in sys.argv:
                d = v.diagnostics()
                assert v.backend == "rhi" and d["uploaded_bytes"] == total, d
                assert d["resident_blocks"] == 1 and d["resident_bytes"] == 13*28+176+quad
    v.close()
    v.deleteLater()
    QTest.qWait(10)
    print("[通过] 缺列、整数属性、局部上传、同标识替换、属性切换与两种点径")


if __name__ == "__main__":
    from tests.perf.qt_window_check import checked_callbacks

    with checked_callbacks():
        main()
    if "--desktop" not in sys.argv:
        print("[跳过] 使用实际图形设备核对空间视图需要 --desktop")
