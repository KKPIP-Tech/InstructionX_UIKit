# -*- coding: utf-8 -*-
"""在真实的设备像素比下检查辉光与悬停投影的轮廓、方向及还原。"""

import gc
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
import weakref

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
import shiboken6
from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import _shadow
from InstructionX_UIKit.anim import property as anim
from InstructionX_UIKit.theme import T, ThemeManager, apply_shadow
from InstructionX_UIKit.tokens import TokenState
from demo.pages.common import ColorBlock
from tests.perf.qt_window_check import checked_callbacks


def rgba(widget):
    image = widget.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(image.constBits(), np.uint8).reshape(
        image.height(), image.width(), 4).copy()


def check_contour(host, target):
    dpr = target.devicePixelRatioF()
    geo = target.geometry()
    handle = anim.pulse_glow(target, duration=1600)
    handle.pause()
    handle.setCurrentTime(800)
    overlay = handle.sessions[0].overlay
    assert overlay._pm.devicePixelRatio() == dpr
    source = overlay._pm.toImage()
    assert source.pixelColor(0, 0).alpha() == 0, "圆角外混入了窗口底色"
    assert source.pixelColor(source.rect().center()).alpha() == 255
    alpha = rgba(overlay)[:, :, 3]
    pad = round(overlay._margin * dpr)
    mid_x, mid_y = alpha.shape[1] // 2, alpha.shape[0] // 2
    for a, b in ((alpha[mid_y, :pad], alpha[mid_y, -pad:]),
                 (alpha[:pad, mid_x], alpha[-pad:, mid_x])):
        left, right = int(a.sum()), int(b.sum())
        assert min(left, right) > 100 * dpr, (dpr, left, right)
        assert abs(left - right) < max(left, right) * 0.15, (dpr, left, right)
    handle.stop()
    assert target.isVisible() and target.geometry() == geo

    lift = anim.hover_lift(target, dy=6, duration=200)
    lift._lift()
    lift._anim.setCurrentTime(200)
    overlay = lift.overlay
    assert overlay._pm.toImage().pixelColor(0, 0).alpha() == 0
    alpha = rgba(overlay)[:, :, 3]
    pad = round(overlay._margin * dpr)
    mid = alpha.shape[0] // 2
    assert min(alpha[mid, :pad].max(), alpha[mid, -pad:].max()) > 5
    lift.uninstall()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert target.isVisible() and target.geometry() == geo
    assert not host.findChildren(anim._SnapshotOverlay)


def check_static_effect(host, target):
    original = anim._grab_pixmap(target).toImage()
    apply_shadow(target, "lg")
    effect = target.graphicsEffect()
    changes = []
    effect.enabledChanged.connect(changes.append)
    assert anim._grab_pixmap(target).toImage() == original
    check_contour(host, target)
    handle = anim.pulse_glow(target)
    handle.pause()
    overlay = handle.sessions[0].overlay
    ThemeManager.instance().toggle()
    assert rgba(overlay)[round(overlay.height() * overlay.devicePixelRatioF() / 2),
                         round(overlay.width() * overlay.devicePixelRatioF() / 2), 3] == 255
    assert overlay._pm.toImage() != original
    handle.stop()
    assert effect is target.graphicsEffect() and effect.isEnabled()
    assert not changes, "内部抓图不得向调用方发出投影开关信号"
    effect.setEnabled(False)
    handle = anim.zoom_in(target)
    assert not handle.sessions[0].overlay._pm.isNull()
    handle.stop()
    assert changes == [False] and not effect.isEnabled()
    target.setGraphicsEffect(None)
    print("[通过] 静态投影叠加辉光、上浮及缩放，保留本体、投影对象和原开关状态")


def check_cache_bounds(cache, budget=8 * 1024 ** 2):
    assert not cache._levels.keys() & cache._packed.keys(), "同一档不应存两份"
    assert len(cache._levels) + len(cache._packed) <= 16
    size = sum(image.sizeInBytes() for image in cache._levels.values())
    assert size + sum(map(len, cache._packed.values())) <= budget


