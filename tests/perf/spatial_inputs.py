# -*- coding: utf-8 -*-
"""空间视图的可复现压力输入。源文件可选，默认不联网，不将几何或缓存写入仓库。"""

from __future__ import annotations

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
from time import monotonic
from uuid import uuid4

import numpy as np

from InstructionX_UIKit.spatial import CloudBlock, Entity, GaussianBlock, Joint, MeshAsset, Pose, Sensor

ROWS = 65536
COUNTS = {"S1": 5_000_000, "L1": 10_000_000, "L2": 50_000_000, "G1": 10_000_000,
          "G2-30": 30_000_000, "G2-50": 50_000_000}
HASHES = {
    "S1": "555db82a527a0ad51d1f282b164d04bc23345adcc5b7b4e1995eb8005854d6f5",
    "L1": "1105af81da59cde5414f2eb8d175895f3a43d0aa29cc3ac2d2db617480e9feb1",
    "L2": "fcb9ddf35466a288ea9cdec70e41f6ddfe91afd6c055b1bf07a9c2f7f1344faf",
    "G1": "ade648ed8da82269eff57fc695f30599f4870d6e767c559291acef29c40db5cb",
    "G2-30": "e69b97329619a71250713e80e915c961c68c4e7c77d6fce76a3e39d089dd5fa6",
    "G2-50": "36ed39b7455bfa6c9fcd647efc8efde69276a930d29b1e20fd7da562a36385b8",
}
CACHE = Path("temp/spatial-evidence/inputs")


def workload():
    """外部清单只读取数值条件，防止套用其他平台、旧分支或低于基准的参数。"""
    path = os.getenv("UIKIT_SPATIAL_WORKLOADS")
    if not path:
        return {"source": "builtin", "seed": 2507}
    data = Path(path).read_bytes()
    spec = json.loads(data)
    base = spec["proposed_baseline"]
    scenes = {record["id"]: record for record in base["scenarios"]+spec["extended_proposals"]["scenarios"]}
    actual = {key: scenes[key]["n"] for key in COUNTS if key != "S1"}
    actual["S1"] = scenes["S1"]["static_points"]
    if (actual != COUNTS or base["seed"] != 2507 or base["point_diameter_physical_px"] != 2
            or spec["repository_gates"]["heavy_viewport_physical_px"] != [3840, 2160]
            or scenes["S2"]["scan_points_per_frame"] != 120_000 or scenes["S2"]["pose_hz"] != 100
            or scenes["S2"]["scan_hz"] != 10 or scenes["S2"]["changed_points_per_delta"] != 50000
            or scenes["S2"]["delta_hz"] != 5 or scenes["S2"]["loop_closure_s"] != 37
            or scenes["S3"]["robot_triangles"] != 200_000 or scenes["S3"]["instance_count"] != 100
            or scenes["G1"]["k_mean_target"] != 4 or scenes["G2-50"]["k_mean_target"] != 12):
        raise ValueError("输入清单与当前压力场景不符")
    return {"source": "handoff", "seed": base["seed"], "sha256": sha256(data).hexdigest(),
            "revision": spec["revision"]}


def seed_cloud():
    """有本地交接参考点时逐字节复现。无样本时创建独立的分区结构，明确标记来源。"""
    path = os.getenv("UIKIT_SPATIAL_REFERENCE")
    if path and Path(path).is_file():
        with np.load(path, allow_pickle=False) as source:
            points = np.column_stack((source["xyz"], source["intensity"]))
        if (points.ndim != 2 or points.shape[1] != 4 or points.dtype != np.float32
                or not np.isfinite(points).all()):
            raise ValueError("无效的参考点")
        return points, "reference"
    rng = np.random.default_rng(2507)
    xyz = rng.uniform((-10, -6.8, 0), (10, 6.8, 4), (60_000, 3))
    xyz[::3, 2] = 0
    xyz[1::3, 0] = np.rint(xyz[1::3, 0]/2)*2
    xyz[2::3, 2] = np.rint(xyz[2::3, 2]*2)/2
    return np.column_stack((xyz, rng.random(len(xyz)))).astype(np.float32), "generated"


