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

import numpy as np
from PySide6.QtCore import QDate, QPoint, Qt, QTime
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QGridLayout, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import DensityManager, components as C
from InstructionX_UIKit.components._mixin import SizeMixin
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


def examples(alternate: bool) -> list[QWidget]:
    """测试数据只存在于测试分支。两组使用相同控件和不同内容。"""
    paths = [{"value": 1, "label": "区域", "children": [
        {"value": 2, "label": "东区"}, {"value": 3, "label": "西区"}]}]
    region = C.Cascader(paths)
    region.set_path([1, 3 if alternate else 2])
    item = C.AutoComplete(["编辑", "查看"])
    item.setText("编辑" if alternate else "查看")
    edit = C.LineEdit("格式不符" if alternate else "输入内容")
    edit.set_error(alternate)
    combo = C.ComboBox(["低优先级", "高优先级"])
    combo.setCurrentIndex(int(alternate))
    return [
        C.Button("正在启动" if alternate else "启动", variant="primary", loading=alternate),
        C.IconButton(text="×" if alternate else "+", shape="circle", variant="primary"),
        edit, item, combo, region,
        C.SpinBox(value=48 if alternate else 12),
        C.DoubleSpinBox(value=2.75 if alternate else 1.25),
        C.DatePicker(date=QDate(2026, 12, 20 if alternate else 19)),
        C.TimePicker(time=QTime(9 if alternate else 8, 15)),
        C.CheckBox("多选", checked=alternate),
        C.RadioButton("单选", checked=alternate),
        C.Switch(checked=alternate), C.Slider(value=70 if alternate else 30),
        C.ColorPicker(T("color.success" if alternate else "color.primary")),
        C.Rating(value=4 if alternate else 2),
        C.SegmentedControl(["一", "二", "三"], current=int(alternate)),
    ]


def example_board() -> tuple[QWidget, list[list[QWidget]]]:
    root = QWidget()
    layout = QGridLayout(root)
    groups = [examples(False), examples(True), examples(False)]
    public = {cls for name, cls in vars(C).items()
              if not name.startswith("_") and isinstance(cls, type) and issubclass(cls, SizeMixin)}
    assert {type(w) for w in groups[0]} == public
    for col, group in enumerate(groups):
        for row, widget in enumerate(group):
            if col == 2:
                widget.setDisabled(True)
            if isinstance(widget, C.RadioButton):
                widget.setAutoExclusive(False)
            if isinstance(widget, C.Slider):
                widget.set_tip_enabled(False)
            layout.addWidget(widget, row, col, Qt.AlignLeft | Qt.AlignVCenter)
    root.resize(820, 1060)
    root.show()
    root.activateWindow()
    return root, groups


def grab(widget: QWidget) -> QImage:
    # 从宿主截取控件的实际矩形。直接抓子控件会在圆角外补上自己的调色板底色。
    root = widget.window()
    assert widget.parentWidget() is root
    image = root.grab(widget.geometry()).toImage().convertToFormat(QImage.Format_RGBA8888)
    assert not image.isNull(), type(widget).__name__
    data = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
    assert data[:, :, 3].any() and np.ptp(data, axis=(0, 1)).max() > 0, type(widget).__name__
    if isinstance(widget, (C.Button, C.IconButton)):
        assert image.pixelColor(0, 0) == QColor(T("color.bg.base")), type(widget).__name__
    if isinstance(widget, C.DatePicker):
        x = image.width() - 1
        y = image.height() - 1
        assert image.pixelColor(x, y) == QColor(T("color.bg.base")), "日期框右下角出现直角边框"
        assert widget.lineEdit().width() >= widget.fontMetrics().horizontalAdvance(widget.text())
    return image


