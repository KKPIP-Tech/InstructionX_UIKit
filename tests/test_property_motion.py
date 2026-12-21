# -*- coding: utf-8 -*-
"""逐帧验证属性动画、重放与中断时的所有权。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import (
    QAbstractAnimation, QEvent, QParallelAnimationGroup, QSequentialAnimationGroup,
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QStackedWidget, QWidget

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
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


def check_highlight_shutdown(host):
    """窗口和句柄可以任意顺序退出。结束后读取句柄不应再更新覆盖层。"""
    from shiboken6 import delete, isValid

    for action in ("关闭窗口", "删除动画", "中断动画", "自然结束"):
        target = QLabel("保存", host)
        target.show()
        handle = A.flash_highlight(target, duration=400, times=2)
        handle.setCurrentTime(148)
        overlay = target.findChild(A._Overlay)
        assert overlay is not None and overlay._opacity > 0
        if action == "关闭窗口":
            delete(target)
        elif action == "删除动画":
            delete(handle)
        elif action == "中断动画":
            handle.stop()
        else:
            handle.setCurrentTime(800)
        flush()
        assert not isValid(overlay), action
        if isValid(handle):
            handle.setCurrentTime(220)
        if isValid(target):
            assert not target.findChildren(A._Overlay)
            delete(target)
        flush()
    print("[通过] 高亮覆盖层随目标、动画或播放状态释放，已结束的句柄仍可查询")


def check_retained_handles(host):
    """调用方保留已结束的句柄时，内部绘制回调不能占住快照或访问已删除的层。"""
    import gc
    import weakref

    first = QLabel("起始", host)
    second = QLabel("目标", host)
    stack = QStackedWidget(host)
    stack.addWidget(QLabel("前页"))
    stack.addWidget(QLabel("后页"))
    stack.show()
    for create in (lambda: A.pulse_glow(first, loops=1),
                   lambda: A.zoom_in(first),
                   lambda: A.stagger_in(host, children=[first]),
                   lambda: A.cross_fade(first, to=second),
                   lambda: A.slide_transition(first, to=second),
                   lambda: A.page_transition(stack, 1 - stack.currentIndex(), kind="slide"),
                   lambda: A.page_transition(stack, 1 - stack.currentIndex(), kind="fade")):
        for finish in (True, False):
            first.show()
            second.hide()
            handle = create()
            handle.setCurrentTime(handle.duration() // 2)
            refs = [weakref.ref(o._pm) for o in host.findChildren(A._SnapshotOverlay)]
            assert refs
            seen = []
            handle.valueChanged.connect(seen.append)
            if finish:
                handle.setCurrentTime(handle.totalDuration())
            else:
                handle.stop()
            flush()
            gc.collect()
            assert not any(ref() is not None for ref in refs), "已结束的句柄保留了快照"
            seen.clear()
            handle.setCurrentTime(5)
            assert seen and not host.findChildren(A._SnapshotOverlay), "不得断开调用方的监听"
    for widget in (first, second, stack):
        widget.deleteLater()
    flush()
    print("[通过] 自然完成或停止后保留句柄不占用快照，调整进度仅触发外部监听")


def check_handle_destruction(host):
    """直接删除句柄时同样还原控件，多个动效仍共享最后一个会话的占位。"""
    import weakref

    from shiboken6 import delete

    for immediate in (True, False):
        target = QLabel("辉光", host)
        target.show()
        glow = A.pulse_glow(target)
        zoom = A.zoom_in(target, duration=10000)
        zoom.pause()
        glow.setCurrentTime(380)
        image = weakref.ref(glow.sessions[0].hold.pixmap)
        assert image() is zoom.sessions[0].hold.pixmap
        for handle in (glow, zoom):
            if immediate:
                delete(handle)
            else:
                handle.deleteLater()
            flush()
            assert not handle.sessions
            if handle is glow:
                assert target.isHidden() and image() is not None
                assert host.findChildren(A._SnapshotOverlay) == [zoom.sessions[0].overlay]
        assert target.isVisible() and image() is None
        assert not host.findChildren(A._SnapshotOverlay)
        target.deleteLater()
        flush()
    print("[通过] 直接或延迟销毁辉光和缩放句柄时，仅最后一次释放还原控件")


def check_zero_loops(host):
    import gc
    import weakref

    class Target(QLabel):
        hides = 0

        def hideEvent(self, event):
            self.hides += 1
            super().hideEvent(event)

    target = Target("零次播放", host)
    empty_handles = []
    for effect in (A.pulse_glow, A.pulse, A.bounce, A.shake, A.swing, A.float_loop, A.breathing):
        for hidden in (True, False):
            target.setHidden(hidden)
            before = target.hides
            handle = effect(target, loops=0)
            empty_handles.append(weakref.ref(handle))
            assert handle.loopCount() == 0 and handle.state() == QAbstractAnimation.Stopped
            assert not handle.sessions and target.isHidden() == hidden
            assert target.hides == before and not host.findChildren(A._SnapshotOverlay)
        for paused in (False, True):
            handle = effect(target)
            handle.setCurrentTime(50)
            if paused:
                handle.pause()
            handle.setLoopCount(0)
            assert target.isVisible() and not handle.sessions
            assert handle.loopCount() == 0 and handle.state() == QAbstractAnimation.Stopped
            flush()
            assert not host.findChildren(A._SnapshotOverlay)
    gc.collect()
    assert all(ref() is None for ref in empty_handles)
    target.deleteLater()
    flush()
    print("[通过] 七种快照动效零次播放不隐藏目标，运行或暂停时归零立即还原")


def check_glow_visibility():
    """原控件始终隐藏，按快照所在页面和顶层窗口判定是否需要更新。"""
    stack = QStackedWidget()
    page = QWidget()
    stack.addWidget(page)
    stack.addWidget(QWidget())
    target = QLabel("循环辉光", page)
    target.setGeometry(72, 72, 152, 44)
    stack.resize(450, 280)
    stack.show()
    assert QTest.qWaitForWindowExposed(stack, 5000)
    running = QAbstractAnimation.Running
    paused = QAbstractAnimation.Paused
    try:
        glow = A.pulse_glow(target)
        updates = []
        glow.valueChanged.connect(updates.append)
        glow.setCurrentTime(370)
        for hide, show in ((lambda: stack.setCurrentIndex(1), lambda: stack.setCurrentIndex(0)),
                           (stack.showMinimized, stack.showNormal), (stack.hide, stack.show)):
            hide()
            wait_for_scene(lambda: glow.state() == paused, "隐藏后暂停辉光")
            position = glow.currentTime()
            updates.clear()
            QTest.qWait(60)
            assert not updates and glow.currentTime() == position
            show()
            wait_for_scene(lambda: glow.state() == running and glow.currentTime() > position,
                           "返回页面后从原进度继续辉光")
            assert updates

        glow.pause()
        stack.setCurrentIndex(1)
        stack.setCurrentIndex(0)
        assert glow.state() == paused
        for resume in (glow.resume, lambda: glow.setPaused(False), glow.start):
            stack.setCurrentIndex(1)
            resume()
            assert glow.state() == paused
            stack.setCurrentIndex(0)
            assert glow.state() == running
            stack.setCurrentIndex(1)
            glow.pause()
            stack.setCurrentIndex(0)
            assert glow.state() == paused
        stack.setCurrentIndex(1)
        glow.stop()
        stack.setCurrentIndex(0)
        flush()
        assert glow.state() == QAbstractAnimation.Stopped and target.isVisible()
        assert not page.findChildren(A._SnapshotOverlay)

        stack.setCurrentIndex(1)
        glow = A.pulse_glow(target)
        assert glow.state() == paused
        stack.setCurrentIndex(0)
        assert glow.state() == running
        glow.stop()
        stack.setCurrentIndex(1)
        once = A.pulse_glow(target, loops=1)
        assert once.state() == running
        once.setCurrentTime(once.totalDuration())
        stack.setCurrentIndex(0)
        flush()
        assert target.isVisible() and not page.findChildren(A._SnapshotOverlay)
    finally:
        stack.close()
        stack.deleteLater()
        flush()
    print("[通过] 循环辉光切页、最小化、隐藏后零回调，手动暂停和有限次数的时序保持")


def check_glow_group(host):
    """Qt 会在接管已运行的无限动画时触发 finished，检查组时钟和实际快照。"""
    page = QWidget(host)
    page.resize(410, 210)
    for kind, delay in ((QParallelAnimationGroup, 0), (QSequentialAnimationGroup, 0),
                        (QSequentialAnimationGroup, 4000)):
        for hidden in (False, True):
            page.setVisible(not hidden)
            target = QLabel("组内辉光", page)
            target.setGeometry(72, 72, 152, 44)
            target.show()
            glow = A.pulse_glow(target)
            ended = []
            glow.finished.connect(lambda: ended.append(True))
            group = kind(page)
            if delay:
                group.addPause(delay)
            group.addAnimation(glow)
            group.start()
            assert group.state() == QAbstractAnimation.Running and not ended
            if not delay or not hidden:
                group.setCurrentTime(delay + 800)
                assert glow.state() == QAbstractAnimation.Running
                assert glow.sessions[0].overlay.glow_radius == 28
                page.hide()
                group.setCurrentTime(delay + 1600)
                assert glow.sessions[0].overlay.glow_radius == 8
                group.pause()
                page.show()
                assert glow.state() == QAbstractAnimation.Paused and not ended
                assert target.isHidden() and glow.sessions[0].overlay.isVisible()
            group.stop()
            page.show()
            flush()
            assert not glow.sessions and target.isVisible()
            assert not page.findChildren(A._SnapshotOverlay)
            group.deleteLater()
            target.deleteLater()
            flush()
    page.deleteLater()
    flush()
    print("[通过] 并行和顺序动画组接管循环辉光，暂停切页保留画面，提前停止也还原")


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
        check_highlight_shutdown(host)
        check_retained_handles(host)
        check_handle_destruction(host)
        check_zero_loops(host)
        check_glow_visibility()
        check_glow_group(host)
        check_parallel(host)
        check_filters(host)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
