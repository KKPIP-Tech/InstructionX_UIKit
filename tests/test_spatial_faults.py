# -*- coding: utf-8 -*-
"""不依赖真实数据检查积压、断流和冻结窗口的证据归属。"""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))



from tempfile import TemporaryDirectory
from tests.perf.spatial_faults import Faults
from tests.perf.spatial_freshness import NS, MS
from tests.perf.spatial_stream import Stream
from InstructionX_UIKit.spatial import CloudBlock, FrameMeta, SpatialInbox, SpatialScene
import numpy as np


def schedule():
    import tests.perf.spatial_stream as source
    cloud = CloudBlock("map", np.zeros((50_000, 3)))
    scene = SpatialScene(FrameMeta(source="fault", session="test"), clouds=(cloud,))
    inbox = SpatialInbox(scene.scope)
    worker = Stream(inbox, scene, (cloud,), NS, 7*NS, fault=True)
    old, wait = source.now, source.sleep
    cursor = [NS]
    source.now = lambda: cursor[0]
    def advance(seconds):
        cursor[0] += round(seconds*NS)
    source.sleep = advance
    try:
        worker.produce()
    finally:
        source.now, source.sleep = old, wait
    frame, deltas, events, faults = inbox.drain()
    assert not faults and frame.revision == deltas[-1].revision
    for event in events:
        worker.receive(event)
    assert sum(i.get("drop") == "loss" for i in worker.log) == 50
    assert sum(i.get("delay_ns") == 250*MS for i in worker.log) == 100
    for i in worker.log:
        if i.get("delay_ns"):
            assert i["published_ns"]-i["sample_ns"] == 250*MS
    with TemporaryDirectory() as tmp:
        result = worker.summary(Path(tmp))
        assert not result["issues"] and result["received"] == result["alerts"]


def main():
    schedule()
    faults = Faults.__new__(Faults)
    faults.start = NS
    def sample(ms, age, stale):
        t = NS+ms*MS
        return dict(display_ns=t, pose_ns=t-age*MS, pose_quality="stale" if stale else "valid")
    frames = [sample(ms, age, age > 80) for ms, age in (
        (1550, 250), (2300, 20), (4160, 170), (4410, 420), (4590, 20),
        (6130, 130), (6550, 30), (7590, 20), (9430, 10))]
    with TemporaryDirectory() as tmp:
        assert not faults.displayed(Path(tmp), frames)["issues"]
    frames[3]["pose_ns"] += 20*MS
    with TemporaryDirectory() as tmp:
        assert faults.displayed(Path(tmp), frames)["issues"]
    print("[通过] 仿真时钟、积压、断流、冻结与恢复证据")


if __name__ == "__main__":
    main()
