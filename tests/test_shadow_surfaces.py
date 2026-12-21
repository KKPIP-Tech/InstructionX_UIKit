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
from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit._shadow import PathShadow
from InstructionX_UIKit.components import Dialog, Drawer
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState
from tests.perf.qt_window_check import checked_callbacks


def alpha(image):
    mask = image.convertToFormat(QImage.Format_Alpha8)
    return np.frombuffer(mask.constBits(), np.uint8).reshape(
        mask.height(), mask.bytesPerLine())[:, :mask.width()].astype(np.int16)


def check_clear_edges(a):
    assert max(a[:, [0, -1]].max(), a[[0, -1], :].max()) <= 1, "阴影在窗口边缘被截断"
    assert not a[:3, :3].any() and not a[-3:, -3:].any()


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
    QApplication.processEvents()
    card = dialog._card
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


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.resize(804, 588)
    host.show()
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        app.processEvents()
        check_tiles()
        check_dialog(host)
        check_drawer(host)
        app.sendPostedEvents(None, QEvent.DeferredDelete)
    host.close()


if __name__ == "__main__":
    with checked_callbacks():
        main()