class Inputs:
    """随机访问不改变随机序列。每次最多生成一个 65,536 行的块。"""

    def __init__(self, case, *, limit=None):
        self.case = case
        self.count = COUNTS[case] if limit is None else min(limit, COUNTS[case])
        if self.count <= 0:
            raise ValueError("点数必须为正数")
        self.gs = case.startswith("G")
        self.stride = 59 if self.gs else 4
        self.paged = self.gs or case == "L2"
        self.spec = workload()
        data, self.source = seed_cloud()
        self.source_hash = sha256(data.tobytes()).hexdigest()
        col = np.clip(((data[:, 0]+10)/5).astype(int), 0, 3)
        row = np.clip(((data[:, 1]+7)/4.67).astype(int), 0, 2)
        self.zones = tuple(data[col+4*row == i] for i in range(12))
        if not all(map(len, self.zones)):
            raise ValueError("参考点缺少空间分区")

    def __len__(self):
        return (self.count+ROWS-1)//ROWS

    def generate(self, i):
        if not 0 <= i < len(self):
            raise IndexError(i)
        rng = np.random.Generator(np.random.PCG64([self.spec["seed"], i]))
        zone = self.zones[i % len(self.zones)]
        points = zone[rng.integers(len(zone), size=ROWS)]
        out = np.empty((ROWS, self.stride), "<f4")
        out[:, :3] = points[:, :3]+rng.uniform(-.018, .018, (ROWS, 3))
        if self.paged:
            y, x = divmod((i//12) % 25, 5)
            out[:, 0] += 23*(x-2)
            out[:, 1] += 16*(y-2)
        if self.gs:
            out[:, 3:6] = rng.uniform(.006, .036, (ROWS, 3))
            out[:, 6:8] = 0
            angle = rng.uniform(0, np.pi, ROWS)
            out[:, 8] = np.sin(angle)
            out[:, 9] = np.cos(angle)
            out[:, 10] = rng.uniform(.12, .85, ROWS)
            out[:, 11:14] = (points[:, 3:4]-.5)/.28209479177387814
            out[:, 14:] = rng.uniform(-.02, .02, (ROWS, 45))
        else:
            out[:, 3] = points[:, 3]
        return out[:self.count-i*ROWS]

    def block(self, i, rows=None):
        rows = self.generate(i) if rows is None else rows
        key = f"{self.case}-{i:04d}"
        if not self.gs:
            return CloudBlock.from_xyz(key, rows[:, :3], intensity=rows[:, 3], source_offset=i*ROWS)
        center = rows[0, :3].astype(float)
        return GaussianBlock(key, rows[:, :3]-center, rows[:, 3:6], rows[:, 6:10], rows[:, 10],
                             rows[:, 11:].reshape(-1, 16, 3), origin=center)

    def check(self, digest):
        full = self.count == COUNTS[self.case] and self.source == "reference"
        if full and digest != HASHES[self.case]:
            raise ValueError(f"{self.case} 合成矩阵与交接摘要不一致 {digest}")
        return full

    def static(self):
        if self.paged:
            raise ValueError("大场景必须逐块读取")
        digest = sha256()
        blocks = []
        for i in range(len(self)):
            rows = self.generate(i)
            digest.update(rows)
            blocks.append(self.block(i, rows))
        self.check(digest.hexdigest())
        return tuple(blocks), digest.hexdigest()

    def stage(self, root=CACHE):
        """流式落盘，保存每块摘要及边界。单块校验后才可进入测量。"""
        root = Path(root)/f"{self.case}-{self.count}-{self.source_hash[:16]}"
        root.mkdir(parents=True, exist_ok=True)
        manifest = root/"index.json"
        if manifest.is_file():
            old = json.loads(manifest.read_bytes())
            if (old["source_sha256"] == self.source_hash and old["n"] == self.count
                    and len(old["blocks"]) == len(self)
                    and all((root/f"{i}.bin").is_file() for i in range(len(self)))):
                self.check(old["sha256"])
                return root, old
        started = monotonic()
        records = []
        digest = sha256()
        for i in range(len(self)):
            data = self.generate(i)
            if not np.isfinite(data).all():
                raise ValueError("输入存在非有限值")
            digest.update(data)
            pad = .15 if self.gs else .0001
            xyz = data[:, :3].astype(float)
            lo = (xyz.min(axis=0)-pad).tolist()
            hi = (xyz.max(axis=0)+pad).tolist()
            records.append(dict(size=len(data), sha256=sha256(data).hexdigest(), bounds=[lo, hi]))
            temp = root/(uuid4().hex+".part")
            data.tofile(temp)
            temp.replace(root/f"{i}.bin")
        info = dict(case=self.case, n=self.count, source=self.source, source_sha256=self.source_hash,
                    sha256=digest.hexdigest(), verified=self.check(digest.hexdigest()),
                    bytes=self.count*4*self.stride, blocks=records, seconds=monotonic()-started)
        tmp = root/(uuid4().hex+".part")
        tmp.write_text(json.dumps(info), encoding="utf-8")
        tmp.replace(manifest)
        return root, info

    def read(self, root, record, i):
        data = np.fromfile(root/f"{i}.bin", dtype="<f4")
        if data.size != record["size"]*self.stride or sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"缓存块损坏 {i}")
        return data.reshape(-1, self.stride)


def torus(key, length, width, radius):
    """闭合索引曲面，两个方向均有连续法线。每个单元精确贡献两个三角形。"""
    u = np.arange(length)[:, None]*(2*np.pi/length)
    v = np.arange(width)[None, :]*(2*np.pi/width)
    ring = radius*(.72+.28*np.cos(v))
    xyz = np.broadcast_arrays(ring*np.cos(u), ring*np.sin(u), .28*radius*np.sin(v))
    ids = np.arange(length*width, dtype=np.uint32).reshape(length, width)
    east = np.roll(ids, -1, axis=0)
    north = np.roll(ids, -1, axis=1)
    corner = np.roll(east, -1, axis=1)
    triangles = np.stack((ids, east, north, east, corner, north), axis=-1).reshape(-1, 3)
    return MeshAsset(key, np.column_stack([x.ravel() for x in xyz]), triangles)


def twin():
    """12 个运动部件共 20 万面，额外 100 个复用 2,000 面资产的静态实例。"""
    assets = (torus("body", 120, 100, .34), torus("joint", 100, 80, .13),
              torus("station", 40, 25, .15))
    parts = [Entity("base", "body", tracked=True, sensor=Sensor(1.5, 1.2))]
    for i in range(11):
        pose = Pose(((i % 3-1)*.24, (i//3-1.5)*.19, .08*(i % 4)))
        parts.append(Entity(f"joint{i}", "joint", parent="base", pose=pose, joint=Joint("revolute", (1, 0, 0))))
    for i in range(100):
        xyz = ((i % 10-4.5)*1.54, (i//10-4.5)*1.17, .45)
        parts.append(Entity(f"station{i}", "station", pose=Pose(xyz)))
    return assets, tuple(parts)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=COUNTS, nargs="+")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--root", type=Path, default=CACHE)
    args = parser.parse_args()
    for case in args.case:
        source = Inputs(case, limit=args.limit)
        if not source.paged:
            blocks, digest = source.static()
            print(case, source.source, len(blocks), source.count, digest, flush=True)
            del blocks
        else:
            root, meta = source.stage(args.root)
            print(case, source.source, root, meta["n"], meta["seconds"], meta["sha256"], flush=True)


if __name__ == "__main__":
    main()
