# -*- coding: utf-8 -*-
"""独立阶段数据的同步边界、清理、异常和计时归属。"""

from pathlib import Path
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from itertools import count
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QRhi
from PySide6.QtCore import QByteArray

from InstructionX_UIKit.spatial import bins_gpu
from tests.perf.spatial_stages import boundaries, summarize


class Device:
    def __init__(self):
        self.count = 0

    def nextResourceUpdateBatch(self):
        return self

    def readBackBuffer(self, counters, offset, size, result):
        assert counters is Gpu.counters and offset == 0 and size == 4
        self.result = result

    def resourceUpdate(self, batch):
        assert batch is self
        self.result.data = QByteArray(b"1234")

    def finish(self):
        self.count += 1
        return QRhi.FrameOpResult.FrameOpSuccess


class Sort:
    sort = (object(), object())

    def dispatch(self, cb):
        bins_gpu._run(cb, None, object(), 1)
        bins_gpu._run(cb, *self.sort, 1)
        bins_gpu._run(cb, None, object(), 1)


class Gpu:
    counters = object()

    def __init__(self):
        self.bins = Sort()
        self.status = dict(overflow=False, invalid=False, V=10, K=20, longest=3, contributions=13)

    def dispatch(self, d, cb, version):
        self.bins.dispatch(cb)
        self.status["contribution_version"] = version

    def _observe(self):
        pass


def main():
    rows = []
    gs = Gpu()
    d = Device()
    run = bins_gpu._run
    with patch.object(bins_gpu, "_run", lambda *args: None):
        with patch("tests.perf.spatial_stages.now", side_effect=count(step=100)):
            with boundaries(gs, rows):
                gs.dispatch(d, d, 10)
                gs.dispatch(d, d, 11)
    assert d.count == 8 and len(rows) == 2
    assert "dispatch" not in vars(gs) and "dispatch" not in vars(gs.bins) and bins_gpu._run is run
    result = summarize(rows)
    assert not result["presentation"] and result["synchronized"] and not result["gpu_timestamp"]
    assert result["timing"]["combined"]["p95_ms"] == .0003
    for values in ([], [dict(rows[0], combined=301)], [dict(rows[0], V=0)], [dict(rows[0], sort=-10, combined=190)]):
        with np.testing.assert_raises(ValueError):
            summarize(values)
    with np.testing.assert_raises(RuntimeError):
        with patch.object(bins_gpu, "_run", side_effect=RuntimeError("失败")):
            with boundaries(gs, rows):
                gs.dispatch(d, d, 12)
    assert "dispatch" not in vars(gs) and "dispatch" not in vars(gs.bins) and bins_gpu._run is run
    print("[通过] 投影、排序和合成的同步区间、异常清理和统计口径")


if __name__ == "__main__":
    main()
