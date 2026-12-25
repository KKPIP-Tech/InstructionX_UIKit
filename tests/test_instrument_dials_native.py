# -*- coding: utf-8 -*-
"""真实仪表窗口逐像素比较局部更新、完整绘制与禁用静态底图的结果。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 仪表局部刷新回归需要真实窗口")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit._instruments.drawing import StaticLayer
from demo.instruments.catalog import _ENTRIES
from demo.manual.examples import lessons
from tests.instrument_page import check_focus_frame
from tests.perf.qt_frame_probe import position_window
from tests.perf.qt_workspace import dispose, passive
from tests.perf.qt_window_check import checked_callbacks


class Changes(QObject):
    """保留实际收到的绘制区域。客户端抓图本身引发的额外绘制不计入。"""

    def __init__(self, widget):
        super().__init__(widget)
        self.area = QRegion()
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Paint:
            self.area |= event.region()
        return False


def pixels(view):
    if sys.platform == "win32":
        from tests.perf.native_screen import read_window_client
        image = read_window_client(view)
    else:
        image = view.grab().toImage()
    image = image.convertToFormat(QImage.Format_RGB32)
    return np.frombuffer(image.constBits(), np.uint32).reshape(image.height(), image.width()).copy()


def check_damage(before, after, region, dpr):
    """即使系统只允许 QWidget.grab，也用两帧像素检查未失效区域是否遗漏变化。"""
    delta = before != after
    for box in region:
        x, y, w, h = box.getRect()
        delta[max(0, int(y*dpr)):int((y+h)*dpr)+1, max(0, int(x*dpr)):int((x+w)*dpr)+1] = False
    assert not delta.any(), np.count_nonzero(delta)


def compare(view, changes, packets):
    before = pixels(view)
    changes.area = QRegion()
    for packet in packets:
        if hasattr(view, "set_frame"):
            view.set_frame(packet)
        else:
            view.set_data(packet)
    QApplication.processEvents()
    QTest.qWait(55)
    area = QRegion(changes.area)
    actual = pixels(view)
    check_damage(before, actual, area, view.devicePixelRatioF())
    with patch.object(StaticLayer, "base", lambda self, p, owner, key, render: render(p)):
        view.update()
        QApplication.processEvents()
        QTest.qWait(55)
        reference = pixels(view)
    assert np.array_equal(actual, reference), (view.size(), np.count_nonzero(actual != reference))
    return not area.isEmpty() and area != QRegion(view.rect())


def dial(app, code, field, values, *, local=True):
    # 只对照软件路径的局部损伤。设备表面另由 test_instrument_panels_native 核验。
    with patch.dict(os.environ, UIKIT_INSTRUMENT_BACKEND="raster"):
        view = lessons()[_ENTRIES[code][0]].build()
    base = view.frame() if code.startswith("B") else view.data()
    passive(view)
    # 部分窗口管理器仍会在两帧间激活被动窗口。焦点框独立验收，数据帧始终整图比较。
    view.setFocusPolicy(Qt.NoFocus)
    view.setWindowFlag(Qt.FramelessWindowHint)
    view.setWindowFlag(Qt.WindowStaysOnBottomHint)
    if hasattr(view, "set_reduced_motion"):
        view.set_reduced_motion(True)
    changes = Changes(view)
    try:
        partial = 0
        checks = 0
        for i, (width, height) in enumerate(((937, 673), (391, 295), (1123, 749))):
            screen = app.primaryScreen() if i != 2 else app.screens()[-1]
            position_window(view, screen, width, height)
            ThemeManager.instance().set_mode("light" if i == 1 else "dark")
            view.show()
            assert QTest.qWaitForWindowExposed(view, 5000)
            QTest.qWait(120)
            if code == "M02" and i == 2:
                view._select(1)
                QTest.qWait(100)
            for value in values:
                updates = value if isinstance(value, tuple) else (value,)
                packets = [dict(base, **(x if isinstance(x, dict) else {field: x})) for x in updates]
                partial += compare(view, changes, packets)
                checks += 1
            if code == "A02" and i == 0:
                check_focus_frame(view, pixels)
            if code == "M01":
                view.set_config(card_up="north")
                QTest.qWait(100)
                compare(view, changes, [dict(base, heading=62)])
                checks += 1
                view.set_config(card_up="heading")
        if local and sys.platform == "win32":
            assert partial > 0, code
        print("[通过]", code, checks, "组逐像素对照，局部刷新", partial)
    finally:
        dispose(view)


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        dial(app, "A01", "ias", (123, 127, (147, 2, 102), -21, 230, None, 89))
        dial(app, "A04", "turn_indication", (
            {"turn_indication": -.5, "slip": .6}, {"turn_indication": .8, "slip": -1.5},
            {"turn_indication": 1.6, "slip": None}, {"turn_indication": None, "turn_rate": .9},
            {"turn_indication": None, "turn_rate": -2}, {"turn_indication": .2, "slip": .2}))
        dial(app, "A06", "vertical_speed", (900, -920, 3000, (-87, 10, 0), None,
             {"vertical_speed": 351, "selected_rate": -491}, {"vertical_speed": -351, "selected_rate": 901}))
        dial(app, "M02", "speed_over_ground", (0, 7.8, 25, -1, None, {
            "speed_over_ground": 7.8, "speed_through_water": 0, "stw_source": "备用通道"}))
        dial(app, "M03", "rate_of_turn", (-15, 0, 12, None), local=False)
        dial(app, "M04", "actual", (-4, 0, 7, None), local=False)
        dial(app, "M05", "depth", (4., 3., {"depth": 6., "reference": "waterline"},
             {"depth": 5.5, "reference": "transducer"}, None, 2.4))
        for code in ("A05", "M01"):
            dial(app, code, "heading", (0, 359, 1, 87, None, 63))
        dial(app, "A02", "pitch", [dict(pitch=p, roll=r) for p, r in (
            (0, 0), (8, 32), (-45, 31), (40, 5), (9, 88), (-13, 91), (-65, 108),
            (2, 179), (-20, 182), (-12, 265), (28, 270), (18, 251), (None, 0), (0, -3))])
        dial(app, "B14", "forward", [dict(forward=x, right=y) for x, y in (
            (1, 0), (0, 0), (-1, 2), (None, .5), (.8, -.7), (16, -22))])
        original = lessons()[_ENTRIES["B08"][0]].build()
        data = original.frame()
        dispose(original)
        dial(app, "B08", "engines", [
            dict(engines=dict(data["engines"], n1=(x, 80.), egt=(y, 660.)),
                 alerts=dict(data["alerts"], events=data["alerts"]["events"][:n]))
            for x, y, n in ((70, 660, 2), (80, 612, 1), (119, 900, 4), (None, 415, 0), (1, 0, 2))])


if __name__ == "__main__":
    main()
