# -*- coding: utf-8 -*-
"""Windows 混合缩放双屏，定向 Qt 输入与真实窗口物理边框。全程不移动系统指针。"""

import argparse
from datetime import datetime, timezone
import json
from math import ceil
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, qVersion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow
from shiboken6 import isValid

from demo.window_host import WindowHost
from InstructionX_UIKit import AutoHideDockWidget, FloatingPanel, set_screen_adaptation
from InstructionX_UIKit._screen import window_screen
from InstructionX_UIKit.components import Dialog
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive, send_mouse

if sys.platform == "win32":
    from tests.perf.native_input import global_to_physical, window_rect


def physical_rect(screen):
    geo = screen.geometry()
    return QRect(geo.topLeft(), geo.size() * screen.devicePixelRatio())


def point_on_screen(screen, size, anchor):
    """放到可用区中央，从窗口左上角换算指针位置。"""
    pos = screen.availableGeometry().center() - QPoint(size.width() // 2, size.height() // 2)
    return QPoint(*global_to_physical(screen, pos + anchor))


def path(screens, size, anchor):
    """在物理坐标内沿直线采样，再投回各自的 Qt 逻辑坐标。"""
    start, end = (point_on_screen(s, size, anchor) for s in screens)
    delta = end - start
    count = ceil(max(abs(delta.x()), abs(delta.y())) / 6)
    samples = []
    for i in range(count + 1):
        point = start + delta * (i / count)
        for screen in screens:
            if not physical_rect(screen).contains(point):
                continue
            origin = screen.geometry().topLeft()
            dest = origin + (QPointF(point - origin) / screen.devicePixelRatio()).toPoint()
            if screen.geometry().contains(dest):
                samples.append((dest, global_to_physical(screen, dest)))
            break
        else:
            raise RuntimeError("路径未落在相邻两块物理显示器中")
    return samples + list(reversed(samples))


def measure(app, window, bar, local, screens):
    size = window.size()
    anchor = bar.mapTo(window, local)
    samples = path(screens, size, anchor)
    send_mouse(bar, QEvent.MouseButtonPress, bar.mapToGlobal(local))
    assert (window._drag if isinstance(window, Dialog) else window.gesture._manual) is not None
    dpr = screens[0].devicePixelRatio()
    diff = abs(dpr - screens[1].devicePixelRatio())
    # 在两个缩放比例下，指针位置一致时，窗口中心可能互相越界。
    # 只在中心接近接缝时容许两套中心坐标的半差及取整误差。
    bounds = [ceil(abs(offset - span / 2) * diff / 2) + 3
              for offset, span in zip(anchor.toTuple(), size.toTuple())]
    changes = 0
    peak = [0, 0]
    outside = [0, 0]
    for index, (point, (x, y)) in enumerate(samples):
        send_mouse(bar, QEvent.MouseMove, point)
        app.processEvents()
        current = window.devicePixelRatioF()
        changes += current != dpr
        dpr = current
        left, top, right, bottom = window_rect(window)
        assert window.size() == size
        actual = QSize(right - left, bottom - top)
        delta = actual - size * dpr
        assert all(abs(v) <= 1 for v in delta.toTuple()), (actual, size, dpr)
        errors = [abs(round(left + anchor.x() * dpr) - x), abs(round(top + anchor.y() * dpr) - y)]
        rect = physical_rect(window_screen(window))
        cx, cy = (left + right) / 2, (top + bottom) / 2
        edges = [min(abs(cx - rect.left()), abs(cx - rect.right() - 1)),
                 min(abs(cy - rect.top()), abs(cy - rect.bottom() - 1))]
        for axis, error in enumerate(errors):
            peak[axis] = max(peak[axis], error)
            assert error <= bounds[axis], (index, point, errors, edges, bounds)
            if edges[axis] > 4:
                outside[axis] = max(outside[axis], error)
                assert error <= 2, (index, point, errors, edges, bounds)
        if index == len(samples) // 2:
            assert window_screen(window) is screens[1]
    send_mouse(bar, QEvent.MouseButtonRelease, point)
    QTest.qWait(110)
    assert window_screen(window) is screens[0] and window.size() == size
    assert changes == 2, changes
    assert (window._drag if isinstance(window, Dialog) else window.gesture._manual) is None
    left, top, _, _ = window_rect(window)
    final = [abs(round(left + anchor.x() * dpr) - x), abs(round(top + anchor.y() * dpr) - y)]
    assert max(final) <= 2, final
    print(f"[通过] {type(window).__name__} 锚点 {anchor.toTuple()}，切屏 {changes} 次，"
          f"峰值 {peak}，非接缝 {outside}，松手 {final} 物理像素")
    return dict(task=type(window).__name__, anchor=anchor.toTuple(), samples=len(samples),
                changes=changes, peak=peak, outside=outside, final=final)


def check_drag(app, screens, rows):
    for window in (WindowHost(), Dialog(title="跨屏拖动测试")):
        passive(window)
        window.setWindowModality(Qt.NonModal)
        window.resize(880, 620)
        window.show()
        QTest.qWait(110)
        try:
            host = isinstance(window, WindowHost)
            bar = window._titlebar if host else window._header
            fallback = (patch.object(window.gesture, "_system_move", return_value=False)
                        if host else patch.object(window.windowHandle(), "startSystemMove", return_value=False))
            with fallback:
                for x in (16, bar.width() // 2, bar.width() - 68):
                    window.move(screens[0].availableGeometry().center() - window.rect().center())
                    QTest.qWait(100)
                    assert window_screen(window) is screens[0]
                    assert window.size() == QSize(880, 620)
                    rows.append(measure(app, window, bar, QPoint(x, bar.height() // 2), screens))
        finally:
            dispose(window)
        assert all(isValid(s) for s in screens)


def check_fit(screens, rows):
    large, small = sorted(screens, key=lambda s: -s.availableGeometry().width())
    width = min(1440, large.availableGeometry().width() - 60)
    for window in (QMainWindow(), FloatingPanel(), AutoHideDockWidget("工具")):
        passive(window)
        set_screen_adaptation(window)
        window.resize(width, 720)
        window.show()
        sizes = []
        try:
            for s in (large, small, large, small, large):
                window.move(s.availableGeometry().center() - window.rect().center())
                QTest.qWait(135)
                assert window_screen(window) is s
                area = s.availableGeometry()
                assert area.contains(window.frameGeometry()), (area, window.frameGeometry())
                frame = window.frameSize() - window.size()
                assert window.size() == QSize(width, 720).boundedTo(area.size() - frame)
                sizes.append(window.size().toTuple())
            print(f"[通过] {type(window).__name__} 工作区往返 {sizes}")
            rows.append(dict(task=type(window).__name__, sizes=sizes))
        finally:
            dispose(window)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("请指定新的结果文件")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    first = app.primaryScreen()
    other = next((s for s in app.screens() if s.devicePixelRatio() != first.devicePixelRatio()
                  and physical_rect(first).adjusted(-1, -1, 1, 1).intersects(physical_rect(s))), None)
    if app.platformName() != "windows" or other is None:
        print("[未验证] 需要 Windows 桌面及相邻的两块不同缩放屏幕")
        return 2
    screens = [first, other]
    if any(s.availableGeometry().width() < 930 or s.availableGeometry().height() < 800 for s in screens):
        print("[未验证] 双屏工作区需容纳测试窗口")
        return 2
    report = dict(time=datetime.now(timezone.utc).isoformat(), qt=qVersion(),
                  scope="定向 Qt 事件和真实 Windows 窗口物理坐标，不涉及系统鼠标及帧率测量",
                  source=subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
                  test=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                  screens=[dict(geometry=s.geometry().getRect(), dpr=s.devicePixelRatio(),
                                hz=s.refreshRate()) for s in screens],
                  cases=[], passed=False)
    try:
        with checked_callbacks():
            check_drag(app, screens, report["cases"])
            check_fit(screens, report["cases"])
        report["passed"] = True
    except Exception as exc:
        report["error"] = repr(exc)
        raise
    finally:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
