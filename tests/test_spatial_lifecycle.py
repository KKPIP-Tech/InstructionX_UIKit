# -*- coding: utf-8 -*-
"""长稳日志、首个有效绘制、告警顺序与资源首尾采样。无需真实窗口和数据。"""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from tempfile import TemporaryDirectory

from tests.perf.spatial_journal import Journal, analyze, stability
from tests.perf.spatial_freshness import NS, MS
from tests.perf.spatial_capture import native_threads


def main():
    with TemporaryDirectory() as path:
        dest = Path(path)
        inputs = Journal(dest/"producer.csv", "sequence sample_ns received_ns published alert scan delta", size=2)
        frames = Journal(dest/"frames.csv", "sequence recorded_ns", size=3)
        alerts = Journal(dest/"alerts.csv", "sequence", size=1)
        for i in range(8):
            inputs.append(dict(sequence=i+1, sample_ns=NS*i, received_ns=NS*i+MS, published=True,
                               alert=i if i in (1, 5) else None))
        for i in (0, 1, 1, 2, 4, 5, 6, 7):
            frames.append(dict(sequence=i+1, recorded_ns=NS*i+21*MS))
        for i in (1, 5):
            alerts.append(dict(sequence=i))
        for writer in (inputs, frames, alerts):
            writer.close()
        d = analyze(inputs, frames, alerts, NS, 6*NS+10*MS)
        assert not d["issues"] and d["alerts"] == d["received"] == 2
        assert d["painted"] == 5 and d["combined_or_missing"] == d["late"] == 1
        assert d["receive_to_recorded"]["p95_ms"] == 20
        alerts.dest.write_text("sequence\n5\n1\n", encoding="utf-8")
        assert analyze(inputs, frames, alerts, NS, 6*NS+10*MS)["issues"]
        rows = [dict(at_ns=i*NS, working_set=100 if i < 30 else 101, handles=27) for i in range(60)]
        result = stability(rows, 0, 60*NS)
        assert result["metrics"]["working_set"]["delta"] == 1
        assert result["metrics"]["handles"]["delta"] == 0
        assert result["metrics"]["dedicated_bytes"]["last"] is None
        if sys.platform == "win32" or Path("/proc/self/task").exists():
            assert native_threads() > 0
    print("[通过] 长稳分批写入、截止边界、末帧、告警次序和资源统计")


if __name__ == "__main__":
    main()
