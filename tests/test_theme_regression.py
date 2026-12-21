# -*- coding: utf-8 -*-
"""主题动态属性刷新与视觉契约回归。"""

import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit.theme import ThemeManager, set_property
from tests.perf.qt_window_check import wait_for_scene

app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)
_FAILURES = []


class RecordingStyle:
    """记录真实样式调用，不接管任何 Qt 样式对象的所有权。"""

    def __init__(self, widget):
        self._style = widget.style()
        self.polished = []
        self.unpolished = []

    def polish(self, obj):
        self.polished.append(obj)
        self._style.polish(obj)

    def unpolish(self, obj):
        self.unpolished.append(obj)
        self._style.unpolish(obj)


def case(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
        return function
    return decorate


@case("同值动态属性跳过样式刷新")
def _():
    widget = QWidget()
    style = RecordingStyle(widget)
    widget.style = lambda: style
    set_property(widget, "size", "md")
    if widget.property("uiksize") != "md":
        raise AssertionError("size 应继续映射为 uiksize")
    if style.unpolished.count(widget) != 1 or style.polished.count(widget) != 1:
        raise AssertionError("首次设置应恰好执行一次 unpolish/polish")
    for _index in range(20):
        set_property(widget, "size", "md")
    if style.unpolished.count(widget) != 1 or style.polished.count(widget) != 1:
        raise AssertionError("同值属性不应重复 unpolish/polish")
    set_property(widget, "size", "lg")
    if style.unpolished.count(widget) != 2 or style.polished.count(widget) != 2:
        raise AssertionError("不同值应恰好增加一次 unpolish/polish")
    if widget.property("uiksize") != "lg":
        raise AssertionError("变化后的属性值未生效")
    widget.deleteLater()


@case("亮暗焦点令牌可独立覆盖，输入错误优先且旧主题兼容")
def _():
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QVBoxLayout
    from InstructionX_UIKit.components import Button, ComboBox, LineEdit, Switch
    from InstructionX_UIKit.theme import T, build_qss
    from InstructionX_UIKit.tokens import TokenState

    manager = ThemeManager.instance()
    state = TokenState.instance()
    original_mode = manager.mode
    root = QWidget()
    layout = QVBoxLayout(root)
    edit = LineEdit()
    controls = (edit, Button("操作"), Button("执行", variant="primary"), ComboBox(), Switch())
    for control in controls:
        layout.addWidget(control)
    root.show()
    root.activateWindow()

    def border(widget):
        widget.setFocus()
        app.processEvents()
        wait_for_scene(widget.hasFocus, f"{type(widget).__name__} 获得焦点")
        image = widget.grab().toImage()
        return image.pixelColor(image.width() // 2, 0)

    try:
        for mode in ("light", "dark"):
            manager.set_mode(mode)
            assert T("color.focus") == T("color.primary")
            state.set_token("color.focus", T("color.success"))
            assert T("color.focus") != T("color.primary")
            app.setStyleSheet(build_qss(state.tokens))
            for control in controls:
                assert border(control) == QColor(T("color.focus")), (mode, type(control).__name__)
            edit.set_error(True)
            assert border(edit) == QColor(T("color.danger"))
            edit.set_error(False)
            old = state.tokens
            del old["color.focus"]
            app.setStyleSheet(build_qss(old))
            assert "color.focus" not in old
            assert border(edit) == QColor(T("color.primary"))
            state.reset_token("color.focus")
    finally:
        root.close()
        root.deleteLater()
        state.reset_token("color.focus")
        manager.set_mode(original_mode)
        manager.apply(app)


def _contrast(a, b):
    """以实际像素计算相对亮度和对比度。"""
    def luminance(color):
        def linear(x):
            return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

        r, g, b, _ = color.getRgbF()
        return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)

    dark, light = sorted((luminance(a), luminance(b)))
    return (light + 0.05) / (dark + 0.05)


@case("辅助文字对比度与占位符实际调色板随主题、启用状态切换")
def _():
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QTextEdit, QVBoxLayout

    from InstructionX_UIKit.components import LineEdit, TextArea
    from InstructionX_UIKit.theme import T

    manager = ThemeManager.instance()
    original = manager.mode
    root = QWidget()
    layout = QVBoxLayout(root)
    fields = [QLineEdit(), LineEdit(), QTextEdit(), TextArea(), QPlainTextEdit(), QComboBox()]
    for field in fields:
        field.setPlaceholderText("输入内容")
        layout.addWidget(field)
    root.show()
    try:
        for mode in ("light", "dark", "light"):
            manager.set_mode(mode)
            app.processEvents()
            ink = QColor(T("color.text.tertiary"))
            for surface in ("bg.base", "bg.subtle", "bg.canvas", "bg.muted", "bg.elevated", "primary.subtle"):
                assert _contrast(ink, QColor(T("color." + surface))) >= 4.5, (mode, surface)
            for field in fields:
                for enabled in (True, False, True):
                    field.setEnabled(enabled)
                    app.processEvents()
                    actual = field.palette().color(QPalette.PlaceholderText)
                    expected = ink if enabled else QColor(T("color.text.disabled"))
                    assert actual == expected, (field, mode, enabled, actual, expected)
    finally:
        root.close()
        root.deleteLater()
        manager.set_mode(original)


@case("开关在两种主题和三档密度下的轨道、手柄、焦点与禁用像素")
def _():
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QColor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QVBoxLayout

    from InstructionX_UIKit import DensityManager
    from InstructionX_UIKit.components import Switch
    from InstructionX_UIKit.theme import T

    root = QWidget()
    layout = QVBoxLayout(root)
    controls = (Switch(True), Switch(False))
    for control in controls:
        layout.addWidget(control)
    manager = ThemeManager.instance()
    original = manager.mode
    density = DensityManager(root)
    root.show()
    root.activateWindow()

    def sample(control):
        image = control.grab().toImage()
        y = image.height() // 2
        x = round(6 * image.devicePixelRatio())
        left = image.pixelColor(x, y)
        right = image.pixelColor(image.width() - 1 - x, y)
        track, thumb = (left, right) if control.isChecked() else (right, left)
        assert thumb == QColor(T("color.on.primary")), thumb
        if control.isEnabled():
            assert _contrast(track, thumb) >= 3.0, (track, thumb)
        else:
            assert track == QColor(T("color.text.disabled")), track
        return track.name()

    try:
        for theme in ("light", "dark"):
            manager.set_mode(theme)
            for name in ("compact", "standard", "touch"):
                density.apply(name)
                app.processEvents()
                for control in controls:
                    checked = control.isChecked()
                    QTest.mouseMove(root, QPoint(1, 1))
                    wait_for_scene(lambda: not control.underMouse(), "鼠标离开开关")
                    control.setFocus(Qt.TabFocusReason)
                    app.processEvents()
                    wait_for_scene(control.hasFocus, "开关获得键盘焦点")
                    focused = control.grab().toImage()
                    control.clearFocus()
                    assert focused != control.grab().toImage()
                    normal = sample(control)
                    QTest.mouseMove(control, control.rect().center())
                    wait_for_scene(control.underMouse, "开关收到悬停事件")
                    hover = sample(control)
                    QTest.mousePress(control, Qt.LeftButton)
                    pressed = sample(control)
                    control.setDisabled(True)
                    QTest.mouseRelease(control, Qt.LeftButton)
                    disabled = sample(control)
                    assert control.isChecked() == checked
                    colors = normal, hover, pressed, disabled
                    assert len(set(colors)) == 4, (theme, name, checked, colors)
                    control.setEnabled(True)
    finally:
        root.close()
        root.deleteLater()
        manager.set_mode(original)


@case("按钮和图标按钮的禁用色覆盖每个变体，文字与链接保留透明底")
def _():
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QGridLayout

    from InstructionX_UIKit import DensityManager
    from InstructionX_UIKit.components import Button, IconButton
    from InstructionX_UIKit.theme import T

    root = QWidget()
    layout = QGridLayout(root)
    variants = ("default", "primary", "danger", "dashed", "text", "link")
    buttons = [Button("按钮", variant=key) for key in variants]
    buttons += [Button("等待", variant=key, loading=True) for key in variants]
    icons = [IconButton(text="+", shape="circle", variant=key)
             for key in ("default", "primary", "danger", None)]
    for index, widget in enumerate(buttons + icons):
        widget.setEnabled(False)
        layout.addWidget(widget, index // len(variants), index % len(variants))
    manager = ThemeManager.instance()
    original = manager.mode
    density = DensityManager(root)
    root.show()
    try:
        for name in ("compact", "standard", "touch"):
            density.apply(name)
            for mode in ("light", "dark"):
                manager.set_mode(mode)
                app.processEvents()
                for widget in buttons + icons:
                    key = widget.property("variant")
                    context = (type(widget).__name__, key, mode, name)
                    assert not widget.isEnabled(), context
                    fg = widget.palette().color(widget.foregroundRole())
                    assert fg == QColor(T("color.text.disabled")), (context, fg)
                    image = widget.grab().toImage()
                    fill = image.pixelColor(round(4 * image.devicePixelRatio()), image.height() // 2)
                    if key in ("text", "link", None):
                        assert fill.alpha() == 0, (context, fill)
                    else:
                        assert fill == QColor(T("color.bg.muted")), (context, fill)
    finally:
        root.close()
        root.deleteLater()
        manager.set_mode(original)


if __name__ == "__main__":
    app.processEvents()
    raise SystemExit(1 if _FAILURES else 0)
