# -*- coding: utf-8 -*-
"""把同轮匿名记录导出为显示门禁、逐块新鲜度及离散事件输入。

使用独立采集器给出的精确提交键和单调纳秒时间。不做近邻猜测。调用方负责
预先匿名化、冻结运行配置，核对真实输出与显示标记。此工具不采集系统显示。
"""

from dataclasses import asdict, dataclass
from pathlib import Path
import json
from threading import Lock
from time import perf_counter_ns


@dataclass(frozen=True, slots=True)
class Receipt:
    """单个区域提交。blocks 各项为通道、末序号、源时间、入队、解码完成。"""

    serial: int
    version: int
    submit_ns: int
    blocks: tuple = ()
    events: tuple = ()
    resource_bytes: int = 0
    complete: bool = True


class Recorder:
    """每个区域独立使用。关闭后不持有窗口或数据块，溢出显式计数。"""

    def __init__(self, capacity=32768, clock=perf_counter_ns):
        if capacity <= 0:
            raise ValueError("capacity")
        self.clock = clock
        self.capacity = capacity
        self._lock = Lock()
        self.records = []
        self.lost = 0
        self.active = True

    def submit(self, version, *, blocks=(), events=(), resource_bytes=0, complete=True):
        with self._lock:
            if not self.active:
                return None
            if len(self.records) >= self.capacity:
                self.lost += 1
                return None
            serial = len(self.records) + 1
            self.records.append(Receipt(serial, version, self.clock(), tuple(map(tuple, blocks)),
                                        tuple(map(tuple, events)), resource_bytes, complete))
            return serial

    def __call__(self, version, info):
        if version is not None:
            self.submit(version, resource_bytes=info.get("resident_bytes", 0),
                        complete=not info["failure"])

    def stop(self):
        with self._lock:
            self.active = False
            return dict(receipts=[asdict(r) for r in self.records], lost=self.lost)


def export_run(config, raw):
    """外部事件为提交序号、绝对显示时刻、区域、匿名源、代次和可见内容版本。"""
    base = raw["run"]
    start = base["start_ns"]
    length = base["duration_ns"]
    receipts = {r["serial"]: r for r in raw["receipts"]}
    if len(receipts) != len(raw["receipts"]):
        raise ValueError("duplicate serial")
    frames, first, seen, events, unpaired = [], {}, set(), [], []
    prior = None
    for row in raw["display"]:
        serial, display_ns, region, source, epoch, version = row
        r = receipts.get(serial)
        if (r is None or (region, source, epoch) != (config["region_id"], base["source_id"], base["epoch"])
                or version != r["version"] or display_ns < r["submit_ns"]
                or prior is not None and display_ns <= prior):
            unpaired.append(row)
            continue
        prior = display_ns
        t = display_ns - start
        if 0 <= t < length:
            frames.append([t, version])
        if version in seen:
            continue
        seen.add(version)
        for channel, seq, stamp, arrival, decoded in r["blocks"]:
            if not arrival <= decoded <= r["submit_ns"]:
                unpaired.append(row)
                continue
            first.setdefault((channel, seq), [seq, None if stamp is None else stamp-start, arrival-start, t])
        if r["events"]:
            events.append([t, version, config["target"], region, source, epoch,
                           config["profile"], list(r["events"])])
    channels = config.get("channels", ())
    data = {}
    for channel in channels:
        values = [row for (name, seq), row in sorted(first.items()) if name == channel]
        before = [row for row in values if row[3] <= 0]
        data[channel] = before[-1:] + [row for row in values if row[3] > 0]
    verified = bool(base.get("capture") == "external_display" and base.get("content_verified") is True
                    and base.get("full_quality") is True and len(raw["display"]) and not unpaired
                    and raw["lost"] == 0 and all(r["complete"] for r in receipts.values())
                    and not config.get("synthetic") and base.get("app_trace") and base.get("display_trace"))
    if channels:
        verified = bool(verified and base.get("clock_trace") and base.get("clock_error_ns") is not None
                        and all(data.values()) and all(row[1] is not None for rows in data.values() for row in rows))
    meta = dict(base, content_verified=verified)
    if not verified and base["capture"] == "external_display":
        meta["capture"] = "unverified"
    return dict(frames=dict(meta, frames=frames), freshness=dict(meta, data=data, id=base["run_id"]),
                events=dict(meta, inputs=raw.get("inputs", []), presentations=events),
                diagnostic=dict(unpaired=unpaired, lost=raw["lost"], submissions=len(receipts),
                                peak_bytes=max((r["resource_bytes"] for r in receipts.values()), default=0)))


def export(config, runs, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    results = [export_run(config, run) for run in runs]
    for key in ("frames", "freshness", "events", "diagnostic"):
        if key == "freshness" and "channels" not in config or key == "events" and "profile" not in config:
            continue
        payload = dict(config, runs=[entry[key] for entry in results])
        (directory / (key + ".json")).write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False),
                                                encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    session = json.loads(args.record.read_text(encoding="utf-8"))
    export(session["config"], session["runs"], args.directory)
