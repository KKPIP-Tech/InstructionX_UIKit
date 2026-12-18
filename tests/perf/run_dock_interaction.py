# -*- coding: utf-8 -*-
"""停靠标题拖动、分隔条、自动隐藏、标签及跨窗口快照的真实 Qt 交互回归。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, qVersion
from PySide6.QtGui import QEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QLabel, QMainWindow, QStyle, QStyleOptionDockWidget, QTabBar, QToolButton,
)

from InstructionX_UIKit import DockManager, DockPanelSpec, WorkspaceLayout
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive, send_mouse


def build_host(screen):
    window = QMainWindow()
    passive(window)
    window.setDockNestingEnabled(True)
    window.setAnimated(False)
    window.setCentralWidget(QLabel("工作区域", window))
    manager = DockManager(window)
    for key, area in (("a", "left"), ("b", "left"), ("c", "right")):
        content = QLabel(f"测试内容 {key}", window)
        content.setMinimumSize(130, 55)
        dock = manager.add_panel(DockPanelSpec(key, f"测试面板 {key}", area=area), content)
        dock.setAttribute(Qt.WA_ShowWithoutActivating)
    expose(window, screen, 860, 560)
    return window, manager


def title(dock):
    opt = QStyleOptionDockWidget()
    dock.initStyleOption(opt)
    rect = dock.style().subElementRect(QStyle.SE_DockWidgetTitleBarText, opt, dock)
    assert rect.isValid() and dock.rect().contains(rect.center())
    return dock.mapToGlobal(rect.center())


def drag(target, origin, end, sample):
    send_mouse(target, QEvent.MouseButtonPress, origin)
    trace = []
    try:
        for step in range(1, 13):
            send_mouse(target, QEvent.MouseMove, origin + (end - origin) * step / 12)
            QTest.qWait(5)
            trace.append(sample())
    finally:
        send_mouse(target, QEvent.MouseButtonRelease, end)
    QTest.qWait(90)
    return trace


def press(target, at):
    send_mouse(target, QEvent.MouseButtonPress, at)
    send_mouse(target, QEvent.MouseButtonRelease, at)
    QTest.qWait(40)


def exercise(window, manager):
    a, b, c = [manager.panel(k) for k in "abc"]
    content = a.widget()
    destination = window.mapToGlobal(QPoint(window.width() // 2, window.height() - 8))
    trace = drag(a, title(a), destination,
                 lambda: (a.isFloating(), a.mapToGlobal(QPoint()).toTuple()))
    assert len({pos for floating, pos in trace if floating}) >= 4, trace
    assert manager.panel_area("a") == "bottom" and not a.isWindow()
    assert a.geometry().bottom() == window.contentsRect().bottom()
    send_mouse(a, QEvent.MouseButtonDblClick, title(a))
    QTest.qWait(65)
    assert manager.panel_area("a") == "float" and a.isWindow()
    assert a.windowHandle().isExposed() and a.widget() is content
    assert manager.set_panel_area("a", "left")
    QTest.qWait(65)
    assert manager.panel_area("a") == "left" and not a.isWindow()
    assert manager.tabify_panels(("a", "b")) == ()
    QTest.qWait(60)
    assert b in window.tabifiedDockWidgets(a)
    bar, = [bar for bar in window.findChildren(QTabBar) if bar.isVisible() and bar.count() == 2]
    for dock in (a, b):
        index = next(i for i in range(2) if bar.tabText(i) == dock.windowTitle())
        press(bar, bar.mapToGlobal(bar.tabRect(index).center()))
        assert bar.currentIndex() == index and not dock.visibleRegion().isEmpty()
    assert manager.split_panel("b", "a", "vertical")
    assert not window.tabifiedDockWidgets(a)
    window.resizeDocks([a, b], [280, 260], Qt.Vertical)
    QTest.qWait(75)
    assert a.geometry().bottom() < b.y()
    origin = window.mapToGlobal(QPoint(a.geometry().center().x(),
                                       (a.geometry().bottom() + b.y()) // 2))
    height = a.height()
    sizes = drag(window, origin, origin + QPoint(0, 53), a.height)
    assert len(set(sizes)) >= 3, sizes
    assert abs(a.height() - height - 53) <= 2
    assert manager.set_panel_auto_hide("c", True)
    c.collapse_auto_hide()
    assert not c.auto_hide_revealed and c.widget().isHidden()
    title_bar = c.titleBarWidget()
    center = QPointF(title_bar.rect().center())
    QApplication.sendEvent(title_bar, QEnterEvent(
        center, title_bar.mapTo(window, center), title_bar.mapToGlobal(center)))
    QTest.qWait(50)
    assert c.auto_hide_revealed and c.widget().isVisible()
    pin = title_bar.findChild(QToolButton)
    press(pin, pin.mapToGlobal(pin.rect().center()))
    assert not c.auto_hide_enabled and c.widget().isVisible()
    assert a.widget() is content and a.isVisible() and b.isVisible()
    assert manager.set_active_panel("b")
    return {"title_track": trace, "split_before": height, "split_track": sizes,
            "split_after": a.height(), "group": True, "floating": True, "pin": True}


def check_restore(manager, screen):
    saved = manager.save_layout()
    payload = json.loads(json.dumps(saved.to_dict()))
    assert "dock_state" in payload and saved.split_tree
    expected = {k: manager.panel(k).geometry() for k in manager.panel_ids}
    window, restored = build_host(screen)
    try:
        assert restored.restore_layout(WorkspaceLayout.from_dict(payload)) == ()
        QTest.qWait(100)
        assert restored.active_panel == "b"
        assert restored.panel_ids == manager.panel_ids
        assert restored.save_layout().split_tree == saved.split_tree
        for key, rect in expected.items():
            dock = restored.panel(key)
            assert not dock.visibleRegion().isEmpty() and dock.geometry() == rect, key
            assert manager.panel_area(key) == restored.panel_area(key)
        return {k: rect.getRect() for k, rect in expected.items()}
    finally:
        dispose(window)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    if args.rounds < 1 or (args.output and args.output.exists()):
        parser.error("轮数必须为正且输出文件尚不存在")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    if app.platformName() in ("offscreen", "minimal", "wayland", "wayland-egl"):
        print("[未验证] 当前平台无法以定向事件完成跨窗口原生拖放")
        return 2
    modes = ("light", "dark")
    report = {
        "source": subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
        "test": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "time": datetime.now(timezone.utc).isoformat(), "qt": qVersion(),
        "qpa": app.platformName(), "dpr": app.primaryScreen().devicePixelRatio(),
        "scope": "Qt 定向输入，拖动换区、双击浮动、重新停靠、拆分与恢复。未操作物理鼠标。",
        "rounds": args.rounds, "cases": [], "pass": False,
    }
    try:
        with checked_callbacks():
            for index in range(args.rounds):
                for mode in modes:
                    ThemeManager.instance().set_mode(mode)
                    screen = app.primaryScreen()
                    window, manager = build_host(screen)
                    try:
                        result = exercise(window, manager)
                        result.update(round=index + 1, mode=mode)
                        result["restored"] = check_restore(manager, screen)
                    finally:
                        dispose(window)
                    print(f"[通过] 第 {index + 1} 轮 {mode} 分隔位置 "
                          f"{result['split_before']} → {result['split_after']}，新窗口还原一致")
                    report["cases"].append(result)
        report["pass"] = True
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