def check_breath(target):
    for lower, upper in ((8, 28), (0, 60), (28, -4)):
        handle = anim.pulse_glow(target, duration=1600, min_blur=lower, max_blur=upper)
        handle.pause()
        overlay = handle.sessions[0].overlay
        strength = []
        previous = None
        for ms in range(0, 801, 10):
            handle.setCurrentTime(ms)
            alpha = rgba(overlay)[:, :, 3].astype(np.int16)
            pad = round(overlay._margin * overlay.devicePixelRatioF())
            strength.append(int(alpha[:, :pad].sum()))
            assert max(alpha[[0, -1], :].max(), alpha[:, [0, -1]].max()) <= 2
            if previous is not None:
                limit = 5 if lower == 8 else 32
                assert np.abs(alpha - previous).max() <= limit, (lower, upper, ms)
            previous = alpha
        assert len(set(strength)) > 60, "呼吸半径有过多停顿"
        assert min(np.diff(strength)) >= -0.01 * max(strength)
        assert overlay.glow_radius == max(lower, upper)
        assert overlay._margin > overlay.glow_radius
        # 225% 缩放下 14px 的半径恰落在两个混合透明度档的分界。
        # 既对比四分之一周期，也核验不能用二进制精确表示的时刻。
        for ms in (113, 247, 400, 501, 761):
            handle.setCurrentTime(ms)
            radius = overlay.glow_radius
            frame = rgba(overlay)
            handle.setCurrentTime(handle.duration() - ms)
            assert radius == overlay.glow_radius, (lower, upper, ms)
            assert np.array_equal(frame, rgba(overlay)), (lower, upper, ms)
        handle.setCurrentTime(1200)
        assert int(rgba(overlay)[:, :pad, 3].sum()) == strength[40]
        cache = overlay._shadow_frames
        check_cache_bounds(cache)
        original = cache.frame(12.5, QColor.fromRgb(23, 121, 93, 96))
        assert original.pixelColor(original.rect().center()).alpha() == 96
        reference = weakref.ref(cache)
        handle.stop()
        del cache, overlay
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        gc.collect()
        assert reference() is None, "调用方保留动画句柄时不应占住光晕缓存"
    print("[通过] 呼吸半径连续、反向对称、最外圈透明，缓存受限且停止后释放")


