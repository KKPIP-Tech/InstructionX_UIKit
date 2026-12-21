# -*- coding: utf-8 -*-
"""长按确认的可中断计时、输入隔离、窄栏排版与安全退出。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent, QAccessible, QMouseEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager, T
from InstructionX_UIKit.density import DensityManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components.hold_to_button import HoldToButton


def check_transition(button):
    """分别采样同一完成文案的描边前、中、后，排除背景扫光影响。"""
    def paint(ms):
        image = QImage(button.size(), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.setFont(button.font())
            button._paint_labels(painter, QRectF(button.rect()), button.width(), QColor(Qt.black), ms)
        return image

    before, middle, after = (paint(ms) for ms in (110, 150, 280))
    assert before != middle and middle != after
    assert after == paint(480)
    button.set_reduced_motion(True)
    assert paint(0) == after
    button.set_reduced_motion(False)


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    w = HoldToButton("按住清空", duration=800, title="清空项目", description="说明" * 12,
                     name="<b>very-long-filename-0123456789.file</b>", detail="2 项", badge="A")
    w.resize(272, 100)
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.show()
    b = w.button()
    wait_for_scene(lambda: b._active and b.isVisible(), "可按住的按钮")
    assert w.focusProxy() is b and w._name.textFormat() == Qt.PlainText
    assert QAccessible.queryAccessibleInterface(b).role() == QAccessible.Role.Button
    for width in (240, 640):
        w.resize(width, w.height())
        QTest.qWait(30)
        for label in (w._name, w._description, w._detail):
            assert label.height() >= label.heightForWidth(label.width()), (width, label.text())
    for value in (-1, 0, 0.1, True):
        try:
            w.set_duration(value)
        except ValueError:
            pass
        else:
            raise AssertionError(value)
    assert w.duration() == 800
    done, canceled, values = [], [], []
    w.confirmed.connect(lambda: done.append(w.phase()))
    w.canceled.connect(lambda: canceled.append(w.phase()))
    w.progress_changed.connect(values.append)

    def press():
        QTest.mousePress(b, Qt.LeftButton)
        wait_for_scene(lambda: w.phase() == "holding" and w.progress() > 0.04, "开始填充")

    def release():
        QTest.mouseRelease(b, Qt.LeftButton)

    QTest.mouseClick(b, Qt.RightButton)
    b.click()
    assert w.phase() == "idle" and not done
    start = b.grab().toImage()
    press()
    wait_for_scene(lambda: w.progress() >= 0.25, "进度可见")
    assert start != b.grab().toImage()
    before = w.progress()
    release()
    assert w.phase() == "release" and canceled == ["release"]
    wait_for_scene(lambda: w.progress() < before, "进度回落")
    QTest.mousePress(b, Qt.LeftButton)
    assert 0 < w.progress() < before
    release()
    wait_for_scene(lambda: w.phase() == "idle", "回到待机")
    assert w.progress() == 0 and not done
    def move_outside():
        point = QPointF(-8, -8)
        app.sendEvent(b, QMouseEvent(QEvent.MouseMove, point, b.mapToGlobal(point),
                                     Qt.NoButton, Qt.LeftButton, Qt.NoModifier))

    for stop in (lambda: QTest.keyClick(b, Qt.Key_Escape),
                 move_outside,
                 lambda: app.sendEvent(b, QEvent(QEvent.WindowDeactivate)),
                 lambda: app.sendEvent(b, QEvent(QEvent.FocusOut)),
                 lambda: w.setDisabled(True), w.hide, w.cancel,
                 lambda: w.set_subject("替换对象"), lambda: w.set_text("新操作"),
                 lambda: w.set_duration(1200)):
        press()
        stop()
        release()
        assert w.phase() == "idle" and w.progress() == 0 and not done, stop
        w.setEnabled(True)
        w.show()
        app.processEvents()
    print("[通过] 提前松开、续接、移出、失焦、隐藏、重配均不会误确认")
    for role in ("primary", "success", "warning", "danger"):
        w.set_color(role)
        assert w.color() == QColor(T("color." + role))
        theme.toggle()
        assert w.color() == QColor(T("color." + role))
    w.set_color(QColor(Qt.yellow))
    w.color().setAlpha(0)
    w.set_icon("send")
    theme.toggle()
    assert w.color() == QColor(Qt.yellow)
    w.set_color(w.color().name())
    try:
        w.set_color("错误颜色")
    except ValueError:
        pass
    else:
        raise AssertionError("不接受无效颜色")
    assert w.color() == QColor(Qt.yellow)
    w.set_text("按住发布", "已确认发布", holding_text="剩余 {seconds} 秒 · {percent}%")
    w.set_text("按住同步")
    assert w.display_text() == "按住同步" and w.done_text() == "已确认发布"
    press()
    start_color = b.grab().toImage()
    w.set_color(QColor(Qt.black))
    assert w.phase() == "holding" and start_color != b.grab().toImage()
    assert "剩余" in w.display_text() and "%" in w.display_text() and "{" not in w.display_text()
    w.set_text("继续", holding_text="正在确认")
    assert w.phase() == "idle" and not done
    release()
    w.set_duration(180)
    press()
    wait_for_scene(lambda: bool(done), "鼠标确认")
    release()
    QTest.mouseClick(b, Qt.LeftButton)
    assert done == ["done"] and w.progress() == 1.0
    assert min(values) == 0.0 and max(values) == 1.0
    assert w.display_text() == "已确认发布"
    check_transition(b)
    completed = b.grab().toImage()
    theme.toggle()
    assert completed != b.grab().toImage()
    wait_for_scene(lambda: w.phase() == "reset", "完成后消退")
    wait_for_scene(lambda: w.phase() == "idle" and not b._frame_timer.isActive(), "自动复原并停止")
    w.set_prompt("")
    w.set_subject("")
    w.set_size("md")
    w.set_reduced_motion(True)
    app.processEvents()
    assert w.size_name() == "md" and w.height() == b.height()
    density = DensityManager(w)
    for card in (False, True):
        w.set_prompt("同步" if card else "", "生成预览" if card else "")
        for mode in ("compact", "touch", "standard"):
            density.apply(mode)
            wait_for_scene(lambda: b.height() == density.spec.control_height and
                           w.height() == w.sizeHint().height(), "密度切换同步外框")
            assert w.rect().contains(b.geometry())
            if card:
                assert w._head.height() >= w._icon.height()
                assert w._head.geometry().bottom() < b.geometry().top()
            else:
                assert w.height() == b.height()
    w.set_prompt("")
    for i, key in enumerate((Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter), 2):
        QTest.keyPress(b, key)
        app.sendEvent(b, QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier, "", True))
        QTest.mouseClick(b, Qt.LeftButton)
        assert w.phase() == "holding" and len(done) == i - 1
        wait_for_scene(lambda: len(done) == i, "键盘长按")
        QTest.keyRelease(b, key)
        assert w.phase() == "done" and len(done) == i
        w.reset()
    w.confirmed.connect(w.reset)
    press()
    wait_for_scene(lambda: len(done) == 5, "确认回调可重置")
    assert w.phase() == "idle"
    release()
    press()
    delete(w)
    theme.toggle()
    app.processEvents()
    print("[通过] 鼠标键盘互斥、单次确认、亮暗、紧凑模式、降低动效及销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
