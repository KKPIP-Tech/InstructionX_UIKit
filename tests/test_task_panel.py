# -*- coding: utf-8 -*-
"""TaskPanel 宿主驱动状态展示测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import TaskItem, TaskPanel


def main() -> int:
    QApplication.instance() or QApplication([])
    panel = TaskPanel(max_tasks=2)
    added: list[str] = []
    changed: list[str] = []
    removed: list[str] = []
    panel.task_added.connect(added.append)
    panel.task_changed.connect(changed.append)
    panel.task_removed.connect(removed.append)

    panel.upsert_task(TaskItem("one", "第一项", "pending"))
    panel.upsert_task(TaskItem("two", "第二项", "running", 35, "执行中"))
    panel.update_task("two", progress=80, detail="继续执行")
    panel.upsert_task(TaskItem("three", "第三项", "success", 100))
    assert panel.tasks() == (
        TaskItem("two", "第二项", "running", 80, "继续执行"),
        TaskItem("three", "第三项", "success", 100),
    )
    assert added == ["one", "two", "three"]
    assert changed == ["two"]
    assert removed == ["one"]
    assert panel.remove_task("missing") is False
    panel.clear_tasks()
    assert panel.tasks() == ()
    assert removed == ["one", "two", "three"]

    for value in ("", "unknown"):
        try:
            TaskItem("bad", "错误", value)
        except ValueError:
            pass
        else:
            raise AssertionError("非法任务状态未被拒绝")
    panel.upsert_task(TaskItem("known", "已知"))
    initial = panel.tasks()
    changes = list(changed)
    labels = {"pending": "等待中", "running": "进行中"}
    panel.set_status_labels(labels)
    labels.clear()
    panel.status_labels().clear()
    assert panel._rows["known"]._status.text() == "等待中"
    assert panel.status_labels() == {"pending": "等待中", "running": "进行中"}
    for invalid in (["错误"], {"unknown": "无效"}, {"pending": ""}, {"running": 1}):
        try:
            panel.set_status_labels(invalid)
        except (TypeError, ValueError):
            pass
        else:
            raise AssertionError("非法展示映射未被拒绝")
        assert panel._rows["known"]._status.text() == "等待中"
    assert panel.tasks() == initial and changed == changes
    panel.upsert_task(TaskItem("new", "<b>原文</b>", "running", 20, "<a>说明</a>"))
    row = panel._rows["new"]
    assert row._status.text() == "进行中" and row._status.property("status") == "running"
    assert row._title.textFormat() == row._detail.textFormat() == Qt.PlainText
    assert panel.update_task("new", status="success")
    assert row._status.text() == "success"
    panel.set_status_labels(None)
    assert not panel.status_labels() and panel._rows["known"]._status.text() == "pending"
    assert panel.remove_task("new") and row.isHidden()
    print("[通过] TaskPanel 展示文案独立于任务数据，已有和新增行同步显示")
    try:
        panel.update_task("known", unknown=True)
    except TypeError:
        pass
    else:
        raise AssertionError("未知任务字段未被拒绝")
    print("[通过] TaskPanel 任务状态、有界裁剪与输入校验")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
