# -*- coding: utf-8 -*-
"""在真实、非激活 Qt 窗口向指定控件发出合成触摸，验证不同缩放下的命中。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, qVersion
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from InstructionX_UIKit import DensityManager, TabWorkspace, ThemeManager
from InstructionX_UIKit.components import Rating, SegmentedControl, Slider, Switch
from tests.perf.qt_touch import TouchProbe, close_button
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def exercise(app, index, mode):
    ThemeManager.instance().set_mode(mode)
    root = QWidget()
    passive(root)
    root.setWindowTitle("Qt 触摸输入检查")
    layout = QVBoxLayout(root)
    switch = Switch(parent=root)
    rating = Rating(allow_half=True, parent=root)
    control = SegmentedControl(["日", "周", "月"], parent=root)
    slider = Slider(parent=root)
    slider.setFixedWidth(220)
    slider.set_tip_enabled(False)
    work = TabWorkspace(parent=root)
    for i in range(3):
        work.add_tab(str(i), QLabel(str(i), work), str(i), closable=i > 0)
    for widget in (switch, rating, control, slider, work):
        layout.addWidget(widget)
    density = DensityManager(root)
    density.apply("touch")
    requests = []
    work.tab_close_requested.connect(requests.append)
    try:
        # 不跨窗口保留 QScreen 包装对象，上一轮窗口释放后重新读取。
        screen = app.screens()[index]
        expose(root, screen, 390, 378)
        assert not root.isActiveWindow() and root.devicePixelRatioF() == screen.devicePixelRatio()
        probe = TouchProbe(root)
        probe.tap(switch, QPoint(2, 42))
        assert switch.isChecked()
        probe.tap(rating, QPoint(90, 1))
        assert rating.value() == 2.5
        segments = []
        for i in (1, 2, 0):
            position = control._item_rects()[i].topLeft().toPoint() + QPoint(2, 40)
            probe.tap(control, position)
            segments.append(control.current())
        assert segments == [1, 2, 0]
        points = [QPoint(x, 1) for x in (6, 44, 88, 132, 176, 213, 219)]
        values = probe.drag_slider(slider, points)
        assert values == sorted(values) and values[0] == 0 and values[-1] == 100
        assert len(set(values)) >= 6
        bar = work.tabBar()
        titles = []
        for i in (1, 2, 0):
            probe.tap(bar, bar.tabRect(i).topLeft() + QPoint(2, 2))
            titles.append(work.current_tab_id)
        assert titles == ["1", "2", "0"]
        button = close_button(bar, 1)
        probe.tap(button, QPoint(2, 42))
        assert requests == ["1"] and work.count() == 3
        assert probe.starts == probe.ends == 10 and not root.isActiveWindow()
        return {
            "mode": mode, "dpr": root.devicePixelRatioF(), "screen": index,
            "switch": switch.isChecked(), "rating": rating.value(), "segments": segments,
            "slider": values, "tabs": titles, "requests": requests, "gestures": probe.starts,
        }
    finally:
        dispose(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("报告已存在，请指定新名称")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    if app.platformName() in ("minimal", "offscreen"):
        print("[未验证] 需要真实桌面窗口")
        return 2
    screens = app.screens()
    primary = screens.index(app.primaryScreen())
    other = next((i for i, screen in enumerate(screens)
                  if screen.devicePixelRatio() != screens[primary].devicePixelRatio()), None)
    indices = [primary] if other is None else [primary, other]
    if any(screens[i].availableGeometry().width() < 440
           or screens[i].availableGeometry().height() < 460 for i in indices):
        print("[未验证] 测试屏幕可用区域不足")
        return 2
    report = {
        "source": subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
        "test": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "time": datetime.now(timezone.utc).isoformat(), "qt": qVersion(), "qpa": app.platformName(),
        "scope": "Qt 合成触摸与真实窗口逻辑坐标，不包含物理触摸屏和系统手势。",
        "mixed_dpi": other is not None, "cases": [], "pass": False,
    }
    try:
        with checked_callbacks():
            for index in indices:
                for mode in ("light", "dark"):
                    result = exercise(app, index, mode)
                    report["cases"].append(result)
                    print(f"[通过] {mode}，DPR {result['dpr']}，触摸次数 {result['gestures']}")
        report["pass"] = True
        if other is None:
            print("[未验证] 混合缩放需两块不同缩放的屏幕")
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
