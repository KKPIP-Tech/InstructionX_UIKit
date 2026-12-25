# -*- coding: utf-8 -*-
"""验证图标库的按需绘制、颜色、过滤与选择状态。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QApplication
from shiboken6 import delete

from demo.pages import icon_library as icons
from InstructionX_UIKit import ICONOIR_NAMES
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    with checked_callbacks(), patch.object(icons, "get_pixmap", wraps=icons.get_pixmap) as render:
        page = icons._IconLibraryPage()
        page.setAttribute(Qt.WA_ShowWithoutActivating)
        page.resize(1120, 685)
        page.show()
        try:
            grid = page.grid
            wait_for_scene(lambda: len(grid._cache) > 0, "首屏图标绘制")
            assert grid.count() == len(ICONOIR_NAMES)
            assert 0 < render.call_count < grid.count() // 4
            for index in range(0, grid.count(), 120):
                grid.setCurrentRow(index)
                grid.scrollToItem(grid.currentItem(), QAbstractItemView.PositionAtCenter)
                grid.viewport().grab()
                assert len(grid._cache) <= grid._LIMIT
            original = grid.currentItem()
            name = original.text()
            offset = grid.verticalScrollBar().value()
            page.size_combo.setCurrentText("48")
            page.stroke_combo.setCurrentText("2.0")
            app.processEvents()
            assert grid.currentItem() is original and grid.verticalScrollBar().value() == offset
            for mode in ("dark", "light"):
                render.reset_mock()
                theme.set_mode(mode)
                app.processEvents()
                grid.viewport().grab()
                assert grid.currentItem() is original and grid.verticalScrollBar().value() == offset
                assert page.detail._name == name
                assert grid._color == page.detail._color == QColor(T("color.primary"))
                assert len(grid._cache) <= grid._LIMIT
                assert 0 < render.call_count < grid.count() // 4
                render.assert_any_call(name, 48, grid._color, 2.0)
            page.hide()
            render.reset_mock()
            theme.toggle()
            app.processEvents()
            assert render.call_count <= 1 and not grid._cache
            page.show()
            page.search.setText("arrow")
            wait_for_scene(lambda: grid.currentItem() and "arrow" in grid.currentItem().text(), "匹配名称")
            page.solid_combo.setCurrentText("Solid")
            assert "arrow" in grid.currentItem().text() and grid.currentItem().text().endswith("-solid")
            page.search.setText("没有这个图标")
            wait_for_scene(lambda: grid.currentItem() is None, "清空未匹配的预览")
            assert not page.detail.copy_btn.isEnabled()
            page.search.clear()
            wait_for_scene(page.detail.copy_btn.isEnabled, "恢复可复制的预览")
            print("[通过] 图标可见区绘制、缓存上限、选中项、滚动位置、过滤与亮暗换色")
        finally:
            page.close()
            delete(page)


if __name__ == "__main__":
    main()
