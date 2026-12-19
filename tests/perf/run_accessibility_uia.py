# -*- coding: utf-8 -*-
"""由独立 Windows UI Automation 客户端验证测试窗口，保持桌面焦点与指针不动。"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryFile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import qVersion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from InstructionX_UIKit import DataColumn, DataModel, ThemeManager, set_accessible
from InstructionX_UIKit.components import (
    Button, CheckBox, DataGrid, IconButton, LineEdit, Rating, SegmentedControl, Slider, Switch,
)
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def inspect_window(window):
    # 仅传入本进程新建测试窗口的句柄。编码脚本以保留中文，不修改执行策略。
    client = Path(__file__).with_name("check_accessibility_uia.ps1")
    text = (f"$WindowHandle = {int(window.winId())}\n$WindowProcess = {os.getpid()}\n"
            + client.read_text(encoding="utf-8"))
    encoded = base64.b64encode(text.encode("utf-16le")).decode("ascii")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    with TemporaryFile() as out, TemporaryFile() as err:
        with subprocess.Popen(
            [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
        ) as process:
            deadline = time.monotonic() + 30
            try:
                while process.poll() is None and time.monotonic() < deadline:
                    QTest.qWait(20)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=3)
                    raise TimeoutError("测试客户端超时")
            if process.returncode:
                err.seek(0)
                raise RuntimeError(err.read().decode("utf8", "replace")[:2000])
        out.seek(0)
        return json.load(out)


def exercise(app):
    root = QWidget()
    passive(root)
    root.setWindowTitle("组件库无障碍检查")
    layout = QVBoxLayout(root)
    model = DataModel([DataColumn("name", "名称"), DataColumn("unit", "单位")],
                      [["电压", "伏特"], ["电流", "安培"]])
    add = IconButton(text="+", accessible_name="新增条目", parent=root)
    notify = Switch(parent=root)
    edit = LineEdit(parent=root)
    rating = Rating(value=2.5, allow_half=True, parent=root)
    readonly = Rating(value=4, read_only=True, parent=root)
    period = SegmentedControl(["日", "周", "月"], current=1, parent=root)
    period.set_item_enabled(0, False)
    volume = Slider(value=45, parent=root)
    grid = DataGrid(model=model, parent=root)
    for widget, name in ((notify, "通知开关"), (edit, "查找"), (rating, "满意度"),
                         (readonly, "只读评分"), (period, "时间范围"), (volume, "音量")):
        set_accessible(widget, name)
    for widget in (Button("操作", parent=root), add, notify, CheckBox("启用", parent=root),
                   edit, rating, period, volume, grid, readonly):
        layout.addWidget(widget)
    clicked, scores, selections, toggled = [], [], [], []
    add.clicked.connect(lambda: clicked.append(True))
    rating.valueChanged.connect(scores.append)
    period.currentChanged.connect(selections.append)
    notify.toggled.connect(toggled.append)
    try:
        expose(root, app.primaryScreen(), 475, 580)
        result = inspect_window(root)
        for _ in range(60):
            if clicked:
                break
            QTest.qWait(20)
        assert clicked == [True] and scores == [3.5], (clicked, scores)
        assert selections == [2] and toggled == [True], (selections, toggled)
        assert period.current_text() == result["selected"] == "月"
        assert edit.text() == result["edit"] == "样例"
        assert rating.value() == result["rating"] == 3.5 and readonly.value() == 4
        assert notify.isChecked() and result["switch"] == "On"
        assert volume.value() == result["slider"] == 67
        result["callbacks"] = dict(clicked=clicked, scores=scores, selections=selections, toggled=toggled)
        return result
    finally:
        dispose(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("报告已存在，请指定新名称")
    if sys.platform != "win32":
        print("[未验证] 本脚本需要 Windows，请另运行 test_accessible_inputs.py")
        return 2
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    screen = app.primaryScreen()
    if app.platformName() != "windows" or not screen or screen.availableGeometry().height() < 664:
        print("[未验证] 需要能够容纳测试窗口的真实 Windows 桌面")
        return 2
    report = {
        "source": subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
        "test": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "time": datetime.now(timezone.utc).isoformat(), "qt": qVersion(),
        "qpa": app.platformName(), "dpr": screen.devicePixelRatio(),
        "scope": "独立 Windows UI Automation 客户端读取和动作，未检查实际语音与读屏顺序。",
        "pass": False,
    }
    try:
        with checked_callbacks():
            report["observed"] = exercise(app)
        report["pass"] = True
        print("[通过] 系统无障碍接口、表格内容、数值、选项与宿主信号")
    except Exception as exc:
        report["error"] = repr(exc)
        raise
    finally:
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
