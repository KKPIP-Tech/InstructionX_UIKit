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
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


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


def check_keyboard():
    from demo.instruments.sections import LayerSection
    from InstructionX_UIKit.components import Button, CheckBox

    for reverse in (False, True):
        window = MainWindow()
        window.resize(1080, 680)
        window.show()
        window.navigate("primary_flight_display")
        window.activateWindow()
        settle()
        page = window._stack._current
        parts = page.findChildren(LayerSection)
        assert len(parts) == 2 and all(not s.findChild(CodeSample) for s in parts)
        if reverse:
            page.article._code_link.setFocus()
        else:
            next(b for b in page.findChildren(Button) if b.text() == "清空").setFocus()
        sequence = []
        visited = set()
        for _ in range(36):
            QTest.keyClick(QApplication.focusWidget(), Qt.Key_Backtab if reverse else Qt.Key_Tab,
                           Qt.ShiftModifier if reverse else Qt.NoModifier)
            QTest.qWait(28)
            widget = QApplication.focusWidget()
            index = next((i for i, s in enumerate(parts) if s.isAncestorOf(widget)), None)
            if index is None:
                break
            sequence.append(index)
            visited.add(widget)
            y = widget.mapTo(page.viewport(), QPoint()).y()
            assert 0 <= y < page.viewport().height(), (index, y, widget)
        assert set(sequence) == {0, 1} and sequence == sorted(sequence, reverse=reverse)
        for section in parts:
            sample = section.findChild(CodeSample)
            assert {section.live.toggle, section.live.view, section.findChild(CheckBox),
                    sample.copy, sample.run, sample.text} <= visited
        delete(window)
        settle()
    print("[通过] 窄窗从两端切入尚未加载的章节，焦点顺序和位置正确")


def check_sections(window):
    from demo.instruments.live import LiveBar
    from demo.instruments.sections import LayerSection

    window.resize(1080, 710)
    for code in ("R02", "R14", "R24", "B02"):
        key = _ENTRIES[code][0]
        window.navigate(key)
        settle()
        page = window._stack._current
        sections = page.findChildren(LayerSection)
        assert len(sections) > 1
        last = sections[-1]
        assert not last.findChild(CodeSample) and not last.findChild(LiveBar)
        window.navigate(key+"#instrument/"+last.instrument_anchor)
        wait_for_scene(lambda: last.live._timer.isActive(), code+" 挂载入口滚入")
        assert last.findChild(CodeSample)
        assert not page.findChild(LiveBar)._timer.isActive()
        last.live.pause()
        original = last.live
        window.navigate("home")
        settle()
        assert not any(b._timer.isActive() for b in page.findChildren(LiveBar))
        window.navigate(key)
        settle()
        assert not page.horizontalScrollBar().maximum()
        for section in sections:
            page.verticalScrollBar().setValue(section.y()-16)
            wait_for_scene(lambda: section.findChild(CodeSample), code+" 滚动加载")
            settle()
            assert len(section.findChildren(LiveBar)) == 1
            assert section.live.view.isVisibleTo(page)
        assert last.live is original and not last.live.running
        page.verticalScrollBar().setValue(0)
        settle()
    window.resize(1280, 880)
    print("[通过] 图层滚动、直达、切页及暂停位置保留")


def main():
    if QApplication.platformName() not in ("offscreen", "minimal"):
        print("[跳过] 复制检查仅在独立离屏剪贴板中执行")
        return
    check_keyboard()
    w = MainWindow()
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.resize(1280, 880)
    w.show()
    settle()
    group = groups()["flight_instruments"]
    assert {item.key for item in group.topics} == {item[0] for item in _ENTRIES.values()}
    w.navigate(group.route)
    settle()
    assert w._path.title.text() == "飞行与航行仪表（EXP）"
    assert not w._stack._current.horizontalScrollBar().maximum()
    check_sections(w)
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
