# -*- coding: utf-8 -*-
"""逐帧核对浮层入场、宿主变化、堆叠和中断清理。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

from InstructionX_UIKit.components import Message, Notification, Popover
from InstructionX_UIKit._screen import window_screen
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def advance(animation, percent):
    animation.setCurrentTime(animation.duration() * percent // 100)


def flush():
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_stack(cls):
    host = QWidget()
    host.setGeometry(40, 50, 580, 430)
    host.show()
    flush()

    def create():
        if cls is Message:
            return Message.info(host, "提示", duration=0)
        return Notification.info(host, "提示", "内容", duration=0)

    wait_for_scene(lambda: host.windowHandle().isExposed()
                   and host.geometry() == host.windowHandle().geometry(), "宿主完成初次布局")
    first, second = create(), create()
    timer = second._dismiss_timer if cls is Message else second._timer
    assert not timer.isActive()
    start, end = second.pos(), second._target_pos()
    assert start != end and end.y() > first._target_pos().y()
    advance(second._slide, 40)
    advance(second._fade, 40)
    assert 0 < second.windowOpacity() < 1
    assert 0 < (second.pos() - end).manhattanLength() < (start - end).manhattanLength()
    first.close()
    assert first not in cls._active
    assert first._fade.state() == first._slide.state() == QAbstractAnimation.Stopped
    advance(second._slide, 100)
    advance(second._fade, 100)
    assert second.pos() == second._target_pos() and second.y() < end.y()
    assert second.windowOpacity() == 1
    wait_for_scene(lambda: second.windowHandle().isExposed()
                   and second.geometry() == second.windowHandle().geometry(), "提示实际显示")
    before = second.pos()
    host.move(host.pos() + QPoint(20, 12))
    host.resize(host.width() + 40, host.height())
    flush()
    wait_for_scene(lambda: second.pos() == second._target_pos() and second.pos() != before,
                   "提示随宿主移动并重新堆叠")
    third = create()
    second.deleteLater()
    flush()
    assert not isValid(second) and cls._active == [third]
    advance(third._slide, 100)
    advance(third._fade, 100)
    assert third.pos() == third._target_pos()
    third.dismiss()
    advance(third._fade, 40)
    assert 0 < third.windowOpacity() < 1
    advance(third._fade, 100)
    assert not cls._active and not third.isVisible()
    current = create()
    host.deleteLater()
    flush()
    flush()
    assert not cls._active and not isValid(current)
    print(f"[通过] {cls.__name__} 淡入淡出、宿主随动、入场中重排、关闭和直删")


def check_popover():
    host = QWidget()
    host.resize(560, 370)
    host.move(window_screen(host).availableGeometry().center() - host.rect().center())
    anchor = QWidget(host)
    anchor.setGeometry(245, 168, 70, 30)
    host.show()
    flush()
    card = Popover("浮层", "内容", parent=host)
    for i in range(40):
        position = ("top", "right", "bottom", "left")[i % 4]
        card.show_for(anchor, position)
        assert card.placement() == position
        assert len(card.findChildren(QPropertyAnimation)) == 2
        assert card.windowOpacity() == 0
        advance(card._anim_pos, 25)
        advance(card._anim_opacity, 25)
        assert 0 < card.windowOpacity() < 1
        if i % 5:
            advance(card._anim_pos, 100)
            advance(card._anim_opacity, 100)
            assert card.windowOpacity() == 1
            assert card.pos() == card._compute_pos(anchor, position)
        card.hide()
        assert card._anim_pos.state() == card._anim_opacity.state() == QAbstractAnimation.Stopped
    host.close()
    print("[通过] 气泡卡片四个方位重复开关 40 次，复用两条动画，隐藏时停止")


def check_confirm(host):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton
    from InstructionX_UIKit.components import Popconfirm

    area = window_screen(host).availableGeometry()
    anchor = QPushButton("确认", host)
    anchor.resize(92, 32)
    anchor.show()
    results = []
    for text in ("这是一个需要用户确认的操作，请先检查所有选项是否正确。", "A" * 80,
                 "第一行\n第二行"):
        popup = Popconfirm(anchor, text, on_result=results.append, parent=host)
        for above in (True, False):
            target = QPoint(area.center().x() - anchor.width() // 2,
                            area.bottom() - 48 if above else area.top() + 30)
            anchor.move(host.mapFromGlobal(target))
            popup.show_popup()
            flush()
            title = popup._title
            lines = title.text().split("\n")
            assert len(lines) > 1 and "".join(lines) == text.replace("\n", "")
            assert all(title.fontMetrics().horizontalAdvance(line) <= title.width() for line in lines)
            assert title.height() >= title.sizeHint().height()
            assert popup._above == above
            rect = popup.geometry()
            assert area.contains(rect)
            if above:
                assert rect.bottom() < target.y()
            else:
                assert rect.top() >= target.y() + anchor.height()
            frame = popup.grab().toImage()
            x = round(popup._arrow_x * frame.devicePixelRatio())
            y = frame.height() - 2 if above else 1
            assert frame.pixelColor(x, y).alpha() > frame.pixelColor(x + 24, y).alpha()
            button = popup.ok_button() if above else popup.cancel_button()
            QTest.mouseClick(button, Qt.LeftButton)
            assert not popup.isVisible() and results[-1] is above
        popup.deleteLater()
        flush()
    anchor.deleteLater()
    flush()
    assert results == [True, False] * 3
    print("[通过] 确认气泡长文本、换行、屏幕上下边界及箭头指向")


def check_wrap(cls):
    host = QWidget()
    host.setGeometry(40, 50, 590, 480)
    host.show()
    flush()

    def create(text):
        if cls is Message:
            return Message.info(host, text, duration=0)
        return Notification.info(host, text, text, duration=0)

    for text in ("第一行\n第二行", "FileName" * 18, "较长的通知内容" * 12):
        short = create("短")
        tall = create(text)
        last = create("末尾")
        for popup in (short, tall, last):
            advance(popup._slide, 100)
            advance(popup._fade, 100)
        assert tall.height() > short.height()
        assert short.geometry().bottom() < tall.y() and tall.geometry().bottom() < last.y()
        if cls is Notification:
            assert tall._title_h > short._title_h and tall._msg_h > short._msg_h
            assert tall._icon_y == short._icon_y and tall._msg_y > short._msg_y
        short.close()
        advance(tall._slide, 100)
        advance(last._slide, 100)
        assert tall.geometry().bottom() < last.y()
        tall.close()
        last.close()
        flush()
    host.close()
    print(f"[通过] {cls.__name__} 多行、长文件名与中文折行，进出场后堆叠不重叠")


def check_anchor_lifecycle():
    from PySide6.QtTest import QTest
    from shiboken6 import delete
    from InstructionX_UIKit.components import AttachmentComposer, Popconfirm
    from tests.perf.qt_workspace import dispose, passive

    host = QWidget()
    passive(host)
    host.resize(620, 460)
    host.move(QApplication.primaryScreen().availableGeometry().center() - host.rect().center())
    holder = QWidget(host)
    holder.setGeometry(28, 26, 560, 370)
    host.show()
    QTest.qWait(90)
    for cls in (Popover, Popconfirm):
        for action in ("hide", "delete", "hide_popup", "reparent"):
            anchor = QWidget(holder)
            anchor.setGeometry(158, 106, 102, 36)
            anchor.show()
            if cls is Popover:
                popup = cls("提示", "跟随")
                passive(popup)
                popup.show_for(anchor, "bottom")
                advance(popup._anim_pos, 100)
                advance(popup._anim_opacity, 100)
            else:
                popup = cls(anchor, "确认")
                passive(popup)
                popup.show_popup()
            flush()
            before = popup.pos()
            assert len(popup._follow._targets) == 3
            holder.move(holder.pos() + QPoint(4, 4))
            anchor.move(anchor.pos() + QPoint(16, 8))
            expected = before + QPoint(20, 12)
            wait_for_scene(lambda: (popup.pos() - expected).manhattanLength() <= 1, "嵌套锚点移动")
            assert popup.isVisible()
            anchor.move(18, 23)
            if action == "hide":
                anchor.hide()
            elif action == "delete":
                delete(anchor)
            elif action == "hide_popup":
                popup.hide()
            else:
                anchor.setParent(host)
            flush()
            assert not popup.isVisible() and not popup._follow._targets
            assert not popup._follow._timer.isActive()
            dispose(popup)
    composer = AttachmentComposer(models=["甲", "乙"], parent=host)
    composer.setGeometry(30, 90, 530, 200)
    composer.show()
    flush()
    button = composer.tool_widget("model")
    passive(button.menu)
    button.click()
    flush()
    before = button.menu.pos()
    composer.move(58, 110)
    wait_for_scene(lambda: (button.menu.pos() - button._menu_position()).manhattanLength() <= 1,
                   "模型下拉菜单跟随编辑框")
    assert before != button.menu.pos() and button.menu.isVisible()
    button.hide()
    assert not button.menu.isVisible() and not button._follow._targets
    dispose(host)
    print("[通过] 嵌套锚点和模型菜单移动、隐藏、销毁、换父级与延迟任务取消")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    check_stack(Message)
    check_stack(Notification)
    check_popover()
    check_anchor_lifecycle()
    host = QWidget()
    host.setGeometry(40, 50, 580, 430)
    host.show()
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        flush()
        check_confirm(host)
        check_wrap(Message)
        check_wrap(Notification)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
