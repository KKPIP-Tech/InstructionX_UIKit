# -*- coding: utf-8 -*-
"""高斯压力证据对应真实帧，不能把不同帧的可见量和平均覆盖拼成达标。"""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from tempfile import TemporaryDirectory

from InstructionX_UIKit.spatial import Camera
from tests.perf.spatial_gaussians import GAUSSIANS, gaussian_camera, gaussian_report


def sample(version, v, k, *, generation=2, holes=0):
    data = dict(version=version, contribution_version=version, generation=generation,
                display_ns=version*100, physical=(32, 16), tile_histogram=(0,)+(0,)*31+(2,),
                overflow=False, invalid=False, gs_error=None, N=30_000_000, R=5_000_000,
                V=v, K=k, contributions=1, longest=k//2, temporary_bytes=12,
                device_bytes=20, gs_upload=5, holes=holes, exhausted=False, failures=0, path="compute")
    return data


def report(directory, entries, case="G2-30", shown=None):
    path = directory/str(len(tuple(directory.iterdir())))
    path.mkdir()
    rows = [dict(targets={"spatial": dict(state=a)}) for a in entries]
    result = gaussian_report(path, case, rows, entries if shown is None else shown)
    assert (path/"tile_histogram.csv").is_file()
    return result


def main():
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        a, b, c = (sample(1, 2_000_000, 20_000_000), sample(2, 1_000_000, 12_000_000),
                   sample(3, 2_000_000, 24_000_000))
        assert report(path, [a, b])["issues"]
        assert not report(path, [a, b], "R1+G1")["issues"]
        assert report(path, [a, b, c], "R1+G2-30")["covered"] == 1
        assert report(path, [dict(c, overflow=True)])["hazards"] == [3]
        assert report(path, [dict(c, holes=1)])["incomplete"] == 1
        assert report(path, [c], shown=[dict(c, generation=3)])["unknown"] == 1
        later = dict(c, version=4)
        assert report(path, [later], shown=[c])["covered"] == 1
        assert report(path, [later])["unknown"] == 1
    for name in GAUSSIANS:
        home = Camera(2560, 1440)
        assert gaussian_camera(home, name, 0) == gaussian_camera(home, "R1+"+name, 60)
        assert gaussian_camera(home, name, 22).zoom > 1.7
        assert gaussian_camera(home, name, 35).basis[0][0] < 0
    print("[通过] 独立和混合高斯场景、设备代、延迟回读、缺块与同帧压力覆盖")


if __name__ == "__main__":
    main()
