# -*- coding: utf-8 -*-
"""验证两个实验分类、医疗数据来源和只由用户触发的外部操作。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from shiboken6 import delete

from InstructionX_UIKit.components import Button
from InstructionX_UIKit.theme import T, ThemeManager
from demo.main_window import MainWindow
from demo.manual.catalog import groups
from demo.manual.examples import lessons
from demo.manual.overview import _TopicRow
from demo.pages import NEW_COMPONENTS
from tests.perf.qt_window_check import checked_callbacks


TITLES = {
    "flight_instruments": "飞行与航行仪表（EXP）",
    "medical": "医疗数据可视化与HIS系统（EXP）",
}
URL = "https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files"


def settle():
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_navigation(window):
    sidebar = window._sidebar
    search = sidebar._search
    assert {k: g.title for k, g in groups().items() if g.title.endswith("（EXP）")} == TITLES
    assert "medical_sources" not in NEW_COMPONENTS
    rows = {row.target: row for row in window._page_cache["home"].findChildren(_TopicRow)}
    for key, title in TITLES.items():
        assert rows[groups()[key].route].accessibleName() == title
        header = sidebar._headers[key]
        assert header.link.text() == header.link.accessibleName() == title
        assert title in header.fold.accessibleName()
        lines = header.link._text_lines()
        assert "".join(lines) == title and lines[-1].endswith("（EXP）")
        fm = QFontMetrics(header.link._font())
        available = header.link.width() - 2 * T("space.2") - T("space.4") - T("layout.icon.gap")
        assert max(map(fm.horizontalAdvance, lines)) <= available
        assert len(lines) * fm.height() <= header.link.height()
    for query in ("EXP", "（exp）", "实验性"):
        search.setText(query)
        assert {item.topic.group for item in sidebar._results} == set(TITLES)
        assert {k for k, h in sidebar._headers.items() if not h.isHidden()} == set(TITLES)
    assert list(window._page_cache) == ["home"]
    for key, title in TITLES.items():
        for query in (title, title.removesuffix("（EXP）"), key):
            search.setText(query)
            assert tuple(item.topic for item in sidebar._results) == groups()[key].topics
            QTest.keyClick(search, Qt.Key_Return)
            settle()
            assert window._current == groups()[key].route
            assert window._path.title.text() == title
            assert title in {label.text() for label in window._stack._current.findChildren(QLabel)}
    for query, target in (("A01", "airspeed"), ("his", "group/medical"),
                          ("WFDB", "medical_sources"), ("PTB-XL", "medical_sources")):
        search.setText(query)
        QTest.keyClick(search, Qt.Key_Return)
        settle()
        assert window._current == target, query
    assert window._path.group.text() == TITLES["medical"]
    print("[通过] 两个实验分类的完整标题、搜索过滤、旧名称与仪表编号")


def check_links(window, opened, clipboard):
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        for route in ("group/medical", "medical_sources"):
            window.navigate(route)
            settle()
            page = window._stack._current
            assert not page.horizontalScrollBar().maximum()
            assert any("CC BY 4.0" in w.text() for w in page.findChildren(QLabel))
    opened.assert_not_called()
    clipboard.assert_not_called()
    for route in ("group/medical", "medical_sources"):
        window.navigate(route)
        settle()
        page = window._stack._current
        buttons = {b.text(): b for b in page.findChildren(Button)}
        link = buttons["打开 PhysioNet 下载目录"]
        opened.return_value = False
        link.click()
        opened.assert_called_once_with(QUrl(URL))
        assert any("无法打开浏览器" in w.text() for w in page.findChildren(QLabel))
        buttons["复制链接"].click()
        clipboard.return_value.setText.assert_called_once_with(URL)
        opened.assert_called_once()
        opened.reset_mock()
        clipboard.reset_mock()
        opened.return_value = True
        link.click()
        opened.assert_called_once_with(QUrl(URL))
        assert any("已请求系统浏览器" in w.text() for w in page.findChildren(QLabel))
        opened.reset_mock()
    source = lessons()["medical_sources"].source(runnable=True)
    assert source.count("https://") == 1 and URL in source
    notices = (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8")
    for text in (URL, "10.1038/s41597-020-0495-6", "10.13026/kfzx-aw45",
                 "10.1038/s44360-026-00096-z", "CC BY 4.0"):
        assert text in notices
    assert URL in (ROOT / "docs/USAGE.md").read_text(encoding="utf-8")
    print("[通过] 无自动打开、单一外链、失败提示、复制及论文与数据署名")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with patch.object(QDesktopServices, "openUrl") as opened, patch.object(QApplication, "clipboard") as clip:
        window = MainWindow()
        try:
            window.setAttribute(Qt.WA_ShowWithoutActivating)
            window.resize(1080, 680)
            window.show()
            settle()
            check_navigation(window)
            check_links(window, opened, clip)
        finally:
            window.close()
            delete(window)
            settle()


if __name__ == "__main__":
    with checked_callbacks():
        main()