def capture_states(root: QWidget, groups: list[list[QWidget]], height: int):
    """实际发送 Tab，包括日期和时间的多字段停靠，记录各控件第一次到达的画面。"""
    normal, alternate, disabled = groups
    # 日历弹出窗关闭后，离屏平台可能还没把活动窗口交还给测试宿主。
    assert QApplication.activePopupWidget() is None
    root.activateWindow()
    assert QTest.qWaitForWindowActive(root, 2000), "输入控件宿主未激活"
    QTest.mouseMove(root, QPoint(1, 1))
    previous = QApplication.focusWidget()
    if previous:
        previous.clearFocus()
    QApplication.processEvents()
    result = {}
    for control, other, off in zip(normal, alternate, disabled):
        label = type(control).__name__
        assert all(w.height() == height for w in (control, other, off)), (label, height)
        assert not off.isEnabled()
        baseline, changed, inactive = grab(control), grab(other), grab(off)
        assert changed != baseline, (label, "切换后的内容不可见")
        assert inactive != baseline, (label, "禁用后无视觉变化")
        result[label] = [baseline, changed, None, inactive]

    reached = set()
    for step in range(5 * len(normal)):
        QTest.keyClick(QApplication.focusWidget() or root, Qt.Key_Tab)
        QApplication.processEvents()
        current = QApplication.focusWidget()
        assert current is not None and current.isEnabled() and root.isAncestorOf(current), (
            step, root.isActiveWindow(), type(current).__name__)
        for control in normal:
            if current != control and not control.isAncestorOf(current):
                continue
            if control not in reached:
                label = type(control).__name__
                focused = grab(control)
                assert focused != result[label][0], (label, "键盘焦点不可见")
                result[label][2] = focused
                reached.add(control)
            break
        if len(reached) == len(normal):
            return result
    raise AssertionError(("Tab 无法到达", [type(w).__name__ for w in normal if w not in reached]))


def save_matrix(root, rows, mode, density, height) -> None:
    """只拼接控件原始抓图。所有采样与对比在拼接前进行。"""
    dpr = root.devicePixelRatioF()
    label_width, margin = 186, 24
    row_height = height + 18
    header = 102
    widest = max(image.deviceIndependentSize().width()
                 for images in rows.values() for image in images)
    column = int(widest + 36)
    width, total = margin * 2 + label_width + 4 * column, header + len(rows) * row_height + margin
    board = QImage(round(width * dpr), round(total * dpr), QImage.Format_RGBA8888)
    board.setDevicePixelRatio(dpr)
    board.fill(QColor(T("color.bg.base")))
    title = "亮色" if mode == "light" else "暗色"
    name = {"compact": "紧凑", "standard": "标准", "touch": "触控"}[density]
    headings = ("组件", "常态", "内容或状态变化", "键盘焦点", "禁用")
    with QPainter(board) as painter:
        font = root.font()
        font.setPixelSize(int(T("font.lg")))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(T("color.text.primary")))
        painter.drawText(margin, 36, f"输入控件    {title}  /  {name}    {height} px    {dpr:g} 倍")
        font.setPixelSize(int(T("font.md")))
        painter.setFont(font)
        painter.fillRect(0, 58, width, 40, QColor(T("color.bg.muted")))
        for idx, text in enumerate(headings):
            x = margin if idx == 0 else margin + label_width + (idx - 1) * column
            painter.drawText(x, 83, text)
        font.setBold(False)
        painter.setFont(font)
        for index, (label, images) in enumerate(rows.items()):
            top = header + row_height * index
            painter.setPen(QColor(T("color.text.secondary")))
            painter.drawText(margin, top + row_height // 2 + 5, label)
            for i, image in enumerate(images):
                x = margin + label_width + i * column
                y = top + (row_height - height) // 2
                painter.drawImage(x, y, image)
            painter.setPen(QColor(T("color.border.subtle")))
            painter.drawLine(margin, top + row_height, width - margin, top + row_height)
    folder = ROOT / "tests" / "shots" / "states" / f"dpr_{dpr:g}"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{mode}_{density}.png"
    assert board.save(str(file)), file
    assert QImage(str(file)).size() == board.size()
    print(f"[通过] {file.relative_to(ROOT)}，{len(rows)} 个组件，{len(rows) * 4} 组画面")


def check_date_popup(group) -> None:
    """验证移除原生边框后点击箭头仍能打开日历，取消后不更改原日期。"""
    widget = next(w for w in group if isinstance(w, C.DatePicker))
    before = widget.date()
    QTest.mouseClick(widget, Qt.LeftButton, pos=QPoint(widget.width() - 8, widget.height() // 2))
    QApplication.processEvents()
    assert widget.calendar().isVisible()
    QTest.keyClick(widget.calendar(), Qt.Key_Escape)
    QApplication.processEvents()
    assert not widget.calendar().isVisible() and widget.date() == before


def check_matrix(app: QApplication, manager: ThemeManager) -> None:
    root, groups = example_board()
    density = DensityManager(root)
    try:
        for mode in ("light", "dark"):
            manager.set_mode(mode)
            for name in ("compact", "standard", "touch"):
                density.apply(name)
                app.processEvents()
                height = density.spec.control_height
                rows = capture_states(root, groups, height)
                save_matrix(root, rows, mode, name, height)
                check_date_popup(groups[0])
    finally:
        root.close()
        root.deleteLater()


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
    check_matrix(app, manager)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
