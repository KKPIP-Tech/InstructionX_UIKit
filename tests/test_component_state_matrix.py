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
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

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


def main() -> int:
    app = QApplication.instance() or QApplication([])
    manager = ThemeManager.instance()
    manager.apply(app)
    root = QWidget()
    layout = QVBoxLayout(root)
    picker = C.ColorPicker()
    layout.addWidget(picker)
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
                print(f"[通过] {mode} / {name} 的焦点和交互状态")
    finally:
        root.close()
        root.deleteLater()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
