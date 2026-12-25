# -*- coding: utf-8 -*-
"""在按钮文字两侧的留白内检查背景，避免把字形的抗锯齿边缘当成底色。"""

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor


def check_primary_button(image, window, button, expected, tolerance):
    """左右各取九个点，每个点都必须符合主色，按截图 DPR 转换坐标。"""
    assert button.isVisibleTo(window) and button.property("variant") == "primary"
    assert button.width() >= 24 and button.height() >= 12, button.size()
    dpr = image.devicePixelRatioF()
    target = QColor(expected)
    for edge in (7, button.width() - 8):
        for x in range(edge - 1, edge + 2):
            for y in range(button.height() // 2 - 1, button.height() // 2 + 2):
                point = button.mapTo(window, QPoint(x, y))
                px = int((point.x() + 0.5) * dpr)
                py = int((point.y() + 0.5) * dpr)
                assert image.valid(px, py), (point, dpr, image.size())
                actual = image.pixelColor(px, py)
                delta = max(abs(a - b) for a, b in zip(actual.getRgb(), target.getRgb()))
                assert delta <= tolerance, (
                    f"主按钮背景应为 {target.name()}，实际 {actual.name()}，"
                    f"坐标 {(px, py)}，DPR {dpr}，最大通道差 {delta}"
                )
