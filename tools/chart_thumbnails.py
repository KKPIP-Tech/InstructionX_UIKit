# -*- coding: utf-8 -*-
"""从 Demo 的图鉴示例离屏生成明暗缩略图。单张 PNG 包含十二个相邻编号。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QImage, QColor, QPainter
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.theme import T, ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player


def render(entry):
    """只使用图鉴真实配置和当前主题，不读取外部图片、样例包或网络资源。"""
    player = Player(entry)
    try:
        player.widget.on_ui_deactivated()
        if entry.spatial:
            player.widget.resize(528, 264)
            return player.widget.export_image()
        if len(player.views) == 1:
            return player.widget.export_image(size=(596, 298), dpr=1.5)
        image = QImage(880, 440, QImage.Format_RGB32)
        image.fill(QColor(T("color.bg.base")))
        cuts = (0, 274 if entry.key in ("priceVolume","fieldSlice") else 220, 440)
        painter = QPainter(image)
        try:
            for i, view in enumerate(player.views):
                height = cuts[i+1] - cuts[i]
                painter.drawImage(QRect(0,cuts[i],880,height),view.export_image(size=(880,height), dpr=1.))
        finally:
            painter.end()
        return image
    finally:
        delete(player.widget)


def generate():
    app = QApplication.instance() or QApplication([])
    manager = ThemeManager.instance()
    manager.apply(app)
    dest = ROOT / "demo" / "assets" / "charts"
    dest.mkdir(parents=True, exist_ok=True)
    width, height = 480, 240
    for mode in ("light", "dark"):
        manager.set_mode(mode)
        for first in range(0,len(ENTRIES),12):
            sheet = QImage(width*3, height*4, QImage.Format_RGB32)
            sheet.fill(QColor(T("color.bg.base")))
            painter = QPainter(sheet)
            try:
                for i, entry in enumerate(ENTRIES[first:first+12]):
                    frame = render(entry)
                    if frame.isNull():
                        raise RuntimeError(entry.key)
                    frame.setDevicePixelRatio(1.)
                    thumb = frame.scaled(width,height,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                    painter.drawImage(width*(i%3),height*(i//3),thumb)
            finally:
                painter.end()
            path = dest / f"{mode}-{first+1:03d}.png"
            if not sheet.save(str(path), "PNG", 10):
                raise RuntimeError(path)
            print(path.name, flush=True)


if __name__=="__main__":
    generate()
