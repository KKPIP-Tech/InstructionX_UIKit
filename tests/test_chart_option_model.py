# -*- coding: utf-8 -*-
"""独立图表 option 模型测试，不创建 QWidget 或 ChartWidget。"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from InstructionX_UIKit.charts import (  # noqa: E402
    CHART_OPTION_SCHEMA_VERSION,
    ChartOptionModel,
)

_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception:
        _FAILURES.append(name)
        print(f"[失败] {name}")
        traceback.print_exc()
    else:
        print(f"[通过] {name}")


def round_trip_and_ownership() -> None:
    source = {
        "title": {"text": "销量"},
        "series": [{"type": "line", "data": [1, 2, 3]}],
    }
    model = ChartOptionModel(source)
    assert model.revision == 1
    assert model.schema_version == CHART_OPTION_SCHEMA_VERSION
    source["title"]["text"] = "外部修改"
    snapshot = model.option()
    assert snapshot["title"]["text"] == "销量"
    snapshot["title"]["text"] = "快照修改"
    assert model.option()["title"]["text"] == "销量"


def merge_and_signal() -> None:
    model = ChartOptionModel({
        "title": {"text": "旧标题", "left": "center"},
        "series": [{"data": [1, 2]}],
    })
    changes: list[dict] = []
    model.option_changed.connect(changes.append)
    model.update_option({
        "title": {"text": "新标题"},
        "series": [{"data": [3, 4, 5]}],
    })
    assert model.revision == 2
    assert model.option() == {
        "title": {"text": "新标题", "left": "center"},
        "series": [{"data": [3, 4, 5]}],
    }
    assert len(changes) == 1
    changes[0]["title"]["text"] = "接收方修改"
    assert model.option()["title"]["text"] == "新标题"


def invalid_input_is_atomic() -> None:
    model = ChartOptionModel({"series": []})
    before = model.option()
    revision = model.revision
    for invalid in (
        {"schema_version": 0},
        {"schema_version": CHART_OPTION_SCHEMA_VERSION + 1},
        {"schema_version": 1.0},
        {"schema_version": True},
    ):
        try:
            model.set_option(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"非法版本未拒绝: {invalid!r}")
    try:
        model.set_option([])
    except TypeError:
        pass
    else:
        raise AssertionError("非 Mapping option 未拒绝")
    assert model.option() == before
    assert model.revision == revision


def clear_and_empty_state() -> None:
    model = ChartOptionModel({"series": [{"data": [1]}]})
    changes: list[dict] = []
    model.option_changed.connect(changes.append)
    model.clear()
    assert model.option() == {}
    assert model.schema_version == CHART_OPTION_SCHEMA_VERSION
    assert model.revision == 2
    assert changes == [{}]


def main() -> int:
    QCoreApplication.instance() or QCoreApplication(sys.argv)
    print("图表 option 模型自测开始（无 QWidget）")
    check("模型快照和数据所有权", round_trip_and_ownership)
    check("递归合并、列表替换和变更通知", merge_and_signal)
    check("非法输入原子拒绝", invalid_input_is_atomic)
    check("清空和空状态", clear_and_empty_state)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
