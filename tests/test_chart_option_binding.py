# -*- coding: utf-8 -*-
"""ChartOptionModel 与 ChartWidget 的同步契约测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.charts import ChartOptionModel, ChartWidget  # noqa: E402


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    model = ChartOptionModel({
        "animation": False,
        "series": [{"type": "line", "name": "A", "data": [1, 2, 3]}],
    })
    chart = ChartWidget()
    chart.set_option_model(model)
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    assert chart.option_model is model
    assert chart.option()["series"][0]["data"] == [1, 2, 3]

    model.update_option({"series": [{"data": [4, 5, 6]}]})
    app.processEvents()
    assert chart.option()["series"][0]["data"] == [4, 5, 6]

    chart.update_option({"title": {"text": "宿主标题"}})
    assert model.option()["title"]["text"] == "宿主标题"

    chart.set_option_model(None)
    assert chart.option_model is None
    chart.set_option({"series": []})
    assert model.option()["series"][0]["data"] == [4, 5, 6]

    try:
        chart.set_option_model(object())
    except TypeError:
        pass
    else:
        raise AssertionError("非法 option 模型未拒绝")

    chart.close()
    chart.deleteLater()
    app.processEvents()
    print("[通过] ChartOptionModel 与 ChartWidget 双向同步")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
