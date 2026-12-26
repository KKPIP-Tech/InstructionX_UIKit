# -*- coding: utf-8 -*-
"""按内容键与系统显示事件一一关联。只记录首个真正出现的修订，保留缺口。"""

from dataclasses import dataclass, field


@dataclass
class EventTrace:
    target: str
    profile: str
    keys: tuple
    period: int
    source: str
    epoch: int
    duration: int
    inputs: list = field(default_factory=list)
    versions: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)

    @property
    def region(self):
        return self.target+"-main"

    def delivery(self, n, keys, arrival, ready=None):
        """记录交付入口时间。几何分区若有依赖等待，另外记录可提交时间。"""
        if (type(n) is not int or n < 0 or n*self.period >= self.duration or n in self.versions
                or not keys or len(keys) != len(set(keys)) or set(keys)-self.keys_set):
            raise ValueError("重复时隙或无有效键")
        if (self.profile == "patch" and len(keys) != 1
                or self.profile != "patch" and set(keys) != self.keys_set):
            raise ValueError("批次键数不符")
        if self.profile != "patch" and ready is not None and ready != arrival:
            raise ValueError("不能把提交替换为测量起点")
        slot = n*self.period
        if not slot <= arrival < min(slot+self.period, self.duration) or ready is not None and ready < arrival:
            self.problems.append(f"交付时刻不属于计划时隙 {n}")
        pairs = []
        for key in keys:
            revision = self._rev.get(key, 0)+1
            self._rev[key] = revision
            self.inputs.append([slot, key, revision, arrival, ready if ready is not None else arrival])
            pairs.append([key, revision])
        self.versions[n] = pairs
        self._ready[n] = arrival if ready is None else ready

    def __post_init__(self):
        if (not self.keys or len(self.keys) != len(set(self.keys)) or not self.duration > 0 or self.period <= 0
                or not all(type(k) is str and k for k in self.keys)):
            raise ValueError("逐事件采集参数无效")
        self.keys_set = set(self.keys)
        self._rev = {}
        self._ready = {}

    def presentations(self, updates, events, start):
        """依照 UpdateRequest 内唯一 Present 的索引，只取对应版本。窗口空重绘不能承接缺帧。"""
        visible, seen = [], set()
        before = -1
        for timestamp, index in events:
            sample = updates[index]["targets"].get(self.target)
            if sample is None or timestamp < start or sample.get("slot") is None:
                continue
            n = sample["slot"]
            version = sample["version"]
            if n == before and (n, version) in seen:
                continue
            if n not in self.versions or n <= before or visible and version <= visible[-1][1]:
                self.problems.append(f"未知时隙、同一时隙二次变化或版本倒退 {n}")
                continue
            if timestamp-start < self._ready[n] or visible and timestamp-start <= visible[-1][0]:
                self.problems.append(f"首显时刻与交付的先后次序不符 {n}")
            item = self.versions[n]
            seen.add((n, version))
            before = n
            visible.append([timestamp-start, version, self.target, self.region,
                            self.source, self.epoch, self.profile, item])
        expected = set(range((self.duration+self.period-1)//self.period))
        shown = {n for n, _ in seen}
        if expected != self.versions.keys():
            self.problems.append(f"未交付的计划时隙 {sorted(expected-self.versions.keys())[:16]}")
        if expected != shown:
            self.problems.append(f"未首显的事件时隙 {sorted(expected-shown)[:16]}")
        return visible
