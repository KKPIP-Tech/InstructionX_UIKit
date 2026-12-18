# -*- coding: utf-8 -*-
"""验证独立折线图元的软件最终像素及无虚构的 GPU 计数。"""

import os
from pathlib import Path
import sys
import numpy as np

if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView
from InstructionX_UIKit.charts._line_geometry import line_geometry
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


def patch_geometry(view):
    rng = np.random.default_rng(1159)
    for n in (1, 2, 50, 101, 4500, 100000, 5000000):
        values = rng.integers(-8, 9, n + 20).astype(float)
        view.set_data(values)
        start, stop = 9, n + 9
        view.set_visible_range(start, stop)
        for width in (5, 28, 97, 910):
            current = view._geometry(width, 240)
            view.update_data(0, [-10])
            view.update_data(stop, [10])
            assert view._geometry(width, 240) is current
            for position in (start, stop - 1, start + n // 2, start - 2):
                count = min(int(rng.integers(3, 120)), len(values) - position)
                replacement = rng.integers(-12, 13, count).astype(float)
                values[position:position + count] = replacement
                view.update_data(position, replacement)
                replacement[:] = 1000
                values[start] = 50
                view.update_data(start, [50])
                updated = view._geometry(width, 240)
                rebuilt = line_geometry(values, width, 240, 5 * view.devicePixelRatioF(), start, stop)
                assert np.array_equal(updated.indices, rebuilt.indices)
                assert np.array_equal(updated.points, rebuilt.points)
                assert not view._values.flags.writeable
                assert view.render_stats()["visible_range"] == (start, stop)
    original = view._values.copy()
    for bad, patch in ((-1, []), (0.5, [1]), (len(original), [1]),
                       (1, [[2]]), (3, [np.nan]), (4, [np.inf]), (4, [1j])):
        try:
            view.update_data(bad, patch)
        except (TypeError, ValueError):
            pass
        else:
            raise AssertionError("非法局部更新未被拒绝")
    assert np.array_equal(original, view._values)
    print("[通过] 端点、重复极值、百万点采样、合并更新与原子校验")


def main() -> int:
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    view = LinePrimitiveView(software=True, stroke_width=5)
    view.resize(500, 260)
    patch_geometry(view)
    view.set_data([-10, 0, 0, 0, 11])
    view.set_visible_range(1, 4)
    view.show()
    app.processEvents()
    view.update_data(2, [1])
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
