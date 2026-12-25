# -*- coding: utf-8 -*-
"""浮层阴影的轮廓、半透明边界、设备像素及缓存回归。"""

import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QFrame, QLabel, QPushButton, QWidget
from shiboken6 import isValid

from InstructionX_UIKit._shadow import PathShadow
from InstructionX_UIKit.components import Dialog, Drawer, Popover, Tour
from InstructionX_UIKit.theme import T, ThemeManager, apply_shadow
from InstructionX_UIKit.tokens import TokenState
from tests.perf.qt_window_check import checked_callbacks


def alpha(image):
    mask = image.convertToFormat(QImage.Format_Alpha8)
    return np.frombuffer(mask.constBits(), np.uint8).reshape(
        mask.height(), mask.bytesPerLine())[:, :mask.width()].astype(np.int16)


def check_clear_edges(a):
    assert max(a[:, [0, -1]].max(), a[[0, -1], :].max()) <= 1, "阴影在窗口边缘被截断"
    assert not a[:3, :3].any() and not a[-3:, -3:].any()


def check_inset(widget, level, arrow=False):
    """投影和箭头留在外层，正文边距不能叠算到外框。"""
    expected = T({"sm": "space.2", "md": "space.6", "lg": "space.12",
                  None: "space.05"}[level])
    margins = widget.layout().contentsMargins()
    sides = (margins.left(), margins.top(), margins.right(), margins.bottom())
    assert sorted(sides) == [expected] * 3 + [expected + (T("space.2") if arrow else 0)]
    assert all(value % 2 == 0 for value in sides), sides


def check_static_shadow():
    card = QWidget()
    theme, state = ThemeManager.instance(), TokenState.instance()
    theme.set_mode("light")
    apply_shadow(card, "md")
    effect = card.graphicsEffect()
    assert effect.color().getRgb() == T("shadow.md")["color"]
    theme.set_mode("dark")
    assert effect.color().getRgb() == T("shadow.md")["color"]
    try:
        spec = dict(blur=22, offset=(-7, 4), color=(23, 45, 67, 89))
        state.set_token("shadow.md", spec)
        assert effect.color().getRgb() == spec["color"]
        assert effect.blurRadius() == 22
        assert (effect.xOffset(), effect.yOffset()) == spec["offset"]
        apply_shadow(card, "lg")
        assert card.graphicsEffect() is effect
        assert effect.color().getRgb() == T("shadow.lg")["color"]
        apply_shadow(card, "md")
        assert effect.color().getRgb() == spec["color"]
    finally:
        state.reset_token("shadow.md")
    assert effect.color().getRgb() == T("shadow.md")["color"]
    card.setGraphicsEffect(None)
    assert not isValid(effect)
    theme.set_mode("light")
    assert card.graphicsEffect() is None
    print("[通过] 静态投影换肤、改档、覆盖及重置复用对象，移除后不再订阅")


def check_shadow_samples():
    from demo.pages.tokens import _shadow_section

    section = _shadow_section()
    section.show()
    cards = [c for c in section.findChildren(QFrame) if c.graphicsEffect()]
    assert len(cards) == 3
    state = TokenState.instance()
    try:
        for mode in ("light", "dark"):
            ThemeManager.instance().set_mode(mode)
            for width, rows in ((720, 1), (460, 2), (310, 3)):
                section.resize(width, section.heightForWidth(width))
                QApplication.processEvents()
                assert len({c.mapTo(section, QPoint()).y() for c in cards}) == rows
                for card in cards:
                    bounds = card.graphicsEffect().boundingRectFor(QRectF(card.geometry()))
                    assert QRectF(card.parentWidget().rect()).contains(bounds)
        state.set_token("shadow.sm", dict(blur=38, offset=(12, -8), color=(23, 45, 67, 89)))
        QApplication.processEvents()
        assert all(c.parentWidget().layout().contentsMargins().left() >= 50 for c in cards)
    finally:
        state.reset_token("shadow.sm")
        section.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 令牌页三档投影完整显示，窄窗口换行并跟随会话调参")


