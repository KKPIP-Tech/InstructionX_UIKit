# -*- coding: utf-8 -*-
"""所有布局的实尺寸预览、断点和实例连续性。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.tokens import Breakpoint
from demo.main_window import MainWindow
from demo.manual.catalog import groups
from demo.manual.layout_preview import LayoutPreview
from tests.perf.qt_window_check import checked_callbacks


def settle():
    for _ in range(5):
        QApplication.processEvents()


def check_preview(window, key):
    window.navigate(key)
    settle()
    page = window._page_cache[key]
    assert page.article.key == key and page.article.api
    preview = page.findChild(LayoutPreview)
    content = preview.content
    assert preview.isVisible() and content.isVisible()
    for index, pixels in ((1, 768), (2, 390), (0, 0), (2, 390), (0, 0)):
        preview.control.set_current(index, animate=False)
        settle()
        available = preview.stage.width() - 2
        width = min(pixels or available, available)
        assert preview.content is content
        assert content.width() == width, (key, width, content.geometry())
        assert abs(content.x() * 2 + width - preview.stage.width()) <= 1, key
        assert str(width) in preview.readout.text()
        assert Breakpoint.from_width(width) in preview.readout.text()
        assert not page.horizontalScrollBar().maximum(), key
    print(f"[通过] {key} 真实控件、断点与可用宽度")


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        window = MainWindow()
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        try:
            window.resize(1440, 900)
            window.show()
            topics = groups()["layouts"].topics
            assert len(topics) == 13
            for item in topics:
                check_preview(window, item.key)
            window.resize(1000, 700)
            check_preview(window, "sidebar_layout")
        finally:
            window.close()
            delete(window)
            settle()


if __name__ == "__main__":
    main()