def check_large_mask(dpr):
    """逐像素对比完整卷积和切片绘制，覆盖半透明、细线及单像素变化。"""
    w, h, pad = 451, 291, 32
    color = QColor(40, 99, 124, 132)

    def draw(cache, radius, offset, aligned=False):
        image = QImage(QSize(w + pad * 2 + 10, h + pad * 2 + 10) * dpr,
                       QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        image.setDevicePixelRatio(dpr)
        painter = QPainter(image)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        painter.setOpacity(1.0 if aligned else 0.78)
        target = (QRectF(offset / dpr, (offset + 2) / dpr,
                         cache._width / dpr, cache._height / dpr) if aligned else
                  QRectF(offset, offset + 1, w + pad * 2, h + pad * 2))
        cache.draw(painter, cache.frame(radius, color), target)
        painter.end()
        return np.frombuffer(image.constBits(), np.uint8).astype(np.int16)

    for shape in ("圆角", "半透明", "横缝", "竖缝", "针孔", "单点", "空白", "细线", "稀疏"):
        source = QImage(QSize(w, h) * dpr, QImage.Format_ARGB32_Premultiplied)
        source.fill(Qt.transparent)
        source.setDevicePixelRatio(dpr)
        p = QPainter(source)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(75, 125, 59, 165 if shape == "半透明" else 255))
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 12, 12)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        if shape == "横缝":
            p.fillRect(0, 110, w, 2, Qt.transparent)
        if shape == "竖缝":
            p.fillRect(175, 0, 2, h, Qt.transparent)
        if shape in ("空白", "细线", "稀疏"):
            p.fillRect(0, 0, w, h, Qt.transparent)
            if shape == "细线":
                p.fillRect(208, 0, 1, h, QColor(75, 125, 59, 251))
            if shape == "稀疏":
                p.drawEllipse(QRectF(211, 102, 59, 25))
        p.end()
        if shape in ("针孔", "单点"):
            source.setPixelColor(round(92 * dpr), round(208 * dpr),
                                 QColor(75, 125, 59, 0 if shape == "针孔" else 254))
        if shape == "稀疏":
            source.setPixelColor(source.width() - 1, round(83 * dpr), QColor(75, 125, 59, 1))
        pm = QPixmap.fromImage(source)
        with patch.object(_shadow.ShadowFrames, "MAX_BYTES", 1024 ** 3):
            reference = _shadow.ShadowFrames(pm, pad)
        with patch.object(_shadow.ShadowFrames, "MAX_BYTES", 1024 ** 2):
            cache = _shadow.ShadowFrames(pm, pad)
        if shape in ("空白", "细线", "稀疏"):
            assert cache._crop is not None
            assert cache._mask.sizeInBytes() < reference._mask.sizeInBytes() * 0.5
            if shape == "稀疏":
                assert cache._crop.right() == reference._width - 1, "丢失了最右侧的微弱像素"
        else:
            assert cache._crop is None
            assert (cache._mask.width() < reference._mask.width()) == (shape in ("圆角", "半透明", "横缝"))
            assert (cache._mask.height() < reference._mask.height()) == (shape in ("圆角", "半透明", "竖缝"))
        for radius, offset in ((8, 0), (15.45, 1.82), (28.5, 4.5), (32, 3)):
            error = np.abs(draw(cache, radius, offset) - draw(reference, radius, offset))
            assert error.max() <= 3 and error.mean() < 0.15, (
                dpr, shape, radius, error.max(), error.mean())
        for radius, offset in ((18.5, 0), (1.5, 2.5), (0.25, -0.5)):
            direct = np.abs(draw(cache, radius, offset, True) -
                            draw(reference, radius, offset, True))
            assert direct.max() <= 1 and direct.mean() < 0.005, (
                dpr, shape, "直边平铺", offset, direct.max(), direct.mean())
        check_cache_bounds(cache, 1024 ** 2)
        if shape == "圆角" and dpr <= 2:
            cache = _shadow.ShadowFrames(pm, 64)
            cache.frame(64, color)
            with patch.object(_shadow, "_spread", wraps=_shadow._spread) as spread:
                for radius in (8, 16, 60, 25, 8):
                    cache.frame(radius, color)
                assert not spread.called, "已预热的圆角卡片在收缩时重复模糊"
            check_cache_bounds(cache)
    print("[通过] 大幅辉光复用卷积，保留透明度、分数位移、细缝和单点变化")


def check_mask_colors():
    """阈值两侧覆盖 256 个色阶、奇数行宽和寿命短于结果的原始蒙版。"""
    for width in (1020, 1023, 1025):
        mask = QImage(width, 1024, QImage.Format_Alpha8)
        alpha = np.frombuffer(mask.bits(), np.uint8)
        alpha[:] = np.arange(len(alpha), dtype=np.uint8)
        saved = mask.copy()
        for opacity in (0, 1, 127, 254, 255):
            color = QColor(86, 192, 47, opacity)
            indexed = QImage(mask)
            indexed.reinterpretAsFormat(QImage.Format_Indexed8)
            indexed.setColorTable([QColor(86, 192, 47, round(i * opacity / 255)).rgba()
                                   for i in range(256)])
            expected = indexed.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            result = _shadow.colorize(mask, color)
            assert result == expected and mask == saved, (width, opacity)
        mask.fill(0)
        assert result == expected
    print("[通过] 辉光逐档着色与完整预乘图相等，不改写或依赖原蒙版")


