# -*- coding: utf-8 -*-
"""空目录、小型格式样本与本地公开站点。禁止自动联网。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from demo.pages.spatial_data import DATA, STAIRS, sources, read_sequence, scan_blocks


def fixtures(path, malformed=False):
    archive = path/(STAIRS+".zip")
    matrices = np.vstack([np.eye(4).reshape(16), np.eye(4).reshape(16)])
    matrices[1, 3] = 2
    poses = "\n".join(f"{i}, {20+2*i}, " + ", ".join(map(str, v)) for i, v in enumerate(matrices))
    with ZipFile(archive, "w") as f:
        f.writestr(STAIRS+"/leica/pose_scanner_leica.csv", "poseId,timestamp,positions\n"+poses)
        f.writestr(STAIRS+"/vtk/globalMap.vtk", "POINTS 3 float\n0 0 1\n1 0 2\n2 1 3\nVERTICES 0\n")
        for i in range(2):
            f.writestr(STAIRS+f"/csv_global/PointCloud{i}.csv",
                       "Time_in_sec,x,y,z,Intensities,2DscanId,Points\n1,1,2,3,0,7,0\n"
                       + ("4,5" if malformed else "1.5,2,3,4,10,8,1\n"))
    return archive


def main():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        (root/(STAIRS+".zip.part")).touch()
        assert sources(root) == ()
        p = fixtures(root)
        assert sources(root) == (p,)
        preview = read_sequence(p)
        assert preview.count == 3 and preview.positions[1, 0, 3] == 2
        assert preview.times.tolist() == [0., 2.]
        full = read_sequence(p, full=True)
        assert full.count == 4 and full.scans == (0, 1)
        assert full.clouds[0].intensity.tolist() == [0., 1.]
        assert full.clouds[0].time_offset_ns.tolist() == [0, 500000000]
        with np.testing.assert_raises(InterruptedError):
            read_sequence(p, full=True, cancelled=lambda: True)
        fixtures(root, malformed=True)
        with np.testing.assert_raises(ValueError):
            read_sequence(p, full=True)
    print("[通过] 断网、空目录、ZIP、测站、全量、坏文件与取消")
    paths = sources(Path(os.getenv("UIKIT_SPATIAL_DATA", DATA)))
    if not paths:
        print("[跳过] 未找到本地激光测站，未核对外部点云")
    for p in paths:
        s = read_sequence(p)
        assert s.count > 0 and len(s.positions) == len(s.scans) == len(s.times) > 0
        scan = scan_blocks(p, s.scans[0])
        assert scan and all(len(b.xyz) for b in scan)
        print(f"[通过] 本地 {p.name}，地图 {s.count:,} 点，{len(s.times)} 个测站")
        if "--full" in sys.argv:
            full = read_sequence(p, full=True)
            assert full.scans == s.scans and full.count >= len(full.scans)
            print(f"[通过] 逐站完整读取 {full.count:,} 点")
        else:
            print("[跳过] 外部点云仅核对总图与首站，使用 --full 逐站读取")


if __name__ == "__main__":
    main()
