# -*- coding: utf-8 -*-
"""临时 PLY 与可选本地藏品。一个解码器覆盖文件与分页，不联网。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from tempfile import TemporaryDirectory
import numpy as np

from demo.pages import spatial_gallery as gallery
from demo.pages.spatial_data import DATA


def fixture(path, n=32):
    rows = np.zeros((n, len(gallery._COLUMNS)), dtype="<f4")
    rows[:, 1] = .1
    rows[:, 2] = .2
    rows[:, 0] = np.linspace(-.4, .4, n)
    rows[:, 10:13] = -5.
    rows[:, 13] = 1.
    header = f"ply\nformat binary_little_endian 1.0\nelement vertex {n}\n"
    header += "".join(f"property float {key}\n" for key in gallery._COLUMNS)
    path.write_bytes((header+"end_header\n").encode()+rows.tobytes())


def main():
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        assert not gallery.sources(folder)
        a, b = folder/"15.ply", folder/gallery.FILE
        fixture(a)
        fixture(b, 64)
        paths = gallery.sources(folder)
        assert paths == (b, a)
        s = gallery.gallery(paths, cancelled=lambda: False)
        assert s.index.count == 96
        block = s.read(s.index.blocks[1])
        assert np.allclose(block.centers[:, 1:], [.2, -.1])
        assert np.allclose(block.opacity, .5) and np.allclose(block.scales, np.exp(-5.))
        assert np.allclose(block.rotations[0], [-np.sqrt(.5), 0, 0, np.sqrt(.5)])
        assert block.origin[0] == -1.7
        a.write_bytes(a.read_bytes()[:-1])
        with np.testing.assert_raises(ValueError):
            gallery.load(a)
        with np.testing.assert_raises(ValueError):
            gallery.count(a)
        with np.testing.assert_raises(InterruptedError):
            gallery.gallery(paths, cancelled=lambda: True)
    print("[通过] PLY 列约定、朝向、透明度、尺度、取消、缺失及截断处理")
    paths = gallery.sources(Path(os.getenv("UIKIT_SPATIAL_DATA", DATA)))
    if not paths:
        print("[跳过] 未找到本地 PLY，未核对公开藏品")
    else:
        s = gallery.gallery(paths, cancelled=lambda: False)
        assert set(s.paths) == {path.stem for path in paths}
        assert set(s.index.by_id) == set(s.paths)
        count = 0
        for b in s.index.blocks if "--full" in sys.argv else s.index.blocks[:1]:
            block = s.read(b)
            assert block.block_id == b.block_id and block.origin == b.origin
            assert len(block.centers) == b.count and block.degree == 0
            assert np.all(np.asarray(block.bounds[0]) >= b.bounds[0]), b.block_id
            assert np.all(np.asarray(block.bounds[1]) <= b.bounds[1]), b.block_id
            count += len(block.centers)
        if "--full" in sys.argv:
            assert count == s.index.count
        elif len(paths) > 1:
            print("[跳过] 外部 PLY 仅解码首件，使用 --full 读取其余藏品")
        print(f"[通过] {len(paths)} 份公开文件，共 {s.index.count:,} 条索引，完整解码 {count:,} 个高斯")


if __name__ == "__main__":
    main()
