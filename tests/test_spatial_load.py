# -*- coding: utf-8 -*-
"""验证磁盘压力页在近场、跨区与父级精度回退下可追溯。"""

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
from InstructionX_UIKit.spatial import Camera
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_pages import FilePages, page_camera, SAMPLE_STEP


def main():
    camera = Camera(2560, 1440)
    with TemporaryDirectory() as tmp:
        src = Inputs("L2", limit=2*65536+137)
        pages = FilePages(src, tmp)
        index = pages.index
        assert index.count == src.count and len(index.roots) == 3
        for key in index.roots:
            parent = pages.read(index.by_id[key])
            child = pages.read(index.by_id[index.children[key][0]])
            assert np.allclose(parent.world_xyz(), child.world_xyz()[::SAMPLE_STEP])
            assert list(parent.source_ids) == [child.source_id(i) for i in range(0, len(child.xyz), SAMPLE_STEP)]
        a, b = page_camera(camera, "L2-near", 3.), page_camera(camera, "L2-cross", 2.)
        assert a != b and b.target[0] > 30
        assert page_camera(camera, "L2-near", 0.) == page_camera(camera, "L2-near", 60.)
    print("[通过] 磁盘粗层、原始点、偏移追溯和两条压力路径")


if __name__ == "__main__":
    main()
