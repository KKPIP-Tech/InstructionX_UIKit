# -*- coding: utf-8 -*-
"""仪表分类、侧栏检索、手册参数说明、独立脚本和图层的真实页面路径。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, accessibility_state, set_language
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit.components import Reading
from demo.instruments.catalog import _create
from demo.instruments.page import Playback
from tests.perf.qt_window_check import checked_callbacks


def grab(widget):
    QApplication.processEvents()
    return widget.grab().toImage()


def color(img, x, y):
    dpr = img.devicePixelRatio()
    return img.pixelColor(round(x*dpr), round(y*dpr))


from demo.instruments.catalog import _ENTRIES
from demo.instruments.declarations import SCHEMAS
from demo.instruments.overlays import MOUNTS
from demo.main_window import MainWindow
from demo.manual.catalog import groups
from demo.manual.code import CodeSample
from demo.manual.reference import reference
from tests.test_manual_navigation import settle


def _open(window, term, key, location=""):
    search = window._sidebar._search
    search.setText(term)
    QTest.keyClick(search, Qt.Key_Return)
    settle()
    assert (window._current, window._location) == (key, location), (
        term, window._current, window._location)
    return window._stack._current


def _verify(sample, name):
    sample.toggle.setChecked(True)
    sample.copy.click()
    code = QApplication.clipboard().text()
    assert "from demo" not in code and name in code
    assert code.rstrip() == sample._lesson.source(runnable=True).rstrip()
    sample.run.click()
    settle()
    preview = sample.window()._example_runner.preview
    assert preview.isVisible() and not preview.grab().isNull()
    sample.window()._example_runner.close()
    sample.toggle.setChecked(False)


def main():
    if QApplication.platformName() not in ("offscreen", "minimal"):
        print("[跳过] 复制检查仅在独立离屏剪贴板中执行")
        return
    w = MainWindow()
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.resize(1280, 880)
    w.show()
    settle()
    group = groups()["flight_instruments"]
    assert {item.key for item in group.topics} == {item[0] for item in _ENTRIES.values()}
    w.navigate(group.route)
    settle()
    assert w._path.title.text() == "飞行与航行仪表"
    assert not w._stack._current.horizontalScrollBar().maximum()
    summaries = {}
    for code, (key, name, _, _) in sorted(_ENTRIES.items()):
        page = _open(w, code, key)
        assert _open(w, name, key) is page
        assert not page.horizontalScrollBar().maximum(), name
        summaries.update({m.anchor: m.detail for m in reference(key)})
        _verify(page.article.sample, name)
        for playback in page.findChildren(Playback):
            assert not playback._timer.isActive()
    for code, (key, anchor, name, _) in sorted(MOUNTS.items()):
        page = _open(w, code, key, "instrument/" + name)
        assert _open(w, name, key, "instrument/" + name) is page
        section = next(s for s in page.article._sections if getattr(s, "instrument_anchor", None) == name)
        sample = section.findChild(CodeSample)
        assert sample._lesson.build.__name__ == anchor
        _verify(sample, name)
    assert len(SCHEMAS) == len(_ENTRIES) + len(MOUNTS)
    for key, schema in SCHEMAS.items():
        assert schema in summaries[key], key
    delete(w)
    settle()
    print("[通过]", len(_ENTRIES), "独立页和", len(MOUNTS), "附属项的导航、复制、运行与字段说明")


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        ThemeManager.instance().apply(app)
        main()
