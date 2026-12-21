# -*- coding: utf-8 -*-
"""瀑布图滚动、定位、键盘、播放时钟与交互反馈。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import DENSITY_PROFILES
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components._trace_model import TraceModel, TraceSpan
from InstructionX_UIKit.components._trace_view import TraceView
from InstructionX_UIKit.components._trace_paint import _ticks
from tests.test_trace_model import samples


def check_guides(view, theme):
    """从两条引导线中段采样，排除条形、文字和横向分隔线。"""
    def contrast():
        image = view.grab().toImage()
        dpr = image.devicePixelRatio()
        base = QColor(T("color.bg.base")).getRgb()[:3]
        y = round((view._centers["child"] - 18) * dpr)
        def ink(x):
            colors = (image.pixelColor(round(x * dpr) + i, y).getRgb()[:3] for i in range(-2, 3))
            return sum(abs(a - b) for rgb in colors for a, b in zip(rgb, base))
        return ink(view._x(1)), ink(view._arrow_x("root") + view._arrow_w / 2)

    view.set_reduced_motion(True)
    for _ in range(2):
        full = contrast()
        view.filter("再次", None)
        dim = contrast()
        assert all(0 < d < f * 0.6 for d, f in zip(dim, full)), (dim, full)
        view.filter("", None)
        assert contrast() == full
        theme.toggle()
    view.set_reduced_motion(False)
    print("[通过] 亮暗主题下的树引导线、时间轴转折线随检索淡化和恢复")


def check_touch():
    """滚动到底部后，调高窗口和收起子树只改变滚动范围。"""
    view = TraceView(False, None)
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.setProperty("density", "touch")
    target = DENSITY_PROFILES["touch"].hit_target
    spans = [TraceSpan("root", "汇总", 0, 32, kind="agent")]
    spans.extend(TraceSpan(str(i), str(i), i, i + 1, "root") for i in range(32))

    def check_arrows():
        assert view._visible
        for row in view._visible:
            assert row.arrow.height() == row.arrow.width() == target, row.arrow

    try:
        view.resize(800, 300)
        view.set_model(TraceModel(spans))
        view.show()
        QTest.qWait(60)
        scroll = view._scroll
        original = scroll.maximum()
        scroll.setValue(original)
        check_arrows()
        view.resize(800, 470)
        assert 0 < scroll.value() == scroll.maximum() < original
        check_arrows()
        view.resize(800, 300)
        scroll.setValue(scroll.maximum())
        view.set_collapsed("root", True)
        for _ in range(30):
            view._advance(0.02)
            check_arrows()
        assert scroll.maximum() == 0
    finally:
        delete(view)
    print("[通过] 调整窗口和收起子树时的触控箭头热区")


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    check_touch()
    view = TraceView(False, None)
    view.setAttribute(Qt.WA_ShowWithoutActivating)
    view.resize(800, 360)
    view.set_model(TraceModel(samples()))
    view.show()
    QTest.qWait(60)
    assert view.position == 10 and len(view._shown) == 6
    assert view._cols == 6
    check_guides(view, theme)
    for seconds in (0.001, 3, 4000, 86400):
        ticks = list(_ticks(seconds, 390))
        assert 1 <= len(ticks) <= 7 and ticks[0][0] == 0
    # 以逻辑像素的中心点命中失败区间，核对实际截图中的颜色。
    bar = view._layout["bad"].bar
    pos = bar.center().toPoint()
    shot = view.grab().toImage()
    pixel = shot.pixelColor(round((bar.left() + 8) * shot.devicePixelRatio()),
                           round(bar.center().y() * shot.devicePixelRatio()))
    assert pixel == view._bar_color(view.model.by_id["bad"]), pixel
    # 直接投递悬停事件，以免后台窗口争用桌面用户的物理指针。
    app.sendEvent(view, QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(view.mapToGlobal(pos)),
                                    Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    wait_for_scene(lambda: view._tip_id == "bad" and not view._tip_box.isEmpty(), "悬停提示")
    activated = []
    view.span_activated.connect(activated.append)
    QTest.mouseClick(view, Qt.LeftButton, pos=pos)
    assert activated == ["bad"] and view._pinned == "bad"
    QTest.qWait(60)
    QTest.mouseClick(view, Qt.LeftButton, pos=view._close_box.center().toPoint())
    wait_for_scene(lambda: not view._tip_id and view._tip_box.isEmpty(), "关闭详情")
    for key in ("child", "root"):
        arrow = view._layout[key].arrow.center().toPoint()
        QTest.mouseClick(view, Qt.LeftButton, pos=arrow)
        assert key in view.collapsed
        wait_for_scene(lambda: not view._frame_timer.isActive(), "收起行")
    assert view._shown == {"root", "event"}
    for key in (Qt.Key_Home, Qt.Key_Right, Qt.Key_Down, Qt.Key_Down, Qt.Key_Right):
        QTest.keyClick(view, key)
    assert not view.collapsed and view._current == "child"
    wait_for_scene(lambda: len(view._layout) == 6, "恢复行位置")
    assert view._layout["bad"].y < view._layout["ok"].y
    print("[通过] 像素、悬停、固定详情、关闭和多级折叠")

    start = QPoint(round(view._x(2)), int(view._stats_h + 12))
    end = QPoint(round(view._x(7)), start.y())
    QTest.mousePress(view, Qt.LeftButton, pos=start)
    assert abs(view.position - 2) < 0.1
    app.sendEvent(view, QMouseEvent(QEvent.MouseMove, QPointF(end), QPointF(view.mapToGlobal(end)),
                                    Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
    QTest.mouseRelease(view, Qt.LeftButton, pos=end)
    assert abs(view.position - 7) < 0.1 and view.stats.errors == 1
    view.seek(3)
    assert view.stats.errors == 0 and "ok" not in view._shown
    view.filter("调用", ("group", "乙"))
    wait_for_scene(lambda: view._rows["first"].emphasis.value < 0.5, "弱化非匹配行")
    assert view._rows["bad"].emphasis.value == 1
    view.resize(416, 322)
    theme.toggle()
    app.processEvents()
    assert view._cols == 3 and view.grab().toImage() != shot
    view.replay()
    wait_for_scene(lambda: view.position > 0.05, "播放")
    view.hide()
    frozen = view.position
    QTest.qWait(120)
    assert view.position == frozen and not view._frame_timer.isActive() and view.playing
    view.show()
    wait_for_scene(lambda: view.position > frozen, "恢复播放")
    QTest.keyClick(view, Qt.Key_Space)
    assert not view.playing
    view.speed = 30
    ended = []
    view.finished.connect(lambda: ended.append(view.position))
    view.play()
    wait_for_scene(lambda: bool(ended), "播放完毕")
    assert ended == [10] and not view.playing
    view.set_reduced_motion(True)
    view.set_model(TraceModel([TraceSpan("root", "调用", 0, 1)] + [
        TraceSpan(str(i), str(i), 0, 1, parent_id="root") for i in range(240)
    ]))
    QTest.keyClick(view, Qt.Key_End)
    assert view._scroll.value() > 0 and view._visible[-1].span.span_id == "239"
    assert len(view._visible) <= 8
    assert set(view._layout) == {row.span.span_id for row in view._visible}
    assert "root" not in view._layout and view._centers["root"] < 0
    assert view._branches["root"] == view._layout["239"].y
    assert not view.grab().isNull()
    QTest.keyClick(view, Qt.Key_Home)
    assert view._scroll.value() == 0 and "root" in view._layout
    assert "239" not in view._layout and len(view._centers) == 241
    view.set_collapsed("root", True)
    assert set(view._layout) == {"root"} and not view._scroll.isVisible()
    view.set_model(TraceModel([]))
    assert not view._scroll.isVisible() and not view._layout
    view.grab()
    delete(view)
    app.processEvents()
    print("[通过] 拖动定位、搜索、窄栏、切页、结束信号、长列表和空态")


if __name__ == "__main__":
    with checked_callbacks():
        main()
