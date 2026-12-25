# -*- coding: utf-8 -*-
"""调用瀑布图公开接口、控件联动与状态恢复。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components.trace_waterfall import TraceSpan, TraceWaterfall
from tests.test_trace_model import samples


def check_append(w):
    view = w._view
    w.set_spans([])
    w.set_speed(2)
    positions = []
    connection = w.position_changed.connect(positions.append)
    w.append_spans(samples())
    assert positions == [10] and w._play.isEnabled()
    wait_for_scene(lambda: not view._frame_timer.isActive(), "追加首批记录")
    w.set_query("调用")
    w.set_collapsed("child", True)
    w._compact.setCurrentIndex(4)
    assert w._choice == ("failed", "")
    first = view._rows["first"]
    w.append_span(dict(span_id="more", name="更多调用", start=10, end=11, group="新增"))
    assert w.position() == 11 and w._choice == ("failed", "")
    assert w._compact.currentData() == w._choice and w.query() == "调用"
    assert w.is_collapsed("child") and w.speed() == 2 and first is view._rows["first"]
    w.append_span(TraceSpan("extra", "调用", 4, 6, "child"))
    assert "extra" not in view._shown and list(view._rows) == [s.span_id for s in w.spans()]
    assert w.reveal_span("extra", highlight=True)
    assert not w.query() and view._rows["bad"].emphasis.target < 1
    before = w.stats()
    w.append_span(TraceSpan("later", "调用", 11, 12))
    assert w.position() == 6 and w.stats() == before and w.duration() == 12
    assert view._pinned == "extra" and view._rows["later"].emphasis.target < 1
    prior = w.spans()
    try:
        w.append_spans([TraceSpan("good", "合法", 0, 6), w.span("extra")])
    except ValueError:
        pass
    else:
        raise AssertionError("重复区间未拒绝")
    assert w.spans() is prior and not w.span("good") and view._pinned == "extra"
    w.clear_highlights()
    w.seek(12)
    w.append_span(TraceSpan("stop", "回看", 12, 13), follow=False)
    assert w.position() == 12
    w.append_span(TraceSpan("end", "跟随", 13, 14), follow=True)
    assert w.position() == 14
    w.replay()
    w.append_span(TraceSpan("later2", "下一步", 14, 15))
    assert w.position() == 0 and w.is_playing()
    w.pause()
    w.set_spans([])
    positions.clear()
    w.append_spans(TraceSpan(str(i), "追加", i, i + 1) for i in range(50))
    wait_for_scene(lambda: not view._frame_timer.isActive(), "自动滚动到底部")
    assert positions == [50] and view._scroll.value() == view._scroll.maximum() > 0
    view._scroll.setValue(10)
    w.append_span(TraceSpan("last", "保持滚动", 50, 52))
    wait_for_scene(lambda: not view._frame_timer.isActive(), "手动滚动优先")
    assert view._scroll.value() == 10 and w.position() == 52
    w.hide()
    w.append_span(TraceSpan("hidden", "后台", 52, 53))
    assert w.position() == 53 and not view._frame_timer.isActive()
    w.show()
    w.disconnect(connection)
    w.set_spans([])
    print("[通过] 实时追加、回看、折叠和筛选保留、自动跟随和隐藏更新")


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    # X11 的顶层窗口经过物理像素取整。用子控件精确覆盖每个逻辑宽度。
    host = QWidget()
    host.setAttribute(Qt.WA_ShowWithoutActivating)
    host.resize(980, 540)
    w = TraceWaterfall(title="记录", parent=host)
    w.resize(800, 440)
    host.show()
    app.processEvents()
    assert not w.spans() and w.duration() == 0 and not w._play.isEnabled()
    check_append(w)
    w.set_spans(samples())
    app.processEvents()
    assert len(w.spans()) == 6 and w.span("bad").status == "failed" and w.span("无") is None
    w.set_query("再次")
    assert w.query() == "再次" and w._view._rows["bad"].emphasis.target < 1
    w.focus_search()
    QTest.keyClick(w._search, Qt.Key_Escape)
    assert not w.query()
    w._buttons[1].click()
    assert w._choice == ("group", "乙")
    for width in (380, 800, 395, 856):
        w.resize(width, 440)
        app.processEvents()
        assert w.minimumSizeHint().width() <= width == w.width()
        assert w._compact.isVisible() == (width < 400)
        assert w._compact.currentData() == ("group", "乙") and w._buttons[1].isChecked()
        assert not w._rate.geometry().intersects(w._restart.geometry())
    w._buttons[1].click()
    assert w._choice is None
    manager = DensityManager(w)
    for density in ("compact", "touch", "standard"):
        manager.apply(density)
        w.set_spans(samples())
        for width in (900, 570, 530, 500, 466, 380, 620):
            w.resize(width, 456)
            app.processEvents()
            assert w.minimumSizeHint().width() <= width == w.width()
            for button in w._buttons:
                assert button.height() == manager.spec.control_height
                if button.isVisible():
                    assert button.width() >= button.sizeHint().width()
        if density == "touch":
            assert w.reveal_span("bad")
            wait_for_scene(lambda: not w._view._tip_box.isEmpty(), "触控详情")
            v = w._view
            target = manager.spec.hit_target
            assert v._layout["root"].arrow.width() == v._layout["root"].arrow.height() == target
            assert v._body_top - v._stats_h == target and v._close_box.height() == target
            assert v._layout["bad"].height == target
    print("[通过] 不同密度下的图例宽度、触控目标和重新载入")
    w.set_stats_visible(False)
    assert w._view._stats_h == 0
    w.set_collapsed("child", True)
    assert w.is_collapsed("child") and not w.set_collapsed("bad", True)
    w.seek(3)
    assert w.position() == 3 and w.stats().errors == 0
    try:
        w.set_spans([w.span("bad")])
    except ValueError:
        pass
    else:
        raise AssertionError("错误输入未拒绝")
    assert w.position() == 3 and len(w.spans()) == 6
    for value in (-2, 0, True, float("nan")):
        try:
            w.set_speed(value)
        except ValueError:
            pass
        else:
            raise AssertionError(value)
    for speed in (0.7, 2, 1.25, 3, 5):
        w.set_speed(speed)
        assert w.speed() == speed and w._rate.count() <= 6
    w.set_reduced_motion(True)
    w._restart.click()
    assert w.is_playing() and w.reduced_motion()
    wait_for_scene(lambda: w.position() > 0.1, "播放进度")
    w._play.click()
    assert not w.is_playing()
    old = w.position()
    QTest.qWait(60)
    assert w.position() == old
    w._play.click()
    w.set_spans(TraceSpan(str(i), "阶段", 0, 1, group=str(i)) for i in range(16))
    app.processEvents()
    assert w._compact.isVisible() and not w._buttons
    assert not w.is_playing() and w.position() == 1
    w.set_reduced_motion(False)
    w.set_spans([TraceSpan("a", "批次", 0, 4), TraceSpan("b", "任务", 0, 4, parent_id="a")] + [
        TraceSpan(str(i), "子任务", 1, 3, parent_id="b") for i in range(150)
    ])
    events, activated = [], []
    w.span_activated.connect(activated.append)
    w.collapsed_changed.connect(lambda *args: events.append(args))
    w.set_collapsed("a", True)
    w.set_collapsed("b", True)
    w.replay()
    assert not w.reveal_span("不存在") and w.is_playing() and w.is_collapsed("a")
    assert w.reveal_span("131") and not w.is_playing()
    v = w._view
    wait_for_scene(lambda: not v._tip_box.isEmpty() and not v._frame_timer.isActive(), "选中屏外行")
    assert v._pinned == "131" and v._scroll.value() > 0 and w.position() == 3
    assert events[-2:] == [("a", False), ("b", False)] and not activated
    before = v._tip_box.center()
    v._scroll.setValue(v._scroll.value() + 50)
    wait_for_scene(lambda: (not v._tip_box.isEmpty() and v._tip_box.center() != before
                           and not v._frame_timer.isActive()), "详情跟随滚动")
    assert w.reveal_span("1", pin=False) and v._current == "1" and not v._pinned
    w.set_query("子任务")
    w._compact.setCurrentIndex(1)
    w.clear_highlights()
    assert not w.query() and not w._choice and not v._current and w.position() == 3
    print("[通过] 多级展开、定位屏外行、详情跟随及清除高亮")
    theme.toggle()
    w.grab()
    w.replay()
    delete(w)
    delete(host)
    app.processEvents()
    print("[通过] 回放控制、图例窄栏、检索、重配与销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
