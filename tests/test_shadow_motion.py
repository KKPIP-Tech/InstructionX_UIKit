# -*- coding: utf-8 -*-
"""在真实的设备像素比下检查辉光与悬停投影的轮廓、方向及还原。"""

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit.anim import property as anim
from InstructionX_UIKit.theme import ThemeManager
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
    host.close()


if __name__ == "__main__":
    if "--scale" in sys.argv:
        with checked_callbacks():
            main()
    else:
        # Qt 进程创建应用时读取倍率。独立进程可同时覆盖整倍和分数缩放。
        for scale in ("1", "1.25", "1.5", "2"):
            subprocess.run(
                [sys.executable, "-X", "faulthandler", __file__, "--scale"],
                env={**os.environ, "QT_SCALE_FACTOR": scale,
                     "QT_SCALE_FACTOR_ROUNDING_POLICY": "PassThrough"},
                cwd=ROOT, check=True, timeout=60,
            )