def check_tiles():
    for level in ("md", "lg"):
        shadow = PathShadow(level)
        for dpr in (1, 1.25, 1.5, 2):
            for width, height in ((360, 222), (413, 243), (82, 54)):
                card = QRectF(65, 64, width, height)
                radius = T("radius.lg")
                path = QPainterPath()
                path.addRoundedRect(card, radius, radius)
                frames = []
                for tiled in (False, True):
                    image = QImage(QSize(556, 374) * dpr, QImage.Format_ARGB32_Premultiplied)
                    image.setDevicePixelRatio(dpr)
                    image.fill(Qt.transparent)
                    painter = QPainter(image)
                    painter.setRenderHint(QPainter.Antialiasing)
                    if tiled:
                        shadow.draw_panel(painter, card, radius)
                    else:
                        PathShadow(level).draw(painter, path)
                    painter.fillPath(path, QColor(T("color.bg.elevated")))
                    painter.end()
                    frames.append(alpha(image))
                # 与未分片的原始全分辨率轮廓逐像素对照，分数缩放最多取整半像素。
                delta = np.abs(frames[0] - frames[1])
                assert delta.max() <= 6 and delta.mean() < 0.20, (
                    level, dpr, width, height, delta.max(), delta.mean())
                check_clear_edges(frames[1])
    print("[通过] 面板分区和全轮廓的四档缩放对照，无透明接缝或重叠暗条")