def check_center_coverage():
    """仅允许跳过被卡面完全盖住的部分，透明中心和半透明卡片仍须画底层。"""
    color = QColor(79, 154, 78)
    for alpha in (0, 127, 254, 255):
        pm = QPixmap(537, 355)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        painter.fillRect(pm.rect(), QColor(78, 95, 172, alpha))
        painter.fillRect(1, 1, 535, 8, color)
        painter.end()
        with patch.object(_shadow.ShadowFrames, "MAX_BYTES", 1024 ** 2):
            cache = _shadow.ShadowFrames(pm, 24)
        frame = cache.frame(18.5, color)

        def compose(covered):
            image = QImage(585, 403, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            p = QPainter(image)
            cache.draw(p, frame, QRectF(image.rect()), covered=covered)
            p.drawPixmap(24, 24, pm)
            p.end()
            return image

        with patch.object(_shadow, "_draw_slices", wraps=_shadow._draw_slices) as draw:
            assert compose(False) == compose(True)
            assert draw.call_args.kwargs["center"] == (alpha != 255)
    print("[通过] 仅跳过被不透明内容完全覆盖的中心区，合成结果逐像素一致")


def check_irregular_cache():
    """奇数宽度保留扫描线补齐，往返取档时压缩和直接卷积必须逐像素相等。"""
    source = QPixmap(261, 167)
    source.fill(Qt.transparent)
    painter = QPainter(source)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(60, 111, 250, 245))
    painter.drawEllipse(QRectF(source.rect()))
    painter.end()
    reference = _shadow.ShadowFrames(source, 24)
    size = reference._mask.sizeInBytes()
    for codec in (_shadow.zstd, None):
        for limit in (0, size - 1, size, size * 2, size * 4):
            with patch.object(_shadow, "zstd", codec), patch.object(
                    _shadow.ShadowFrames, "MAX_BYTES", limit):
                cache = _shadow.ShadowFrames(source, 24)
                color = QColor(90, 122, 234, 225)
                assert cache.frame(24, color) == reference.frame(24, color)
                check_cache_bounds(cache, limit)
                reuse = codec is not None and limit == size * 4
                if reuse:
                    assert cache._packed
                with patch.object(_shadow, "_spread", wraps=_shadow._spread) as spread:
                    for i, radius in enumerate((0, 1, 2, 3.75, 23, 8.75, 4.5, 24, 1)):
                        if i == 4:
                            gc.collect()
                        color.setAlpha(i * 31)
                        assert cache.frame(radius, color) == reference.frame(radius, color)
                        check_cache_bounds(cache, limit)
                    if reuse:
                        assert not spread.called, "已缓存的不规则轮廓不应从零重新模糊"
                if codec is None:
                    assert not cache._packed
    print("[通过] 不规则辉光档位复用、零容量和无压缩模块时输出一致")


def check_live_theme(host, target):
    theme = ThemeManager.instance()
    tokens = TokenState.instance()
    for options in ({}, {"color": QColor(10, 224, 45, 169)}):
        handle = anim.pulse_glow(target, duration=1600, **options)
        handle.pause()
        handle.setCurrentTime(550)
        overlay = handle.sessions[0].overlay
        for mode in ("light", "dark", "light"):
            theme.set_mode(mode)
            QApplication.processEvents()
            image = overlay.grab().toImage()
            assert image.pixelColor(image.rect().center()) == QColor(T("color.primary"))
            assert overlay.glow_color == options.get("color", QColor(T("color.primary")))
            assert handle.currentTime() == 550
        handle.stop()

    button = QPushButton("抬升后点击", host)
    button.setGeometry(140, 110, 120, 30)
    button.show()
    clicks = []
    button.clicked.connect(lambda: clicks.append(True))
    lift = anim.hover_lift(button, duration=200, dy=14)
    theme.set_mode("dark")
    lift._lift()
    lift._anim.setCurrentTime(200)
    overlay = lift.overlay
    for mode in ("dark", "light"):
        theme.set_mode(mode)
        assert overlay.shadow_color == QColor(*T("shadow.md")["color"])
    try:
        tokens.set_token("shadow.md", dict(blur=35, offset=(-16, 10), color=(99, 65, 75, 168)))
        assert overlay.shadow_offset == (-16, 10) and overlay.shadow_blur == 35
        assert overlay.shadow_color.getRgb() == (99, 65, 75, 168)
        assert overlay._margin >= 35 + 16
        pixels = rgba(overlay)[:, :, 3]
        assert pixels[:, [0, -1]].max() <= 2
        # 点新位置的上沿，原位置在它下方。再点投影，不能触发按钮。
        QTest.mouseClick(overlay, Qt.LeftButton,
                         pos=QPoint(overlay._margin + 60, overlay._margin - 11))
        QTest.mouseClick(overlay, Qt.LeftButton,
                         pos=QPoint(overlay._margin + 60, overlay._margin + 25))
        assert clicks == [True]
        lift._settle()
        lift._settle()
        lift._anim.setCurrentTime(200)
        assert lift.overlay is None and button.isVisible()
    finally:
        tokens.reset_token("shadow.md")
        lift.uninstall()
        button.deleteLater()
    print("[通过] 暂停中换肤、自定义颜色、悬停投影双轴偏移与点击区域")


