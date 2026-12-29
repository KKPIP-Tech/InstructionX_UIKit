# -*- coding: utf-8 -*-
"""有界的实时消息和不同时间域下的状态。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import replace
from tests._worker import in_worker
import numpy as np

from InstructionX_UIKit.spatial import (
    FrameMeta, Pose, RuntimePolicy, Route, SceneDelta, SpatialFrame, SpatialInbox, SpatialEvent,
)
from InstructionX_UIKit.spatial.stream import source_state


def main():
    meta = FrameMeta(source="source", session="test")
    start = SpatialFrame(meta, 0, 0, pose=Pose())
    q = SpatialInbox(start.scope, capacity=2)
    e = SpatialEvent("source", "test", 0, 4, "alert", {"x": [1]})
    assert e.payload["x"] == (1,) and q.publish(e) and not q.publish(e)
    assert q.publish(SceneDelta(0, 1, 0, meta))

    def publish():
        for stamp in range(1000):
            accepted = q.publish(replace(start, stamp_ns=stamp))
            assert accepted, stamp

    in_worker(publish)
    assert q.status()["superseded"] == 999
    assert q.publish(replace(e, sequence=5))
    assert not q.publish(replace(e, sequence=6))
    assert not q.publish(replace(start, epoch=1))
    frame, patches, events, conflicts = q.drain()
    assert frame.stamp_ns == 999 and len(patches) == 1 and [x.sequence for x in events] == [4, 5]
    assert conflicts == ("event",)
    assert not q.publish(start) and not q.publish(SceneDelta(2, 3, 4, meta))
    assert q.status()["overflow"] == ("event", "map")
    q.close()
    assert not q.publish(replace(start, stamp_ns=2000))
    p = RuntimePolicy(pose_age_ns=50)
    state = source_state(start, "pose", p, 30, 100, 100)
    assert state.current and state.age_ns is None and state.received_age_ns == 70
    p = replace(p, synchronized=True)
    assert source_state(start, "pose", p, 0, 51, 51).quality == "stale"
    assert source_state(start, "scan", p, 0, 51, 51).quality == "missing"
    assert source_state(start, "pose", p, 0, 51, -1).quality == "invalid"
    ttl = replace(start, meta=replace(meta, ttl_s=.1))
    assert source_state(ttl, "pose", p, 0, 100_000_000, 2).reason == "ttl"
    route = Route("r", [[1, 2, 3], [4, 5, 6]], stamps_ns=[5, 7])
    assert np.allclose(route.at(6), [2.5, 3.5, 4.5]) and route.at(9) is None
    print("[通过] 后台发布、过载、迟包、分通道时钟及不外推路径")


if __name__ == "__main__":
    main()
