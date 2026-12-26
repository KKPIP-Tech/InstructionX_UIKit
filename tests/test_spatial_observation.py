# -*- coding: utf-8 -*-
"""验证隔离仿真中意图应答与独立观测的先后关系、缺失和过期。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from tests.perf.spatial_observation import Trial, summarize


def main():
    app = QApplication.instance() or QApplication([])
    v = SpatialView(backend="raster")
    v.resize(360, 260)
    v.show()
    app.processEvents()
    trial = Trial(v, 8, .002)
    result = trial.run()
    assert result["passed"] and result["requests"] == 8 and v.pending_intent is None, result
    assert result["observed"]["count"] == result["approved"]["count"] == 8
    first = trial.rows[0]
    assert first["issued"] <= first["received"] <= first["approved"] <= first["sampled"] <= first["observed"]
    for edit in (dict(deadline=first["observed"]), dict(received=first["observed"]+1),
                 dict(binding_checked=False), dict(duplicate_blocked=False), dict(confirmed=False)):
        assert summarize([dict(first, **edit)])["invalid"] == 1
    missing = dict(first)
    missing.pop("observed")
    report = summarize([missing, trial.rows[1]])
    assert not report["passed"] and report["invalid"] == 1 and report["observed"]["count"] == 1
    for bad in ([], [first, first]):
        try:
            summarize(bad)
        except ValueError:
            continue
        raise AssertionError("重复或空请求被误判为有效")
    v.close()
    v.deleteLater()
    print("[通过] 收件、宿主确认、观测确认、观测缺失、重复与超期")


if __name__ == "__main__":
    main()
