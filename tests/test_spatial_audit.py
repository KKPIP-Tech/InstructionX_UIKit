# -*- coding: utf-8 -*-
"""用独立合成的原始呈现和 Qt 更新验证离线复算，会识别伪造的内容版本和时钟。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from tempfile import TemporaryDirectory

from tests.perf.medical_display import save
from tests.perf.spatial_audit import reconstruct
from tests.perf.spatial_freshness import table


def main():
    with TemporaryDirectory() as folder:
        root = Path(folder)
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
        # 只改测试副本，模拟提交版本与系统时间被错误配对。
        path = root/"display_joined.csv"
        path.write_text(path.read_text("utf8").replace("scope,", "edited,"), encoding="utf8")
        assert reconstruct(root)["issues"]
    print("[通过] QPC 复算、截止后显示、丢弃和错误提交归属")


if __name__ == "__main__":
    main()
