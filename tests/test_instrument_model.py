# -*- coding: utf-8 -*-
"""核对飞行与航行仪表的数据边界、单调时效和多通道排序。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from unittest import TestCase

import numpy as np

from InstructionX_UIKit._instruments.model import (
    DataMap, EchoFrame, FlightFrame, FrameMeta, PanelFrame, Reading, SequenceGate,
    TargetBatch, VesselFrame, ViewState,
)


def check_storage():
    # 最终持有者是可写 ndarray 时，即使中间视图只读也必须复制。
    raw = np.arange(128).reshape(16, 8)
    readonly = raw.view()
    readonly.setflags(write=False)
    cause = ["blocked", "missing"]
    first = EchoFrame(intensity=readonly, reason=(cause, cause))
    raw.fill(0)
    cause[:] = ["", ""]
    assert first["reason"][1][0] == "blocked" and first["intensity"][1, 0] == 8
    assert not np.shares_memory(first["intensity"], readonly)
    second = EchoFrame(dict(first))
    third = Reading(second["intensity"])
    assert np.shares_memory(first["intensity"], third.value)
    assert second["reason"] is first["reason"]
    assert isinstance(second["reason"], tuple)
    assert first["intensity"] is not second["intensity"]
    with TestCase().assertRaises(ValueError):
        third.value.setflags(write=True)
    # 取自只读缓冲区的非连续切片，逻辑内容与顺序必须不变。
    sparse = first["intensity"][::-2, 1::3]
    frozen = Reading(sparse)
    assert frozen.value.flags.c_contiguous and np.array_equal(frozen.value, sparse)
    # memoryview.toreadonly 仍可经原始 bytearray 修改。
    origin = bytearray(range(128))
    array = np.frombuffer(memoryview(origin).toreadonly(), dtype=np.uint8).reshape(16, 8)
    held = Reading(array)
    origin[0] = 55
    assert array[0, 0] == 55 and held.value[0, 0] == 0
    print("[通过] 不可变序列复用，外部切片、伪只读和底层别名写入隔离")


def main():
    check_storage()
    raises = TestCase().assertRaises
    assert Reading(0).status(100) == "valid"
    assert Reading(False).status(100) == "valid"
    assert Reading().status(100) == "missing"
    for value in (np.inf, float("-inf"), np.nan):
        assert Reading(value).status(1) == "invalid"
    reading = Reading(0, "deg", "M", source="a", channel="x", ttl_s=2,
                      sampled_at=datetime(2000, 1, 1, tzinfo=timezone.utc), quality="suspect")
    accepted = reading.received(3)
    assert accepted.status(4.999) == "suspect"
    assert accepted.received(4).status(5) == "stale"
    assert reading.received_at is None and accepted.deadline() == 5
    assert Reading(1, quality="invalid", ttl_s=0).received(0).status(5) == "invalid"
    for options in (dict(sampled_at=datetime(2020, 1, 1)), dict(ttl_s=-1), dict(ttl_s=np.nan),
                    dict(quality="unknown"), dict(sequence=True), dict(sequence=-1)):
        with raises(ValueError):
            FrameMeta(**options)
    with raises(FrozenInstanceError):
        accepted.reason = "修改"
    inputs = {"x": [{"key": [1, 2]}]}
    frames = [cls(inputs, meta=FrameMeta(sequence=0)) for cls in (
        DataMap, FlightFrame, VesselFrame, PanelFrame, EchoFrame, TargetBatch, ViewState)]
    inputs["x"][0]["key"].clear()
    for frame in frames:
        assert frame["x"][0]["key"] == (1, 2)
        assert DataMap(frame).meta.sequence == 0
        with raises(TypeError):
            frame["x"][0]["key"] = ()
        with raises(AttributeError):
            frame._meta = FrameMeta()
    matrix = np.arange(8).reshape(2, 4)
    echo = EchoFrame(intensity=matrix[:, ::2], valid=matrix[:, ::2] > 0)
    matrix.fill(0)
    assert echo["intensity"].tolist() == [[0, 2], [4, 6]]
    with raises(ValueError):
        echo["intensity"].setflags(write=True)
    with raises(TypeError):
        EchoFrame(intensity=np.array([[object()]]))
    g = SequenceGate()
    packet = lambda s, n: FrameMeta(source="a", session=s, sequence=n)
    assert g.accept(packet("A", 4), "x")
    assert g.accept(packet("A", 1), "y")
    assert not g.accept(packet("A", 4), "x")
    assert not g.accept(packet("B", 1), "x")
    g.activate("a", "x", "A")
    assert not g.accept(packet("A", 3), "x")
    g.activate("a", "x", "B")
    assert g.accept(packet("B", 1), "x")
    assert not g.accept(packet("A", 5), "x")
    assert not g.accept(packet("B", None), "x")
    assert g.accept(packet("A", 2), "y")
    g.clear()
    assert g.accept(packet("A", 0), "x")
    print("[通过] 五种质量、只读矩阵、七类快照、时区、独立会话和旧包拒收")


if __name__ == "__main__":
    main()
