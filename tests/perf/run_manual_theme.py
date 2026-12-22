# -*- coding: utf-8 -*-
"""逐页浏览手册，量取点击亮暗切换与再次访问页面的应用端耗时。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gc
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# 与手册入口使用相同的渲染配置和主窗口。
from main import MainWindow, ThemeManager, window_icon
from PySide6.QtCore import QEvent, Qt, qVersion
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QComboBox

from demo.manual.catalog import topics
from InstructionX_UIKit.theme import T
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def drain():
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def elapsed(start):
    return round((perf_counter() - start) * 1000, 2)


def switch(window, *, wait_ms=190):
    """用真实分段控件触发，区分同步调用、处理排队事件两个时间点。"""
    control = window._theme_seg
    target = 1 - control.current()
    point = control._item_rects()[target].center().toPoint()
    start = perf_counter()
    QTest.mouseClick(control, Qt.LeftButton, Qt.NoModifier, point, 0)
    click = elapsed(start)
    drain()
    total = elapsed(start)
    mode = ThemeManager.instance().effective_mode
    assert mode == ("dark" if target else "light") and control.current() == target
    assert window.palette().color(QPalette.Window) == QColor(T("color.bg.canvas"))
    QTest.qWait(wait_ms)
    return {"mode": mode, "click_ms": click, "events_ms": total}


def navigate(window, key):
    start = perf_counter()
    window.navigate(key)
    direct = elapsed(start)
    drain()
    total = elapsed(start)
    page = window._page_cache[key]
    assert window._current == key and page.isVisible(), key
    scope = page._uik_deferred_style
    assert not scope.inactive and not scope.pending and not scope._updates, key
    assert page.geometry() == window._stack.rect() and window._stack.layout().count() == 1, key
    return {"key": key, "navigate_ms": direct, "events_ms": total}


def latency(rows):
    """按最近秩计算百分位数，保留逐个样本供复核。"""
    values = sorted(row["events_ms"] for row in rows)
    return {
        "median_ms": round(median(values), 2),
        "p95_ms": values[ceil(0.95 * len(values)) - 1],
        "max_ms": values[-1],
    }


def measure(window, report, count, key, repeats):
    navigate(window, key)
    QTest.qWait(300)
    rows = [switch(window) for _ in range(repeats)]
    result = {
        "visited": count, "key": key, "pages": len(window._page_cache),
        "widgets": len(QApplication.allWidgets()), "samples": rows,
        **latency(rows),
    }
    print(f"[换肤] 已看 {count} 页，当前 {key}，事件处理耗时中位数 {result['median_ms']} ms",
          flush=True)
    report["switches"].append(result)


def revisit(window, report, keys, changed):
    """相同顺序各回访一次，避免把切回页面的延迟藏在切换数据中。"""
    navigate(window, "home")
    QTest.qWait(300)
    if changed:
        switch(window)
    pages = dict(window._page_cache)
    rows = []
    for key in keys:
        rows.append(navigate(window, key))
        assert window._stack._current is pages[key], key
        QTest.qWait(38)
    assert len(pages) == len(window._page_cache)
    slowest = max(rows, key=lambda r: r["events_ms"])
    times = latency(rows)
    print(f"[回访] {'切换后' if changed else '同主题'}中位数 {times['median_ms']} ms，"
          f"最慢 {slowest['key']} {slowest['events_ms']} ms", flush=True)
    report["revisits"].append({"changed": changed, **times, "samples": rows})


def exercise(window, report, repeats):
    keys = list(topics())
    visited = 0
    for count in sorted({0, 10, 30, len(keys)}):
        for key in keys[visited:count]:
            navigate(window, key)
            QTest.qWait(38)
        visited = count
        measure(window, report, count, "home", repeats)
    for key in ("button", "icon_library", "charts", "anim_property", "blueprint",
                "attachment_composer", "home"):
        measure(window, report, visited, key, 2)
    # 先消化本轮待刷新的样式，确保同主题对照组的页面均已恢复。
    for key in keys:
        navigate(window, key)
        QTest.qWait(38)
    for changed in (False, True):
        revisit(window, report, keys, changed)


def stress(window, report, count):
    """在一次新的手册会话中连续切换，核对输入、回调、页面和子控件数量。"""
    from demo.pages.dot_flow import _Preview
    from InstructionX_UIKit.code_editor import CodeEditor
    from InstructionX_UIKit.components import AttachmentComposer, LineEdit

    keys = list(topics())
    for key in keys:
        navigate(window, key)
        QTest.qWait(38)
    pages = dict(window._page_cache)

    def control(key, cls):
        navigate(window, key)
        return pages[key].findChild(cls)

    edit = control("line_edit", LineEdit)
    edit.setText("输入框草稿")
    composer = control("attachment_composer", AttachmentComposer)
    composer.set_text("附件草稿")
    draft = composer.draft()
    stage = control("dot_flow", _Preview)
    stage.progress.setValue(65)
    stage.mode.set_current(1)
    editor = control("json_editor", CodeEditor)
    editor.set_text('{"message":"保留内容"}')
    navigate(window, "showcase_workbench")
    setting = pages["showcase_workbench"].findChild(QComboBox, "showcase-theme")
    navigate(window, "home")
    QTest.qWait(300)

    def check_state():
        assert window._page_cache == pages
        assert edit.text() == "输入框草稿" and composer.draft() == draft
        assert stage.flow.is_paused() and abs(stage.flow.progress() - 0.65) < 1e-8
        assert stage.flow.presentation() == "timeline" and "保留内容" in editor.text()
        assert setting.currentData() == ThemeManager.instance().effective_mode

    def usage():
        gc.collect()
        drain()
        scopes = [page._uik_deferred_style for page in pages.values()]
        return {
            "widgets": len(QApplication.allWidgets()),
            "pending_pages": sum(scope.pending for scope in scopes),
            "pending_calls": sum(len(scope._updates) for scope in scopes),
        }

    rows = []
    samples = []
    changes = QSignalSpy(ThemeManager.instance().theme_changed)
    state = report["stress"] = {"start": usage(), "samples": rows, "resources": samples}
    for i in range(1, count + 1):
        rows.append(switch(window, wait_ms=30))
        assert changes.count() == i
        check_state()
        if i % 10 == 0 or i == count:
            snapshot = usage()
            samples.append({"switches": i, **snapshot})
            print(f"[连续换肤] 第 {i} 次，控件 {snapshot['widgets']}，"
                  f"待刷新页 {snapshot['pending_pages']}，待执行回调 {snapshot['pending_calls']}",
                  flush=True)
            assert snapshot["pending_pages"] == len(pages) - 1
            assert snapshot["pending_calls"] <= samples[0]["pending_calls"]
            assert snapshot["widgets"] <= samples[0]["widgets"], snapshot
    state.update(latency(rows))
    for key in keys:
        navigate(window, key)
        QTest.qWait(25)
    navigate(window, "home")
    QTest.qWait(350)
    check_state()
    final = state["end"] = usage()
    assert final["pending_pages"] == final["pending_calls"] == 0
    assert final["widgets"] <= max(state["start"]["widgets"], samples[0]["widgets"]), final
    print(f"[通过] 连续换肤中位数 {state['median_ms']} ms，P95 {state['p95_ms']} ms，"
          f"最慢 {state['max_ms']} ms。草稿与进度保留，回访后待刷新任务归零。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="保存各轮和逐页的 JSON 记录")
    parser.add_argument("--repeats", type=int, default=6, help="每个首页阶段的往返切换次数，须为正偶数")
    parser.add_argument("--stress", type=int, metavar="次数", help="单独检查浏览全部页面后的连续换肤及状态保留")
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("报告已存在，请指定新名称")
    if args.stress is not None and args.stress < 1:
        parser.error("连续换肤次数须为正数")
    if args.repeats < 2 or args.repeats % 2:
        parser.error("往返切换次数须为正偶数")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(window_icon())
    ThemeManager.instance().apply(app)
    screen = max(app.screens(), key=lambda s: s.availableGeometry().width())
    area = screen.availableGeometry()
    if app.platformName() in ("minimal", "offscreen") or area.width() < 1360 or area.height() < 812:
        print("[未验证] 需要可放置 1360×812 逻辑像素窗口的桌面环境")
        return 2
    report = {
        "time": datetime.now(timezone.utc).isoformat(), "qt": qVersion(),
        "qpa": app.platformName(), "screen": screen.size().toTuple(),
        "scope": "定向点击与两轮事件处理，未测量显示器实际呈现时间。",
        "switches": [], "revisits": [], "pass": False,
    }
    try:
        with checked_callbacks():
            window = MainWindow()
            try:
                passive(window)
                expose(window, screen, 1360, 812)
                report.update(window=window.size().toTuple(), dpr=window.devicePixelRatioF())
                QTest.qWait(400)
                if args.stress:
                    stress(window, report, args.stress)
                else:
                    exercise(window, report, args.repeats)
            finally:
                dispose(window)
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
