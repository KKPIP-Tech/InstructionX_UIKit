# -*- coding: utf-8 -*-
"""Demo 专用的 ETH 激光扫描读取器。只读用户已下载的本地 ZIP 或同名目录。"""

from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np

from InstructionX_UIKit.spatial import CloudBlock

DATA = Path(__file__).resolve().parents[2] / "data" / "spatial"
DOWNLOAD = "https://www.research-collection.ethz.ch/items/100a8c95-7d38-4e80-a3ce-0e211153a22b"
STAIRS = "stairs_26-Aug-2011-14_26_14"
DIRECT = "https://www.research-collection.ethz.ch/bitstreams/745b3beb-5294-4914-b7b6-b7a749d12634/download"
_SCENES = ("stairs_", "ETH_hauptgebaude_", "apartment_", "gazebo_", "wood_", "plain_")


@dataclass(frozen=True)
class Sequence:
    name: str
    clouds: tuple[CloudBlock, ...]
    positions: np.ndarray
    times: np.ndarray
    scans: tuple[int, ...]
    bounds: tuple
    full: bool

    @property
    def count(self):
        return sum(len(b.xyz) for b in self.clouds)


def sources(root=DATA):
    """只收录完整文件名。下载器可使用 .part 后缀避免误读。"""
    root = Path(root)
    if not root.is_dir():
        return ()
    paths = {}
    for item in sorted(root.iterdir()):
        if not item.name.startswith(_SCENES):
            continue
        if item.is_file() and item.suffix.lower() == ".zip":
            paths[item.stem] = item
        elif item.is_dir():
            paths.setdefault(item.name, item)
    return tuple(paths[k] for k in sorted(paths, key=lambda k: (k != STAIRS, k)))


class _Files:
    """限制单个成员体积，不解压目录，不执行归档内附带的其他内容。"""

    def __init__(self, path):
        self.path = Path(path)
        self.zip = ZipFile(self.path) if self.path.is_file() else None
        self.prefix = self.path.stem + "/"
        if self.zip:
            self.names = {key[len(self.prefix):] for key in self.zip.namelist()
                          if key.startswith(self.prefix)}
        else:
            self.names = {str(key.relative_to(self.path).as_posix()) for directory in
                          ("leica", "csv_global", "vtk") for key in (self.path / directory).glob("*")}

    def read(self, key, limit):
        if key not in self.names:
            raise ValueError(f"缺少文件 {key}")
        if self.zip is not None:
            info = self.zip.getinfo(self.prefix+key)
            if info.file_size > limit:
                raise ValueError(key)
            return self.zip.read(info)
        file = self.path / key
        if file.stat().st_size > limit or not file.resolve().is_relative_to(self.path.resolve()):
            raise ValueError(key)
        return file.read_bytes()

    def close(self):
        if self.zip:
            self.zip.close()


def _poses(files):
    table = np.loadtxt(io.BytesIO(files.read("leica/pose_scanner_leica.csv", 4 << 20)),
                       delimiter=",", skiprows=1, ndmin=2)
    if (not table.size or table.shape[1] != 18 or not np.isfinite(table).all()
            or (np.diff(table[:, 1]) < 0).any() or len(np.unique(table[:, 0])) != len(table)):
        raise ValueError("位姿表无效")
    matrices = table[:, 2:].reshape(-1, 4, 4)
    if not np.allclose(matrices[:, 3, :], (0., 0., 0., 1.), atol=1e-5):
        raise ValueError("位姿不是齐次变换")
    return matrices, table[:, 1]-table[0, 1], tuple(map(int, table[:, 0]))


def _overview(files):
    raw = io.BytesIO(files.read("vtk/globalMap.vtk", 768 << 20))
    for _ in range(32):
        line = raw.readline(512).strip()
        if line.startswith(b"POINTS "):
            n = int(line.split()[1])
            if not 0 < n <= 20_000_000:
                raise ValueError("点数越界")
            coordinates = raw.read().partition(b"\nVERTICES")[0].partition(b"\nPOINT_DATA")[0]
            xyz = np.fromstring(coordinates.decode("ascii"), sep=" ", count=n*3)
            if xyz.size != n*3 or not np.isfinite(xyz).all():
                raise ValueError("地图缺少完整坐标")
            return xyz.reshape(n, 3)
    raise ValueError("地图缺少顶点")


def _scan(files, index):
    raw = files.read(f"csv_global/PointCloud{index}.csv", 128 << 20)
    titles, _, content = raw.partition(b"\n")
    if [t.strip().lower() for t in titles.split(b",")][1:4] != [b"x", b"y", b"z"]:
        raise ValueError("扫描列与预期不符")
    rows = np.fromstring(content.replace(b"\n", b",").rstrip(b", \r"), sep=",")
    if rows.size == 0 or rows.size % 7 or not np.isfinite(rows).all():
        raise ValueError("扫描文件不完整")
    return rows.reshape(-1, 7)


def _blocks(name, xyz, attributes, *, layer="cloud"):
    for offset in range(0, len(xyz), 65536):
        sl = slice(offset, offset+65536)
        yield CloudBlock.from_xyz(f"{name}/{offset}", xyz[sl], revision=1, source_offset=offset,
                                  layer=layer, **{k: v[sl] for k, v in attributes.items()})


def scan_blocks(path, index, *, layer="scan"):
    """按采集 ID 使用已配准的全局坐标，不将不同仪器的墙钟时间相减。"""
    files = _Files(path)
    try:
        rows = _scan(files, index)
        attrs = {"ring": rows[:, 5].astype(np.int32),
                 "time_offset_ns": np.rint((rows[:, 0] - rows[0, 0])*1e9).astype(np.int64)}
        strength = rows[:, 4]
        if strength.min() >= 0 and strength.max() > strength.min():
            attrs["intensity"] = ((strength-strength.min())/np.ptp(strength)).astype(np.float32)
        return tuple(_blocks(str(index), rows[:, 1:4], attrs, layer=layer))
    finally:
        files.close()


def read_sequence(path, *, full=False, cancelled=None):
    """概览用作者给出的融合图，全量模式逐站读取原始配准点。"""
    files = _Files(path)
    try:
        positions, times, ids = _poses(files)
        if not full:
            xyz = _overview(files)
            blocks = tuple(_blocks("overview", xyz, {}))
        else:
            items = []
            for i in ids:
                if cancelled and cancelled():
                    raise InterruptedError()
                items.extend(scan_blocks(path, i, layer="cloud"))
            blocks = tuple(items)
        if not blocks:
            raise ValueError("点云为空")
        # 仅决定初始相机和高度色带，保留所有极远点，全图按钮仍能查看完整范围。
        probe = np.vstack([b.xyz[::max(1, len(b.xyz)//1500)] + np.asarray(b.origin) for b in blocks])
        lo, hi = np.percentile(probe, [1., 99.], axis=0)
        lo = np.minimum(lo, positions[:, :3, 3].min(axis=0))
        hi = np.maximum(hi, positions[:, :3, 3].max(axis=0))
        return Sequence(Path(path).stem, blocks, positions, times, ids, (lo, hi), full)
    finally:
        files.close()
