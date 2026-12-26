# -*- coding: utf-8 -*-
"""逐区域提交与外部显示匹配。只验证输入契约，不产生真实性能成绩。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import json
from tempfile import TemporaryDirectory

from tools.medical_trace import Recorder, export, export_run

rec = Recorder(2, iter([92, 110]).__next__)
assert rec.submit(0, blocks=[("II", 9, 70, 80, 88)]) == 1
assert rec.submit(1, blocks=[("II", 19, 90, 95, 100), ("II", 29, 95, 100, 108)],
                  events=[("a", 1)], resource_bytes=48) == 2
data = rec.stop()
assert rec.submit(2) is None
meta = dict(run_id="r", start_ns=100, duration_ns=100, source_id="s", epoch=3,
            capture="synthetic", content_verified=True, full_quality=True,
            app_trace="a", display_trace="d", clock_trace="c", clock_error_ns=2)
cfg = dict(channels=["II"], target="W02", region_id="main", profile="freeze")
display = [[1, 98, "main", "s", 3, 0], [2, 120, "main", "s", 3, 1], [2, 137, "main", "s", 3, 1]]
raw = dict(data, run=meta, display=display)
result = export_run(cfg, raw)
assert result["frames"]["frames"] == [[20, 1], [37, 1]]
assert result["freshness"]["data"]["II"] == [[9, -30, -20, -2], [19, -10, -5, 20], [29, -5, 0, 20]]
assert result["events"]["presentations"][0][:7] == [20, 1, "W02", "main", "s", 3, "freeze"]
assert not result["frames"]["content_verified"]
assert result["diagnostic"]["peak_bytes"] == 48
for delta in ({"clock_error_ns": None}, {"full_quality": False}, {"content_verified": False},
              {"clock_trace": ""}, {"display_trace": ""}):
    run = dict(raw, run={**meta, "capture": "external_display", **delta})
    assert not export_run(cfg, run)["frames"]["content_verified"]
for i, val in enumerate((7, 1, "other", "stale", 2, 17)):
    bad = list(display[1])
    bad[i] = val
    output = export_run(cfg, dict(raw, display=[bad]))
    assert output["diagnostic"]["unpaired"] == [bad]
with TemporaryDirectory(dir=ROOT / "temp" if (ROOT / "temp").is_dir() else None) as folder:
    export(cfg, [raw], folder)
    for key in ("frames", "freshness", "events", "diagnostic"):
        obj = json.loads((Path(folder) / (key + ".json")).read_text(encoding="utf8"))
        assert obj["runs"]
rec = Recorder(1)
rec.submit(1)
rec.submit(2)
assert rec.stop()["lost"] == 1
print("逐块与事件对照以及证据不足反例通过")
