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

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components.trace_waterfall import TraceSpan, TraceWaterfall
from tests.test_trace_model import samples


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    w = TraceWaterfall(title="记录")
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.show()
    app.processEvents()
    assert not w.spans() and w.duration() == 0 and not w._play.isEnabled()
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
        assert w.width() == width
        assert w._compact.isVisible() == (width < 400)
        assert w._compact.currentData() == ("group", "乙") and w._buttons[1].isChecked()
        assert not w._rate.geometry().intersects(w._restart.geometry())
    w._buttons[1].click()
    assert w._choice is None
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
    theme.toggle()
    w.grab()
    w.replay()
    delete(w)
    app.processEvents()
    print("[通过] 回放控制、图例窄栏、检索、重配与销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
