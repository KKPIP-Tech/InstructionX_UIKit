# -*- coding: utf-8 -*-
"""逐帧验证属性动画、重放与中断时的所有权。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QAbstractAnimation, QEvent, QParallelAnimationGroup
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from InstructionX_UIKit.anim import property as A


def flush():
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def check_lifetime(host):
    import gc
    import weakref

    for effect in (A.fade_in, A.swing, A.flash_highlight, A.gradient_text_flow,
                   A.pulse_glow, A.button_morph_loading):
        widget = QPushButton("按钮", host) if effect is A.button_morph_loading else QLabel("演示", host)
        widget.resize(132, 48)
        widget.show()
        refs = []
        for i in range(32):
            handle = effect(widget, duration=60)
            if effect is A.button_morph_loading:
                handle.setCurrentTime(115 if i % 2 else 30)
                handle.restore()
            else:
                handle.setCurrentTime(60 if i % 2 else 30)
                handle.stop()
            refs.append(weakref.ref(handle))
            flush()
        gc.collect()
        flush()
        assert handle.state() == QAbstractAnimation.Stopped
        assert not widget.findChildren(QAbstractAnimation), effect.__name__
        assert not widget.findChildren(A._DeleteGuard)
        assert not host.findChildren(A._SnapshotOverlay)
        assert sum(ref() is not None for ref in refs) == 1
        assert widget.isVisible() and widget.isEnabled()
        widget.deleteLater()
        flush()
    print("[通过] 属性动画重复播放和中断后释放已停止对象，外部保留句柄可查询")


def check_parallel(host):
    label = QLabel("组合", host)
    label.show()
    group = QParallelAnimationGroup(host)
    for effect in (A.slide_in, A.zoom_in):
        anim = effect(label, duration=120)
        group.addAnimation(anim)
    group.start()
    group.setCurrentTime(60)
    flush()
    assert group.animationCount() == 2
    assert all(group.animationAt(i).group() is group for i in range(2))
    group.stop()
    flush()
    assert label.isVisible() and not host.findChildren(A._SnapshotOverlay)
    assert group.animationCount() == 2
    group.deleteLater()
    label.deleteLater()
    flush()
    print("[通过] 组合动画停止后还原快照，成员仍由动画组持有")


def check_filters(host):
    from PySide6.QtCore import QPointF

    button = QPushButton("悬停与涟漪", host)
    button.resize(180, 56)
    button.show()
    for _ in range(24):
        previous = A.hover_lift(button, use_shadow=False)
        previous._lift()
        previous._anim.setCurrentTime(50)
        active = A.hover_lift(button, dy=6)
        assert button.isVisible() and previous.overlay is None
        assert button.findChildren(A._HoverLiftFilter) == [active]
        previous.uninstall()
        assert button._uik_hover_filter is active
        active.uninstall()
        active.uninstall()
        ripple = A.ripple(button)
        assert A.ripple(button) is ripple
        for _ in range(4):
            ripple.start(QPointF(20, 20)).setCurrentTime(80)
        A.clear_ripple(button)
        A.clear_ripple(button)
        flush()
        assert not button.findChildren(A._HoverLiftFilter)
        assert not button.findChildren(A._RippleFilter)
        assert not button.findChildren(QAbstractAnimation)
        assert not host.findChildren(A._SnapshotOverlay)
    button.deleteLater()
    flush()
    print("[通过] 悬停与涟漪重复安装、触发和中途卸载均不累积监听")


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.resize(620, 480)
    host.show()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        flush()
        check_lifetime(host)
        check_parallel(host)
        check_filters(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
