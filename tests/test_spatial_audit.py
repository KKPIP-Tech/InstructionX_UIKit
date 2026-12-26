# -*- coding: utf-8 -*-
"""用独立合成的原始呈现和 Qt 更新验证离线复算，会识别伪造的内容版本和时钟。"""

from copy import deepcopy
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from tempfile import TemporaryDirectory

from tests.perf.medical_display import save
from tests.perf.spatial_audit import (
    check_control, check_simulation, match_telemetry, raw_intervals, reconstruct,
)
from tests.perf.spatial_control import summary
from tests.perf.spatial_freshness import table


def test_windows():
    rows = [dict(targets={"spatial": dict(version=i)}) if i else dict(targets={})
            for i in (1, 0, 1, 2, 3, 4)]
    events = [(t, i) for i, t in enumerate((78, 109, 117, 131, 180, 193))]
    raw = raw_intervals(rows, events, 100, 190)
    assert raw["count"] == 3 and raw["duplicates"] == 1 and raw["left"] and raw["right"]
    assert raw["max_ms"] == 53/1e6
    exact = raw_intervals(rows, events, 131, 180)
    assert exact["count"] == 1 and exact["max_ms"] == 49/1e6
    assert not raw_intervals(rows, events[:-1], 80, 190)["right"]


def test_channel():
    sent = [dict(published="True", sample_ns=100, received_ns=101, sequence=1, revision=2, scan_ns=90, tick=0)]
    frame = dict(sequence=1, pose_ns=100, scan_ns=90, revision=2, recorded_ns=103, display_ns=110)
    missing = dict(sequence=None, pose_ns=None, scan_ns=None)
    issues = []
    counts, result = match_telemetry(sent, [frame, frame, missing], 100, 200, issues)
    assert not issues and counts["poses"] == result["telemetry_absent"] == result["shown_samples"] == 1
    assert result["arrival_to_display_p95_ms"] == 9/1e6
    for change in (dict(scan_ns=89), dict(revision=3), dict(sequence=9), dict(recorded_ns=95)):
        issues = []
        match_telemetry(sent, [{**frame, **change}], 100, 200, issues)
        assert issues
    issues = []
    expected = dict(requests=1, acknowledged=1, cancelled=0)
    log = [dict(phase=phase, legal="True", at_ns=i, request_id="a")
           for i, phase in enumerate(("requested", "rejected", "duplicate"))]
    assert check_simulation(log, expected, issues)["reply_count"] == 1 and not issues
    check_simulation(log+log, expected, issues)
    assert issues


def test_control(root):
    samples = [104, 109, 113, 124, 125, 131, 134, 137]
    expected = summary(samples, root, 100, 140, 10, 10)
    assert expected["consecutive_overruns"] == 2
    import csv
    with (root/"control.csv").open(encoding="utf-8", newline="") as src:
        rows = list(csv.DictReader(src))
    assert check_control(rows, expected, 100, 140)
    for k in ("scheduled_ns", "abs_jitter_ns", "execution_ns", "tick"):
        altered = deepcopy(rows)
        altered[2][k] = "777"
        assert not check_control(altered, expected, 100, 140)


