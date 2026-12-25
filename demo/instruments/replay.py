# -*- coding: utf-8 -*-
"""由手册主动驱动的回放。仅在选择场景时创建，不启动后台任务。"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from InstructionX_UIKit._instruments.model import DataMap, EchoFrame, FrameMeta, Reading

from .flights import SCENARIOS


class ReplayClock:
    """冻结在当前帧的逻辑时刻，允许重新开始一轮回放。"""

    def __init__(self):
        self._now = 0.0

    def __call__(self) -> float:
        return self._now

    def set_time(self, seconds: float) -> None:
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("无效的回放时刻")
        self._now = seconds


@dataclass(frozen=True, slots=True)
class Step:
    """空快照表示只推进时钟，不向组件投递数据。"""

    seconds: float
    expected: str
    packet: DataMap | None = None
    reconnect: bool = False
    key: str = ""
    probe: tuple[float, float] | None = None


def _steps(code: str, records):
    cls = EchoFrame if code in ("R01", "R02") else DataMap
    for sequence, step in enumerate(records, 1):
        args = dict(step.get("meta", {}))
        args.setdefault("sequence", sequence)
        reconnect = args.pop("activate_session", False)
        payload = dict(step["data"])
        quality = args.pop("quality", {})
        sources = {
            "M01": {"heading": "HDG 1", "course_over_ground": "GNSS 2"},
            "M04": {"actual": "sensor-1", "ordered": "pilot-1"},
        }.get(code, {})
        for field in (quality.keys() | sources.keys()) & payload.keys():
            payload[field] = Reading(payload[field], quality=quality.get(field, "valid"),
                                     source=sources.get(field, code), channel=field,
                                     received_at=step["t_s"])
        meta = FrameMeta(source=code, received_at=step["t_s"], **args)
        probe = step.get("probe")
        yield Step(step["t_s"], step["expected"], cls(payload, meta=meta), reconnect,
                   step.get("key_after", ""),
                   (probe["bearing_true_deg"], probe["distance_nm"]) if probe else None)
        if "check_at_s" in step:
            yield Step(step["check_at_s"], step["expected_at"])


class Replay:
    """顺序步进或从起点重建到任一帧。每次重建都清空旧演示的状态。"""

    def __init__(self, code: str):
        scene = SCENARIOS[code]
        self.config = dict(scene["config"])
        self.steps = tuple(_steps(code, scene["steps"]))
        self.clock = ReplayClock()
        self.index = -1

    def advance(self, deliver) -> bool:
        if self.index + 1 >= len(self.steps):
            return False
        self.index += 1
        step = self.steps[self.index]
        self.clock.set_time(step.seconds)
        deliver(step)
        return True

    def seek(self, index: int, reset, deliver) -> None:
        if not 0 <= index < len(self.steps):
            raise IndexError(index)
        self.clock.set_time(0)
        self.index = -1
        reset()
        for _ in range(index + 1):
            self.advance(deliver)
