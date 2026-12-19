# -*- coding: utf-8 -*-
"""输入组件的亮暗主题和密度状态回归，使用 Qt 离屏窗口。"""

from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget

from InstructionX_UIKit import DensityManager, components as C
from InstructionX_UIKit.theme import T, ThemeManager


def check_swatch(widget: C.ColorPicker) -> None:
    """即使色块与主题焦点色重合，仍能分辨独立的外框。"""
    widget.set_color(T("color.focus"))
    target = widget.focusProxy()
    assert target is not None
    root = widget.window()
    QTest.mouseMove(root, QPoint(1, 1))
    widget.clearFocus()
    normal = target.grab().toImage()
    widget.setFocus(Qt.TabFocusReason)
    focused = target.grab().toImage()
    assert widget.hasFocus() and target.hasFocus() and focused != normal
    assert focused.pixelColor(focused.width() // 2, 0) == QColor(T("color.focus"))
    assert focused.pixelColor(focused.width() // 2, focused.height() // 2) == widget.color()
    widget.clearFocus()
    QTest.mouseMove(target, target.rect().center())
    hover = target.grab().toImage()
    QTest.mousePress(target, Qt.LeftButton)
    pressed = target.grab().toImage()
    # 在控件外释放，避免启动系统颜色对话框。
    QTest.mouseRelease(target, Qt.LeftButton, pos=QPoint(-1, -1))
    assert hover != normal and pressed != hover
    assert widget.color() == QColor(T("color.focus"))


def check_buttons(buttons) -> None:
    """纯色填充与焦点色相同时，符号、图标和正文都应保留内侧对比线。"""
    for button in buttons:
        button.clearFocus()
        before = button.grab().toImage()
        button.setFocus(Qt.TabFocusReason)
        assert button.hasFocus()
        after = button.grab().toImage()
        assert before != after
        x = after.width() // 2
        expected = QColor(T("color.on.primary"))
        # 正圆顶点有抗锯齿。按逻辑像素位置换算采样行，允许边缘混色。
        y = int(1.5 * after.devicePixelRatio())
        actual = after.pixelColor(x, y)
        assert max(abs(a - b) for a, b in zip(actual.getRgb(), expected.getRgb())) <= 65, (
            button, actual, expected
        )
        button.clearFocus()
        assert before == button.grab().toImage()


def check_slider(slider: C.Slider) -> None:
    """横向与纵向滑块在端点聚焦时应保持手柄位置，禁用后不留彩色滑槽。"""
    for value in (0, 33, 100):
        slider.setValue(value)
        slider.clearFocus()
        option = QStyleOptionSlider()
        slider.initStyleOption(option)
        knob = slider.style().subControlRect(
            QStyle.CC_Slider, option, QStyle.SC_SliderHandle, slider
        )
        normal = slider.grab().toImage()
        slider.setFocus(Qt.TabFocusReason)
        focused = slider.grab().toImage()
        center = knob.center() * focused.devicePixelRatio()
        assert normal != focused and normal.pixelColor(center) == focused.pixelColor(center)
        assert focused.pixelColor(focused.width() // 2, 0) == QColor(T("color.focus"))
        slider.setEnabled(False)
        disabled = slider.grab().toImage()
        slider.setEnabled(True)
        assert slider.value() == value
        primary = QColor(T("color.primary"))
        assert all(disabled.pixelColor(x, y) != primary
                   for y in range(disabled.height()) for x in range(disabled.width()))


def main() -> int:
    app = QApplication.instance() or QApplication([])
    manager = ThemeManager.instance()
    manager.apply(app)
    root = QWidget()
    layout = QVBoxLayout(root)
    picker = C.ColorPicker()
    layout.addWidget(picker)
    icon = root.style().standardIcon(QStyle.SP_DialogApplyButton)
    buttons = []
    for key in ("primary", "danger"):
        buttons.extend((
            C.Button("执行", variant=key),
            C.Button("+", variant=key, shape="circle"),
            C.IconButton(text="+", variant=key, shape="circle"),
            C.IconButton(icon=icon, variant=key, shape="circle"),
        ))
    for button in buttons:
        layout.addWidget(button)
    sliders = (C.Slider(), C.Slider(Qt.Vertical))
    sliders[0].setFixedWidth(160)
    sliders[1].setFixedHeight(128)
    for slider in sliders:
        slider.set_tip_enabled(False)
        layout.addWidget(slider)
    density = DensityManager(root)
    root.show()
    root.activateWindow()
    try:
        for mode in ("light", "dark"):
            manager.set_mode(mode)
            for name in ("compact", "standard", "touch"):
                density.apply(name)
                app.processEvents()
                check_swatch(picker)
                check_buttons(buttons)
                for slider in sliders:
                    check_slider(slider)
                print(f"[通过] {mode} / {name} 的焦点和交互状态")
    finally:
        root.close()
        root.deleteLater()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