def check_dialog(host):
    dialog = Dialog(host, title="柔影检查")
    dialog.set_text("对话框内容")
    dialog.show()
    # X11 可能仍在使用创建原生窗口时的临时尺寸，等首帧可呈现再量边界。
    assert QTest.qWaitForWindowExposed(dialog, 3000)
    card = dialog._card
    check_inset(dialog, "lg")
    before = card.size()
    dpr = dialog.devicePixelRatioF()
    a = alpha(dialog.grab().toImage())
    check_clear_edges(a)
    center = a.shape[1] // 2
    start = round((card.y() + card.height()) * dpr) + 1
    values = a[start:, center]
    assert values[0] > 35 and len(set(values)) >= 14
    assert np.diff(values).max() <= 1 and values[-1] == 0
    assert sum(map(int, values)) > sum(map(int, a[:round(card.y() * dpr), center]))
    tokens = TokenState.instance()
    try:
        tokens.set_token("shadow.lg", dict(blur=16, offset=(-12, -9), color=(10, 65, 70, 190)))
        QApplication.processEvents()
        assert card.size() == before
        a = alpha(dialog.grab().toImage())
        check_clear_edges(a)
        row = a[a.shape[0] // 2]
        gap = round(dialog._margin * dpr)
        assert row[:gap].sum() > row[-gap:].sum()
        assert a[:gap, center].sum() > a[-gap:, center].sum()
    finally:
        tokens.reset_token("shadow.lg")
        dialog.close()
        dialog.deleteLater()
    print("[通过] 对话框阴影平滑衰减，反向偏移生效且不挤压正文")


def check_drawer(host):
    for direction in Drawer.POSITIONS:
        drawer = Drawer(host, position=direction, title="抽屉")
        drawer.open()
        drawer._anim.setCurrentTime(drawer._anim.duration())
        drawer._fade.setCurrentTime(drawer._fade.duration())
        QApplication.processEvents()
        drawer.grab()
        image = drawer._shadow._image
        assert not image.isNull() and image.width() < 140 * drawer.devicePixelRatioF()
        for i in range(1, 13):
            drawer._place_panel(i / 12)
            drawer.grab()
            assert drawer._shadow._image.cacheKey() == image.cacheKey()
        drawer.hide()
        drawer.deleteLater()
    print("[通过] 四向抽屉随面板平移复用投影，不缓存整窗图像")


def check_tour(host):
    target = QWidget(host)
    target.show()
    tour = Tour(host)
    tour.add_step(target, "步骤", "靠近边缘的引导气泡")
    bubble = tour.bubble()
    tour.start()
    positions = (("bottom", (4, 4, 108, 33)), ("top", (24, 540, 108, 30)),
                 ("left", (580, 40, 132, 490)), ("right", (70, 40, 132, 490)))
    for side, rect in positions:
        target.setGeometry(*rect)
        QApplication.processEvents()
        assert tour.rect().contains(target.geometry()), (tour.rect(), target.geometry())
        assert bubble._placement == side
        assert tour.rect().contains(bubble.geometry())
        assert bubble.mapTo(tour, bubble._anchor) == target.geometry().center()
        check_inset(bubble, "md", arrow=True)
        card = bubble._card_rect()
        assert bubble.title().x() - card.x() == T("space.4")
        assert bubble.title().y() - card.y() == T("space.3")
        assert card.contains(QRectF(bubble.next_button().geometry()))
        path = bubble._bubble_path(card).boundingRect()
        gap = bubble._shadow - 1
        assert QRectF(bubble.rect()).contains(path.adjusted(-gap, -gap, gap, gap))
        check_clear_edges(alpha(bubble.grab().toImage()))
        target.hide()
        QApplication.processEvents()
        assert bubble._anchor is None
        check_inset(bubble, "md")
        target.show()
        QApplication.processEvents()
        assert bubble._placement == side
        assert bubble.mapTo(tour, bubble._anchor) == target.geometry().center()
    tour.stop()
    tour.deleteLater()
    target.deleteLater()
    print("[通过] 引导气泡四向箭头、内容内边距及目标重新可见时的投影边界")


def check_popover(host):
    area = host.screen().availableGeometry()
    anchor = QWidget(host)
    anchor.resize(56, 30)
    anchor.move(host.mapFromGlobal(area.center()) - anchor.rect().center())
    anchor.show()
    content = QLabel()
    content.setFixedSize(68, 40)
    popup = Popover("", content, parent=host)
    assert popup.testAttribute(Qt.WA_TranslucentBackground)
    assert popup.testAttribute(Qt.WA_NoSystemBackground)
    assert popup.windowFlags() & Qt.NoDropShadowWindowHint
    for side in ("top", "bottom", "left", "right"):
        popup.show_for(anchor, side)
        delta = popup._anim_pos.endValue() - popup._anim_pos.startValue()
        assert delta == {"top": QPoint(0, -4), "bottom": QPoint(0, 4),
                         "left": QPoint(-4, 0), "right": QPoint(4, 0)}[side]
        keys = set()
        for t in range(0, popup._anim_pos.duration() + 1, 10):
            popup._anim_pos.setCurrentTime(t)
            popup._anim_opacity.setCurrentTime(t)
            popup.grab()
            keys.add(popup._shadow._image.cacheKey())
        assert len(keys) == 1 and 0 not in keys, (side, "入场时箭头滑动导致重复模糊", keys)
        initial = popup._card_rect().size()
        for level in ("md", "sm", "lg", None, "md"):
            popup.set_shadow(level)
            QApplication.processEvents()
            assert popup.isVisible() and popup.placement() == side
            check_inset(popup, level, arrow=True)
            assert popup._card_rect().size() == initial
            assert popup._card_host.geometry() == popup._card_rect().toRect()
            path = popup._bubble_path(popup._card_rect())
            box = path.boundingRect().translated(popup.pos())
            a = anchor.mapToGlobal(QPoint())
            gap = {"top": a.y() - box.bottom(),
                   "bottom": box.top() - a.y() - anchor.height(),
                   "left": a.x() - box.right(),
                   "right": box.left() - a.x() - anchor.width()}[side]
            assert abs(gap - 3) <= 1, (level, side, gap)
            values = alpha(popup.grab().toImage())
            if level is not None:
                check_clear_edges(values)
                assert popup._shadow._image.cacheKey()
                key = popup._shadow._image.cacheKey()
                assert (alpha(popup.grab().toImage()) == values).all()
                assert popup._shadow._image.cacheKey() == key
                assert np.count_nonzero((values > 2) & (values < 120)) > 200
            else:
                assert popup._shadow is None and popup._margin == 2
        QTest.mouseClick(popup, Qt.LeftButton, pos=QPoint(5, 5))
        assert not popup.isVisible()

    # 运行中修改间距刻度或自定义超大投影，锚点和可见卡体都应停在原位。
    popup.show_for(anchor, "bottom")
    popup._anim_pos.setCurrentTime(popup._anim_pos.duration())
    popup._anim_opacity.setCurrentTime(popup._anim_opacity.duration())
    QApplication.processEvents()
    card = popup._card_rect().translated(popup.pos())
    state = TokenState.instance()
    try:
        state.set_token("space.6", 19)
        assert popup._margin == T("space.7")
        assert popup._card_rect().translated(popup.pos()) == card
        state.set_token("shadow.md", dict(blur=54, offset=(-12, 7), color=(22, 46, 98, 180)))
        assert popup._margin == 68
        assert popup._card_rect().translated(popup.pos()) == card
        check_clear_edges(alpha(popup.grab().toImage()))
    finally:
        state.reset_token("shadow.md")
        state.reset_token("space.6")
    check_inset(popup, "md", arrow=True)
    assert popup._card_rect().translated(popup.pos()) == card
    popup.close()
    print("[通过] 浮层留白对齐间距刻度，超大自定义投影和重置保留气泡位置")

    # 在角落两轴同时越界时也要沿弹出轴翻转。
    anchor.move(host.mapFromGlobal(area.topLeft() + QPoint(4, 4)))
    popup.show_for(anchor, "top")
    assert popup._anim_pos.endValue() - popup._anim_pos.startValue() == QPoint(0, 4)
    popup._anim_pos.setCurrentTime(popup._anim_pos.duration())
    assert popup.placement() == "bottom" and area.contains(popup.geometry())
    popup.set_title("展开详情")
    popup.set_content("动态替换长正文需要保留清晰的轮廓与箭尖。" * 3)
    QApplication.processEvents()
    assert popup._card_rect().height() > initial.height()
    assert popup._card_host.geometry() == popup._card_rect().toRect()
    popup.set_content("字号调整后需要同步更新气泡。")
    QApplication.processEvents()
    original = popup.geometry()
    try:
        state.set_token("font.sm", T("font.sm") + 6)
        QApplication.processEvents()
        assert popup.geometry() != original
        assert popup.size() == popup.sizeHint()
        assert popup._card_host.geometry() == popup._card_rect().toRect()
        assert area.contains(popup.geometry())
        check_clear_edges(alpha(popup.grab().toImage()))
    finally:
        state.reset_token("font.sm")
    QApplication.processEvents()
    assert popup.geometry() == original
    QTest.keyClick(popup, Qt.Key_Escape)
    assert not popup.isVisible()
    try:
        popup.set_shadow("invalid")
    except ValueError:
        pass
    else:
        raise AssertionError("未拒绝无效阴影等级")
    popup.deleteLater()
    anchor.deleteLater()
    print("[通过] 气泡四向三档阴影、关闭、箭尖间距、贴角翻转与动态换文")


def check_popover_demo():
    from demo.pages.display import create_popover_page

    page = create_popover_page()
    page.resize(740, 548)
    page.show()
    QApplication.processEvents()
    fields = {box.accessibleName(): box for box in page.findChildren(QComboBox)}
    button = next(b for b in page.findChildren(QPushButton) if "弹出气泡卡片" in b.text())
    popup = button.findChild(Popover)
    assert fields["投影等级"].currentData() == "md"
    for i, side in enumerate(("bottom", "top", "left", "right")):
        fields["弹出方向"].setCurrentIndex(i)
        for j, level in enumerate(("sm", "md", "lg", None)):
            fields["投影等级"].setCurrentIndex(j)
            button.click()
            assert popup.isVisible() and popup._shadow_level == level
            assert popup._requested == side
            QTest.keyClick(popup, Qt.Key_Escape)
            assert not popup.isVisible()
    button.click()
    page.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not isValid(popup)
    print("[通过] 演示页 16 种方向与投影组合，销毁页面时同步释放气泡")


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    check_static_shadow()
    host = QWidget()
    host.resize(804, 588)
    # 混合缩放桌面上由系统选初始位置可能先落到另一块屏，导致目标在窗口外。
    host.move(host.screen().availableGeometry().center() - host.rect().center())
    host.show()
    assert QTest.qWaitForWindowExposed(host, 3000)
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        app.processEvents()
        check_tiles()
        check_dialog(host)
        check_drawer(host)
        check_tour(host)
        check_popover(host)
        app.sendPostedEvents(None, QEvent.DeferredDelete)
    host.close()
    check_shadow_samples()
    check_popover_demo()


if __name__ == "__main__":
    with checked_callbacks():
        main()
