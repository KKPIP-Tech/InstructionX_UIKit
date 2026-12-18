# -*- coding: utf-8 -*-
"""核对组件入口、用法示例，以及拆出的两个独立页面交互。"""

import inspect
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QWidget
from shiboken6 import delete

from demo.main_window import MainWindow
from demo.pages import NAV, USAGE
from InstructionX_UIKit import components
from InstructionX_UIKit.components import CircleProgress, DoubleSpinBox, SegmentedControl, Slider
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def check_catalog():
    pages = [(key, title) for _, _, group in NAV for key, title, _ in group]
    assert len({key for key, _ in pages}) == len(pages)
    docs = (ROOT / "docs/USAGE.md").read_text(encoding="utf-8")
    widgets = [name for name, obj in vars(components).items()
               if not name.startswith("_") and inspect.isclass(obj)
               and issubclass(obj, QWidget)]
    assert len(widgets) >= 66
    for name in widgets:
        keys = [key for key, title in pages if title.split()[0] == name]
        assert len(keys) == 1, (name, keys)
        assert name in USAGE[keys[0]] and name in docs, name
    print(f"[通过] {len(widgets)} 个公开组件的独立入口、用法及手册，{len(pages)} 个页面键唯一")


def check_pages(window):
    window.navigate("double_spin_box")
    page = window._page_cache["double_spin_box"]
    boxes = page.findChildren(DoubleSpinBox)
    assert len(boxes) == 5 and sum(box.isEnabled() for box in boxes) == 4
    rate = next(box for box in boxes if box.accessibleName() == "播放倍速")
    assert rate.singleStep() == 0.25 and rate.value() == 1.25
    rate.stepUp()
    assert any("40.0 秒" in label.text() for label in page.findChildren(QLabel))
    rate.setValue(0)
    assert rate.value() == 0.25
    assert any("240.0 秒" in label.text() for label in page.findChildren(QLabel))
    window.navigate("circle_progress")
    page = window._page_cache["circle_progress"]
    ring = page.findChild(CircleProgress)
    state = page.findChild(SegmentedControl)
    slider = page.findChild(Slider)
    for value in (0, 50, 100):
        slider.setValue(value)
        assert ring.value() == value
        for i, status in enumerate(("normal", "success", "warning", "error")):
            state.set_current(i, animate=False)
            assert ring.status() == status and ring.value() == value
    window.navigate("double_spin_box")
    assert rate.value() == 0.25 and rate.isVisible()
    print("[通过] 小数步进、下限、环形进度与四种状态可独立调整，切页保存输入")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    check_catalog()
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1280, 820)
    window.show()
    app.processEvents()
    try:
        check_pages(window)
    finally:
        window.close()
        delete(window)
        app.processEvents()


if __name__ == "__main__":
    with checked_callbacks():
        main()
