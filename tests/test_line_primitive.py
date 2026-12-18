# -*- coding: utf-8 -*-
"""验证独立折线图元的软件最终像素及无虚构的 GPU 计数。"""

import os
from pathlib import Path
import sys

if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def check_pixels(image):
    width, height = image.width(), image.height()
    assert width > 0 and height > 0
    primary = QColor(T("color.primary"))
    background = QColor(T("color.bg.base"))
    assert image.pixelColor(width // 2, height * 3 // 4).rgb() == background.rgb()
    for x, y in ((0.25, 0.5), (0.75, 0.5), (0.5, 0.01)):
        assert any(image.pixelColor(int(width * x) + dx, int(height * y) + dy).rgb()
                   == primary.rgb() for dx in range(-3, 4) for dy in range(-2, 3))


def main() -> int:
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    view = LinePrimitiveView(software=True, stroke_width=5)
    view.resize(500, 260)
    view.set_data([-10, 0, 1, 0, 11])
    view.set_visible_range(1, 4)
    view.show()
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        app.processEvents()
        check_pixels(view.grab().toImage())
        stats = view.render_stats()
        assert stats["backend"] == "raster" and stats["sampled_count"] == 3
        assert not any(stats[key] for key in ("vertices", "uploads", "draws", "buffer_id"))
    view.set_data([])
    app.processEvents()
    assert view.render_stats()["sampled_count"] == 0
    view.close()
    print("[通过] 软件折线像素、可见区间、主题切换和清空")
    return 0


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
