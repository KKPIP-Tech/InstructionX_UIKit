# -*- coding: utf-8 -*-
"""手册的真实窗口、双屏适配和休眠检查。只处理本进程窗口，不操作系统指针。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from main import MainWindow, ThemeManager, window_icon
import numpy as np
from PySide6.QtCore import QEvent, QPoint, QRect, qVersion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.instruments.catalog import _ENTRIES
from demo.instruments.page import Playback
from tests.perf.qt_workspace import dispose, expose, passive
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.native_screen import read_window_client


def _visit(window, code):
    key = _ENTRIES[code][0]
    start = perf_counter()
    window.navigate(key)
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()
    cost = (perf_counter()-start)*1e3
    assert window._current == key
    page = window._stack._current
    playback = page.findChild(Playback)
    view = playback.view if playback else page.instrument_lab.view
    assert view.isVisible() and view.width() > 80 and view.height() > 80, code
    assert not page.horizontalScrollBar().maximum(), code
    return page, view, playback, cost


def _read(window, view, code, out):
    dpr = window.devicePixelRatioF()
    assert view.devicePixelRatioF() == dpr
    # Wayland 不保证允许应用抓取桌面。只验证当前已曝光窗口自己的 Qt 画面。
    wayland = QApplication.platformName().startswith("wayland")
    assert window.windowHandle().isExposed(), code
    if wayland:
        client = window.grab().toImage()
    else:
        client = read_window_client(window)
    assert abs(client.width()-window.width()*dpr) <= 1
    origin = view.mapTo(window, QPoint())
    pixels = QRect(round(origin.x()*dpr), round(origin.y()*dpr),
                   round(view.width()*dpr), round(view.height()*dpr)).intersected(client.rect())
    assert pixels.width() > 75*dpr and pixels.height() > 70*dpr, code
    image = client.copy(pixels)
    data = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1, 4)[:, :, :3]
    assert float(data.std()) > 4 and int(data.max()) - int(data.min()) >= 50, code
    if out:
        assert client.save(str(out / f"{code}-{dpr}.png"))
    return {"id": code, "dpr": dpr, "pixels": pixels.getRect(), "std": round(float(data.std()), 1),
            "readback": "widget" if wayland else "window"}


def _exercise(window, codes, screens, out, cycles):
    readings, costs, visits = [], [], []
    first = screens[0]
    wayland = QApplication.platformName().startswith("wayland")
    if wayland:
        # 合成器决定初始位置，不把请求屏幕当作已跨屏的证据。
        window.resize(1080, 792)
        window.show()
        assert QTest.qWaitForWindowExposed(window, 3500)
        screens = [window.screen()]
    for screen in screens + ([first] if len(screens) > 1 else []):
        if not wayland:
            expose(window, screen, 1080, 792)
        wait_for_scene(lambda: window.devicePixelRatioF() == screen.devicePixelRatio(), "窗口设备像素比")
        for code in codes:
            first_visit = _ENTRIES[code][0] not in window._page_cache
            page, view, playback, elapsed = _visit(window, code)
            QTest.qWait(65)
            row = _read(window, view, code, out)
            row.update(screen=screen.name(), events_ms=round(elapsed, 2), first_visit=first_visit)
            readings.append(row)
            assert not playback or not playback._timer.isActive()
        print("[通过]", screen.name(), "缩放", window.devicePixelRatioF(), "检查", len(codes), "个页面")
    for cycle in range(cycles):
        for code in ("B01", "B02", "B03"):
            first_visit = _ENTRIES[code][0] not in window._page_cache
            page, view, playback, elapsed = _visit(window, code)
            costs.append(elapsed)
            visits.append(dict(id=code, cycle=cycle, first_visit=first_visit, events_ms=round(elapsed, 3)))
            playback.seek(0)
            playback.play.click()
            assert playback._timer.isActive()
            if cycle in (0, cycles-1):
                window.showMinimized()
                wait_for_scene(lambda: window.isMinimized() and not playback._timer.isActive(), "最小化暂停")
                window.showNormal()
                wait_for_scene(lambda: not window.isMinimized() and playback._timer.isActive(), "还原恢复")
                assert playback.replay.index == 0
            window.navigate("home")
            QApplication.processEvents()
            assert not playback._timer.isActive() and not view._expiry.isActive()
            playback.seek(0)
    warm = [item["events_ms"] for item in visits if not item["first_visit"]]
    return {
        "qt": qVersion(), "platform": QApplication.platformName(), "captures": readings,
        "navigation": visits,
        "revisit_p95_ms": round(float(np.percentile(warm, 95)), 2) if warm else None,
        "cycles": cycles, "switches": len(costs),
        "navigation_events_p95_ms": round(float(np.percentile(costs, 95)), 2) if costs else None,
        "scope": ("Wayland 已曝光窗口切页与 Qt 画面，未测量跨屏或合成器呈现。" if wayland else
                  "进程内切页及事件处理，程序移屏与客户区读取。未测量鼠标拖拽、刷新率或外部呈现。"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", nargs="+", choices=sorted(_ENTRIES), default=sorted(_ENTRIES))
    parser.add_argument("--cycles", type=int, default=20)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("temp/instrument-window"))
    args = parser.parse_args()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(window_icon())
    if app.platformName() in ("offscreen", "minimal"):
        print("[未验证] 需要原生桌面")
        return 2
    screens = [s for s in app.screens() if s.availableGeometry().width() >= 1080
               and s.availableGeometry().height() >= 792]
    if not screens:
        print("[未验证] 没有可容纳窗口的屏幕")
        return 2
    args.output.mkdir(exist_ok=True, parents=True)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        window = MainWindow()
        try:
            passive(window)
            report = _exercise(window, args.ids, screens, args.output if args.save else None, args.cycles)
        finally:
            dispose(window)
    (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print("[通过] 切页", report["switches"], "次，事件处理 P95", report["navigation_events_p95_ms"], "ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
