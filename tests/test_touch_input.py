# -*- coding: utf-8 -*-
"""以 Qt 合成触屏验证实际命中、操作结果和密度往返。"""

from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QObject, QParallelAnimationGroup, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from InstructionX_UIKit import DENSITY_PROFILES, DensityManager, ThemeManager
from InstructionX_UIKit.components import Rating, SegmentedControl
from tests.perf.qt_window_check import checked_callbacks


class TouchProbe(QObject):
    """在 Qt 将触摸序列分派给控件之前计数，排除直接调用槽函数的情况。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.starts = self.ends = 0
        self.device = QTest.createTouchDevice()
        parent.windowHandle().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.TouchBegin:
            self.starts += 1
        elif event.type() == QEvent.TouchEnd:
            self.ends += 1
        return False

    def tap(self, widget, point):
        root = self.parent()
        assert widget.rect().contains(point), (widget, point, widget.rect())
        dest = widget.mapTo(root, point)
        assert root.rect().contains(dest)
        before = (self.starts, self.ends)
        QTest.touchEvent(root, self.device).press(0, dest, root).commit()
        QTest.qWait(10)
        QTest.touchEvent(root, self.device).release(0, dest, root).commit()
        QTest.qWait(10)
        assert (self.starts, self.ends) == (before[0] + 1, before[1] + 1)


def check_segments(control, probe, density):
    assert min(control._item_widths()) >= DENSITY_PROFILES["touch"].hit_target
    changes = []
    link = control.currentChanged.connect(changes.append)
    try:
        control.set_current(0, animate=False, emit=False)
        for index in (1, 2, 0):
            rect = control._item_rects()[index]
            probe.tap(control, QPoint(int(rect.left()) + 1, 1))
            assert control.current() == index
            probe.tap(control, QPoint(int(rect.right()) - 1, control.height() - 1))
            assert control.current() == index
        control.set_item_enabled(1, False)
        probe.tap(control, control._item_rects()[1].center().toPoint())
        assert control.current() == 0 and changes == [1, 2, 0], changes
        control.set_item_enabled(1, True)
        control.set_current(2)
        for key in ("compact", "standard", "touch", "standard", "compact", "touch"):
            density.apply(key)
            QTest.qWait(10)
            assert control.sizeHint().height() == control.height()
            assert control._thumb_target(2) == (control._thumb_x, control._thumb_w)
        QTest.qWait(240)
        assert control._thumb_target(2) == (control._thumb_x, control._thumb_w)
        assert len(control.findChildren(QParallelAnimationGroup)) == 1
    finally:
        control.disconnect(link)


def check_rating(rating, probe, density):
    side = DENSITY_PROFILES["touch"].hit_target
    assert rating.sizeHint().toTuple() == (5 * side, side)
    rating.set_read_only(False)
    for half in (False, True):
        rating.set_allow_half(half)
        for index in range(5):
            for edge in (1, side - 1):
                probe.tap(rating, QPoint(side * index + edge, edge))
                expected = index + (0.5 if half and edge < side / 2 else 1)
                assert rating.value() == expected, (index, expected, rating.value())
        rating.set_star_size(14)
        assert rating.height() == side and rating.sizeHint().width() == 5 * side
    rating.set_read_only(True)
    probe.tap(rating, QPoint(2, 4))
    assert rating.value() == 5
    density.apply("standard")
    QApplication.processEvents()
    assert rating.height() == DENSITY_PROFILES["standard"].control_height
    assert rating.sizeHint().width() == 5 * rating.star_size() + 4 * rating._gap
    rating.set_star_size(None)
    density.apply("touch")
    QApplication.processEvents()


def main():
    app = QApplication.instance() or QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    root = QWidget()
    root.setAttribute(Qt.WA_ShowWithoutActivating)
    layout = QVBoxLayout(root)
    segments = SegmentedControl(["甲", "乙", "丙"], parent=root)
    layout.addWidget(segments)
    rating = Rating(parent=root)
    layout.addWidget(rating)
    density = DensityManager(root)
    density.apply("touch")
    root.show()
    QTest.qWait(65)
    probe = TouchProbe(root)
    try:
        for name in ("light", "dark"):
            theme.set_mode(name)
            QTest.qWait(25)
            check_segments(segments, probe, density)
            check_rating(rating, probe, density)
        print(f"[通过] 亮暗主题分段、整星、半星、只读和密度往返，共 {probe.starts} 次 Qt 合成触摸")
    finally:
        root.close()
        root.deleteLater()
        app.processEvents()
    return 0


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
