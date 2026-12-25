# -*- coding: utf-8 -*-
"""读取真实手册窗口的仪表区域，证明自动变化来自控件而非控制栏的计时文字。"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import MainWindow, ThemeManager, window_icon
from PySide6.QtCore import QPoint, QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.instruments.catalog import _ENTRIES
from demo.instruments.live import LiveBar
from demo.instruments.overlays import MOUNTS
from demo.manual.catalog import groups
from tests.perf.native_screen import read_window_client
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, expose, passive


def client(window):
    if QApplication.platformName().startswith("wayland"):
        return window.grab().toImage()
    return read_window_client(window)


def capture(window, view):
    dpr = window.devicePixelRatioF()
    origin = view.mapTo(window, QPoint())
    frame = client(window)
    region = QRect(round(origin.x()*dpr), round(origin.y()*dpr),
                   round(view.width()*dpr), round(view.height()*dpr)).intersected(frame.rect())
    assert min(region.width(), region.height()) >= 120*dpr, region
    return frame.copy(region)


def exercise(window, live, code):
    wait_for_scene(lambda: live._timer.isActive() and live.seconds > 0, code+" 可见区域播放")
    before = capture(window, live.view)
    start = live.seconds
    duration = 2.12 if code == "R10" else .43
    wait_for_scene(lambda: live.seconds >= start+duration, code+" 连续更新")
    for _ in range(5):
        if capture(window, live.view) != before:
            break
        QTest.qWait(180)
    else:
        raise AssertionError(f"{code} 实际仪表客户区无变化")
    live.pause()
    QTest.qWait(200)
    frozen = capture(window, live.view)
    QTest.qWait(162)
    assert frozen == capture(window, live.view), (code, "暂停后画面仍变化")
    live.toggle.click()
    assert live.running


def check(window):
    window.navigate(groups()["flight_instruments"].route)
    gallery = window._stack._current.showcase
    for i in range(4):
        gallery.tabs.set_current(i)
        live = gallery._views[i].live
        exercise(window, live, f"首页 {i}")
        assert sum(group.live._timer.isActive() for group in gallery._views.values()) == 1
    print("[通过] 分类首页四组动态画面及暂停")
    for code in ("A01", "A02", "A05", "M01", "M04", "B01", "B02", "B03", "B04", "B06",
                 "B10", "B13", "B14", "R01", "R02", "R12", "R21", "R22", "R23", "C04"):
        window.navigate(_ENTRIES[code][0])
        assert not live._timer.isActive(), code
        live = window._stack._current.findChild(LiveBar)
        exercise(window, live, code)
    print("[通过] 单表、面板、视景、回波、声呐和质量监测共 20 个动态页面")
    for code in ("A08", "A13", "A18", "R03", "R04", "R10", "R16", "R17", "R18", "R19", "M37", "C10"):
        key, _, anchor, _ = MOUNTS[code]
        window.navigate(key+"#instrument/"+anchor)
        page = window._stack._current
        section = next(s for s in page.article._sections if getattr(s, "instrument_anchor", "") == anchor)
        exercise(window, section.live, code)
        assert not page.findChild(LiveBar)._timer.isActive(), code
    window.navigate("home")
    assert all(not b._timer.isActive() for b in window.findChildren(LiveBar))
    print("[通过] 十二个挂载图层的定位、自动绘制及后台停表")


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if app.platformName() in ("offscreen", "minimal"):
        print("[跳过] 需要已曝光的手册窗口")
        return
    app.setWindowIcon(window_icon())
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        window = MainWindow()
        passive(window)
        try:
            if app.platformName().startswith("wayland"):
                window.resize(1080, 792)
                window.show()
                assert QTest.qWaitForWindowExposed(window, 3500)
            else:
                expose(window, app.primaryScreen(), 1080, 792)
            check(window)
        finally:
            dispose(window)


if __name__ == "__main__":
    main()
