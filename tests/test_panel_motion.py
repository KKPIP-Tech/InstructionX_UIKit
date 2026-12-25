# -*- coding: utf-8 -*-
"""控制动画时间逐帧核对面板的可见位置、反向切换和尺寸变化。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import components as C
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def phase(animation, percent):
    animation.setCurrentTime(animation.duration() * percent // 100)


def check_drawer(host):
    for position, delta in (("left", QPoint(26, 0)), ("right", QPoint(-26, 0)),
                            ("top", QPoint(0, 26)), ("bottom", QPoint(0, -26))):
        host.resize(590, 420)
        drawer = C.Drawer(host, position=position, title="内容", size=230)
        panel = drawer.panel()
        horizontal = position in ("left", "right")

        def visible():
            rect = panel.geometry().intersected(drawer.rect())
            if not rect.isEmpty():
                if position == "left":
                    assert rect.left() == 0
                elif position == "right":
                    assert rect.right() == drawer.width() - 1
                elif position == "top":
                    assert rect.top() == 0
                else:
                    assert rect.bottom() == drawer.height() - 1
                assert rect.height() == drawer.height() if horizontal else rect.width() == drawer.width()
            return rect.width() if horizontal else rect.height()

        def advance(percent):
            phase(drawer._anim, percent)
            phase(drawer._fade, percent)

        drawer.open()
        advance(30)
        extent = visible()
        assert 0 < extent < 230
        host.resize(670, 500)
        assert extent == visible() and drawer.size() == host.size()
        drawer.open()
        assert extent == visible()
        advance(100)
        assert visible() == 230
        drawer.close()
        advance(20)
        extent, alpha = visible(), drawer._overlay_alpha
        assert 0 < extent < 230 and 0 < alpha < 1
        host.resize(640, 470)
        assert extent == visible()
        drawer.open()
        assert extent == visible() and alpha == drawer._overlay_alpha
        advance(100)
        assert visible() == 230
        grip = drawer._grip
        assert panel.childAt(grip.geometry().center()) is grip
        point = grip.rect().center()
        QTest.mousePress(grip, Qt.LeftButton, pos=point)
        QTest.mouseMove(grip, point + delta)
        assert visible() == drawer.panel_size() == 256
        # 手柄已随第一次移动重新定位，第二次在新位置上再拖一段，直接松手。
        QTest.mouseRelease(grip, Qt.LeftButton, pos=point + delta)
        assert visible() == drawer.panel_size() == 282
        QTest.keyClick(drawer, Qt.Key_Escape)
        advance(100)
        assert not drawer.isVisible() and not panel.isVisible()
        drawer.open()
        advance(20)
        drawer.hide()
        for animation in (drawer._anim, drawer._fade):
            assert animation.state() == QAbstractAnimation.Stopped
        drawer.open()
        assert visible() == 0
        advance(100)
        assert visible() == 282
        drawer.hide()
        drawer.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 四边抽屉滑入滑出、宿主缩放、反向、拖动和中断重开")


def check_collapse(host):
    def sync():
        for _ in range(4):
            QApplication.sendPostedEvents(None, QEvent.LayoutRequest)

    collapse = C.Collapse(parent=host)
    collapse.resize(220, 600)
    collapse.add_panel("折叠", "这是需要换行的正文。" * 14)
    collapse.show()
    sync()
    panel = collapse._panels[0]
    area = panel._content_area

    def height(percent):
        phase(panel._anim, percent)
        sync()
        return area.height()

    QTest.mouseClick(panel._header, Qt.LeftButton)
    frames = [height(p) for p in (0, 15, 40, 75, 95, 100)]
    assert frames[0] == 0 and frames[0] < frames[1] < frames[2] < frames[-1], frames
    assert frames == sorted(frames) and frames[-1] - frames[-2] <= 1, frames
    assert area.height() == area.heightForWidth(collapse.width())
    collapse.set_expanded(0, False)
    partial = height(25)
    assert 0 < partial < frames[-1]
    collapse.set_expanded(0, True)
    assert height(0) == partial
    collapse.resize(410, 600)
    sync()
    end = height(95)
    assert abs(height(100) - end) <= 1 and area.height() < frames[-1]
    collapse.set_expanded(0, False)
    assert height(100) == 0 and area.isHidden()
    collapse.hide()
    collapse.deleteLater()
    print("[通过] 折叠面板按宽度换行、动画中反向和终点高度")



def check_carousel(host):
    from InstructionX_UIKit.components.carousel import _DOT_PAD_X, _DOT_PITCH

    for count in (2, 3, 5):
        carousel = C.Carousel(parent=host)
        for _ in range(count):
            carousel.add_page(QWidget())
        carousel.resize(361, 185)
        carousel.show()
        QApplication.processEvents()
        for direction in (-1, 1, 1, -1):
            index = carousel.current_index()
            old = carousel.page(index)
            button = carousel._prev_btn if direction < 0 else carousel._next_btn
            QTest.mouseClick(button, Qt.LeftButton)
            expected = (index + direction) % count
            assert carousel.current_index() == expected
            new = carousel.page(expected)
            last = 0.0
            for percent in range(0, 100):
                phase(carousel._anim, percent)
                if percent in (9, 29):
                    carousel.resize(678 - carousel.width(), 170 + percent)
                width = carousel.width()
                assert new.x() - old.x() == width * direction, (count, percent, old.x(), new.x())
                assert old.size() == new.size() == carousel.size()
                progress = -old.x() * direction / width
                assert last - 1 / width <= progress <= 1
                last = progress
            phase(carousel._anim, 100)
            assert not old.isVisible() and new.geometry() == carousel._viewport.rect()
        dots = carousel._dots
        last_dot = QPoint(dots.width() - _DOT_PAD_X - _DOT_PITCH // 2, dots.height() // 2)
        QTest.mouseClick(dots, Qt.RightButton, pos=last_dot)
        assert carousel.current_index() == 0
        QTest.mouseClick(dots, Qt.LeftButton, pos=last_dot)
        assert carousel.current_index() == count - 1
        phase(carousel._anim, 100)
        QTest.keyClick(carousel._next_btn, Qt.Key_Space)
        assert carousel.current_index() == 0
        phase(carousel._anim, 100)
        carousel.hide()
        carousel.deleteLater()
    print("[通过] 两页、三页和五页轮播前后切换逐帧核对方向、接缝与缩放")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    host = QWidget()
    host.setGeometry(40, 40, 590, 420)
    host.show()
    app.processEvents()
    check_drawer(host)
    check_collapse(host)
    check_carousel(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