def check_shared_snapshot(target):
    """换肤后在重绘前后启动并发动画，都应复用已更新的同一份内容。"""
    theme, tokens = ThemeManager.instance(), TokenState.instance()
    theme.set_mode("light")
    with patch.object(anim, "_grab_pixmap", wraps=anim._grab_pixmap) as grab:
        first, second = anim.pulse_glow(target), anim.pulse_glow(target)
        first.pause()
        second.pause()
        a, b = first.sessions[0].overlay, second.sessions[0].overlay
        assert grab.call_count == 1 and a._pm is b._pm
        try:
            for index, mode in enumerate(("dark", "light", None), start=2):
                if mode:
                    theme.set_mode(mode)
                else:
                    tokens.set_token("color.primary", T("color.success"))
                if index == 2:
                    QApplication.processEvents()
                    a.grab()
                extra = anim.zoom_in(target)
                extra.pause()
                a.grab()
                b.grab()
                assert a._pm is b._pm is extra.sessions[0].overlay._pm
                image = a._pm.toImage()
                assert image.pixelColor(image.rect().center()) == QColor(T("color.primary"))
                assert grab.call_count == index
                extra.stop()
        finally:
            tokens.reset_token("color.primary")
            first.stop()
            second.stop()
    assert target.isVisible()
    print("[通过] 暂停辉光和新启动的动画在换肤、颜色覆盖后只抓一次最新快照")


def check_perspective_faces(host):
    from InstructionX_UIKit.anim import CardTilt, CubeRotator, FlipCard

    for cls in (CardTilt, CubeRotator, FlipCard):
        widget = cls(parent=host)
        widget.resize(252, 168)
        widget.show()
        sides = [widget.setContent] if cls is CardTilt else [
            widget.setFrontWidget,
            widget.setSideWidget if cls is CubeRotator else widget.setBackWidget,
        ]
        faces = []
        for setter in sides:
            content = QLabel("卡片")
            content.setStyleSheet(f"background: {T('color.primary')}")
            apply_shadow(content, "md")
            faces.append(content)
            setter(content)
        for mode in ("light", "dark", "light"):
            ThemeManager.instance().set_mode(mode)
            for i, face in enumerate(faces):
                pm = (widget._content_pixmap() if cls is CardTilt else widget._face_pixmap(i))
                assert pm.devicePixelRatio() >= 3
                assert pm.toImage().pixelColor(pm.rect().center()).alpha() == 255
                assert face.graphicsEffect().isEnabled() and face.isHidden()
            assert len(widget._snap_cache) == len(faces)
        widget.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 倾斜、立方体和翻转的各面保留带投影内容，换肤不累积快照")