def test_layers(folder):
    from tests.perf.spatial_gaussians import gaussian_report
    from tests.perf.spatial_audit import check_paging, gaussian_peaks, thresholds
    sample = dict(version=10, contribution_version=10, generation=4, display_ns=100, physical=(64, 16),
                  tile_histogram=(0,)*32+(4,), overflow=False, invalid=False, gs_error=None, N=10_000_000,
                  R=3_000_000, V=1_000_000, K=4_000_000, longest=1_000_000, contributions=12, temporary_bytes=5,
                  device_bytes=12, gs_upload=1, holes=0, exhausted=False, failures=0, path="compute",
                  pressure=0, coarse=0, page_bytes=16)
    data = [sample, dict(sample, version=11, contribution_version=11, display_ns=130, pressure=0, page_bytes=0)]
    table(folder/"events.csv", data)
    table(folder/"display_joined.csv", data)
    target = [dict(targets=dict(spatial=dict(state=e))) for e in data]
    expected = gaussian_report(folder, "G1", target, data)
    issues = []
    assert gaussian_peaks(folder, data, expected, issues)["k_version"] == 10 and not issues
    table(folder/"quality_changes.csv", [dict(pressure=0)])
    table(folder/"page_reads.csv", [dict(start_ns=150, bytes=16)])
    policy = dict(resident_bytes=48, dynamic_reserve=8, upload_bytes=16)
    summary = dict(holes_ms=0, pressure_ms=0, coarse_ms=0, peak_bytes=32, read={}, decode={}, policy=policy,
                   reads=1, read_bytes=16)
    assert check_paging(folder, 100, 200, summary, issues)["max_page_upload"] == 16 and not issues
    policy["upload_bytes"] = 15
    check_paging(folder, 100, 200, summary, issues)
    assert issues
    (folder/"events.csv").unlink()
    table(folder/"events.csv", [data[0], dict(data[1], K=11)])
    try:
        gaussian_peaks(folder, data, expected, [])
    except ValueError:
        pass
    else:
        raise AssertionError("回读版本不符")
    env = dict(device=dict(target_pixels=[3840, 2160]), warmup=6)
    summary = dict(passed=True, display=dict(fps=30), duration_s=60,
                   feedback=dict(p95_ms=30., p99_ms=41.), max_event_ms=30.)
    assert not thresholds(summary, "gaussian", env, {})
    assert thresholds(summary, "viewport", env, {})
    summary["feedback"]["p95_ms"] = 34.
    assert thresholds(summary, "gaussian", env, {})


def main():
    with TemporaryDirectory() as folder:
        test_layers(Path(folder))
    test_windows()
    test_channel()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        test_control(root)
        save(root/"clock_alignment.json", dict(qpc_hz=1_000_000_000, start_ns=100, stop_ns=190))
        rows, displays, joined = [], [], []
        for i, at in enumerate((80, 110, 132, 159, 185)):
            dropped = i == 2
            item = dict(scope="scope", version=i, camera_revision=i, revision=1, generation=0,
                        submitted_ns=at+1, recorded_ns=at-2, start_ns=at-5)
            rows.append(dict(row=i, begin_ns=at-6, end_ns=at+3, content_version=i+1, **item))
            displays.append(dict(swapchain=3, present_qpc=at, delay_ms=.00001, duration_ms=.00002,
                                 dropped=dropped, mode=0, interval=1, kind=0, update=i, present_ns=at,
                                 display_ns=None if dropped else at+10))
            if not dropped and at+10 < 190:
                joined.append(dict(row=i, display_ns=max(100, at+10), **item))
        table(root/"events.csv", rows)
        table(root/"display.csv", displays)
        table(root/"display_joined.csv", joined)
        check = reconstruct(root)
        assert not check["issues"] and check["dropped"] == check["after_deadline"] == 1
        assert check["display"]["frames"] == 2 and len(check["tail"]) == 1
        assert check["whole"]["count"] == 3 and check["whole"]["max_ms"] == 49/1e6
        assert check["whole"]["p50_ms"] == 30/1e6
        # 几何变化允许再次提交完全一致的纹理，不得把一次重提计作新画面。
        extra = dict(rows[-1], row=5, begin_ns=190, end_ns=195, submitted_ns=194)
        (root/"events.csv").unlink()
        table(root/"events.csv", [*rows, extra])
        assert reconstruct(root)["resubmitted"] == 1
        (root/"events.csv").unlink()
        table(root/"events.csv", [*rows, dict(extra, camera_revision=77)])
        try:
            reconstruct(root)
        except ValueError as error:
            assert "原始版本" in str(error)
        else:
            raise AssertionError("不允许以不同相机伪造重提")
        (root/"events.csv").unlink()
        table(root/"events.csv", rows)
        # 只改测试副本，模拟提交版本与系统时间被错误配对。
        path = root/"display_joined.csv"
        path.write_text(path.read_text("utf8").replace("scope,", "edited,"), encoding="utf8")
        assert reconstruct(root)["issues"]
    print("[通过] QPC 复算、未截断首尾、发布关联、时限抖动与过期回执")


if __name__ == "__main__":
    main()