def check_tilt_shadow(host):
    from InstructionX_UIKit.anim.painted import CardTilt, _tilt_transform
    from demo.pages.anim_painted import create_page
    from demo.pages.playground import ParamCard

    widget = CardTilt(parent=host)
    widget.resize(240, 150)
    widget.show()
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        widget.set_shadow(None)
        original = rgba(widget)[:, :, :3].astype(np.int16)
        totals = []
        for level in ("sm", "md", "lg"):
            widget.set_shadow(level)
            delta = original - rgba(widget)[:, :, :3]
            assert delta.min() >= 0 and len(np.unique(delta)) >= 10
            assert not delta[-1].any() and not delta[:len(delta) // 2].any()
            totals.append(int(delta.sum()))
        assert 0 < totals[0] < totals[1] < totals[2]
    widget.deleteLater()
    page = create_page()
    page.resize(960, 680)
    page.show()
    card = next(c for c in page.findChildren(ParamCard) if isinstance(c.demo, CardTilt))
    page.ensureWidgetVisible(card)
    assert card.demo._shadow_level == "md"
    card.controls["max_angle"].setValue(25)
    card.controls["persp"].setValue(200)
    for i, level in enumerate(("sm", "md", "lg", None, "classic")):
        card.controls["shadow"].setCurrentIndex(i)
        widget = card.demo
        assert widget._shadow_level == level
        for width, height in ((240, 150), (520, 168), (860, 180)):
            target = widget._card_target(width, height)
            assert target.height() > 36
            for rx in (-25, 0, 25):
                for ry in (-25, 0, 25):
                    transform = _tilt_transform(width / 2, height / 2, rx, ry, 200)
                    assert QRectF(0, 0, width, height).contains(transform.mapRect(target))
    page.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 卡片倾斜柔影连续渐变、三档强度与关闭，短视距极限下四角完整")


def check_adjacent_buttons(host):
    button = QPushButton("上浮", host)
    button.setGeometry(52, 60, 104, 32)
    button.setCursor(Qt.PointingHandCursor)
    adjacent = QPushButton("相邻", host)
    adjacent.setGeometry(164, 60, 104, 32)
    button.show()
    adjacent.show()
    clicks = []
    button.clicked.connect(lambda: clicks.append("上浮"))
    adjacent.clicked.connect(lambda: clicks.append("相邻"))
    lift = anim.hover_lift(button, dy=10, shadow_to="lg", duration=200)
    try:
        lift._lift()
        lift._anim.setCurrentTime(200)
        overlay = lift.overlay
        assert overlay.geometry().contains(QPoint(172, 72))
        assert host.childAt(172, 72) is adjacent
        top = QPoint(button.geometry().center().x(), button.y() - 7)
        bottom = QPoint(top.x(), button.geometry().bottom() - 2)
        hit = host.childAt(top)
        assert hit is host.childAt(bottom), "原底边不能反复触发进入与离开"
        assert hit.cursor().shape() == Qt.PointingHandCursor
        for pos in (QPoint(172, 72), top, bottom):
            receiver = host.childAt(pos)
            QTest.mouseClick(receiver, Qt.LeftButton, pos=receiver.mapFrom(host, pos))
        assert clicks == ["相邻", "上浮"], clicks
        QApplication.sendEvent(hit, QEvent(QEvent.Leave))
        lift._anim.setCurrentTime(lift._anim.duration())
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        assert button.isVisible() and host.childAt(bottom) is button
        assert not host.findChildren(anim._LiftHitArea)
    finally:
        lift.uninstall()
        button.deleteLater()
        adjacent.deleteLater()
    print("[通过] 上浮时相邻按钮可点击，上沿跟随位移，投影与原底边不误触")


def check_reflow():
    """缩放时验证原控件、光晕与命中区，暂停后仍应跟随嵌套布局。"""
    def flush():
        for _ in range(2):
            QApplication.processEvents()
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    for fixed in (True, False):
        host = QWidget()
        root = QVBoxLayout(host)
        row = QHBoxLayout()
        root.addLayout(row)
        button = QPushButton("操作", host)
        if fixed:
            button.setFixedWidth(92)
        row.addWidget(button)
        host.resize(330, 190)
        host.show()
        # X11 的首次映射会异步确认初始尺寸，等窗口就绪后再主动改变布局。
        assert QTest.qWaitForWindowExposed(host, 5000), "嵌套布局测试窗口未就绪"
        flush()
        for effect in ("辉光", "上浮"):
            policy = button.sizePolicy()
            before = button.geometry()
            if effect == "辉光":
                handle = anim.pulse_glow(button)
                handle.pause()
                handle.setCurrentTime(800)
                overlay = handle.sessions[0].overlay
            else:
                handle = anim.hover_lift(button, duration=140, dy=6)
                handle._lift()
                handle._anim.setCurrentTime(140)
                overlay = handle.overlay
            flush()
            cache = overlay._shadow_frames
            assert row.itemAt(0).widget() is button and button.isHidden()
            assert button.sizePolicy().retainSizeWhenHidden()
            host.resize(host.width() + 60, host.height() + 52)
            flush()
            after = button.geometry()
            m = overlay._margin
            assert after != before and after.width() == before.width() + (0 if fixed else 60)
            assert overlay.geometry() == after.adjusted(-m, -m, m, m)
            overlay.grab()
            assert overlay._tw == after.width()
            if fixed and cache:
                assert overlay._shadow_frames is cache, "仅平移时应复用剪影"
            if effect == "上浮":
                hit = overlay._hit_area
                assert hit.geometry() == after.adjusted(0, -6, 0, 0)
                clicks = []
                button.clicked.connect(lambda: clicks.append(True))
                QTest.mouseClick(hit, Qt.LeftButton, pos=QPoint(after.width() - 6, 5))
                assert clicks == [True]
            handle.stop()
            flush()
            assert button.isVisible() and button.geometry() == after
            assert button.sizePolicy() == policy and not host.findChildren(anim._SnapshotOverlay)

        # 已由调用方设置保留占位时，最后一个会话还原后也必须保留。
        policy = button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        button.setSizePolicy(policy)
        glow, zoom = anim.pulse_glow(button), anim.zoom_in(button)
        image = weakref.ref(glow.sessions[0].overlay._pm)
        assert image() is zoom.sessions[0].overlay._pm
        glow.stop()
        flush()
        assert button.isHidden() and image() is not None
        zoom.stop()
        flush()
        assert image() is None, "所有动画结束后仍保留共享快照"
        assert button.isVisible() and button.sizePolicy() == policy
        extra = QPushButton("预先隐藏", host)
        row.addWidget(extra)
        extra.hide()
        flush()
        old = button.geometry()
        handle = anim.pulse_glow(extra)
        flush()
        assert button.geometry() == old
        handle.stop()
        assert extra.isHidden()
        extra.deleteLater()
        flush()
        for immediate in (True, False):
            temp = QPushButton("临时", host)
            row.addWidget(temp)
            flush()
            handle = anim.pulse_glow(temp)
            image = weakref.ref(handle.sessions[0].overlay._pm)
            if immediate:
                shiboken6.delete(temp)
            else:
                temp.deleteLater()
            flush()
            assert row.count() == 1 and not host.findChildren(anim._SnapshotOverlay)
            assert image() is None, "销毁目标后仍由无效句柄持有快照"
        host.close()
        host.deleteLater()
        flush()
    print("[通过] 嵌套布局缩放、暂停辉光、上浮点击、同时播放和销毁期间的布局占位")


def check_demo_limits():
    from demo.pages.anim_property import create_page
    from demo.pages.playground import ParamCard

    page = create_page()
    page.resize(1120, 820)
    page.show()
    QApplication.processEvents()
    cards = page.findChildren(ParamCard)
    for index in (9, 19):
        card = cards[index]
        page.ensureWidgetVisible(card)
        if index == 9:
            card.controls["shadow_to"].setCurrentIndex(2)
            card.controls["dy"].setValue(20)
            card.play_button.click()
            handle = card.handle
            handle._lift()
            handle._anim.setCurrentTime(handle._anim.duration())
            overlay = handle.overlay
            assert overlay.shadow_blur == T("shadow.lg")["blur"]
        else:
            card.controls["max_blur"].setValue(60)
            handle = card.handle
            handle.pause()
            handle.setCurrentTime(handle.duration() // 2)
            overlay = handle.sessions[0].overlay
            assert overlay.glow_radius == 60
        assert card.demo.rect().contains(overlay.geometry()), "演示画布截掉了光晕"
        assert card.demo.parentWidget().property("role") == "plain"
        handle.stop()
    page.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 动画页最大辉光与最大上浮投影都完整落在透明画布内")


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.resize(400, 286)
    target = ColorBlock(parent=host)
    target.setGeometry(140, 110, 120, 66)
    host.show()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        app.processEvents()
        check_contour(host, target)
        print(f"[通过] {mode} × {host.devicePixelRatioF():g} 圆角透明、四向辉光、悬停和停止还原")
    check_breath(target)
    check_large_mask(host.devicePixelRatioF())
    check_mask_colors()
    check_center_coverage()
    check_irregular_cache()
    check_live_theme(host, target)
    check_shared_snapshot(target)
    check_static_effect(host, target)
    check_adjacent_buttons(host)
    check_perspective_faces(host)
    check_tilt_shadow(host)
    host.close()
    check_reflow()
    check_demo_limits()


if __name__ == "__main__":
    if "--scale" in sys.argv:
        with checked_callbacks():
            main()
    else:
        # Qt 进程创建应用时读取倍率。独立进程可同时覆盖整倍和分数缩放。
        for scale in ("1", "1.25", "1.5", "2", "2.25"):
            subprocess.run(
                [sys.executable, "-X", "faulthandler", __file__, "--scale"],
                env={**os.environ, "QT_SCALE_FACTOR": scale,
                     "QT_SCALE_FACTOR_ROUNDING_POLICY": "PassThrough"},
                cwd=ROOT, check=True, timeout=60,
            )
