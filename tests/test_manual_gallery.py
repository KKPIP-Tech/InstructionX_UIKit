# -*- coding: utf-8 -*-
"""验证动效画廊、单项用法、分类链接和实时参数。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from demo.main_window import MainWindow
from demo.manual.showcase import examples
from demo.manual.overview import _TopicRow
from tests.perf.qt_window_check import checked_callbacks


def settle():
    for _ in range(3):
        QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def check_motion(window, key):
    window.resize(1080, 720)
    window.navigate("group/" + key)
    settle()
    catalog = window._stack._current
    rows = {link.target: link for link in catalog.findChildren(_TopicRow)}
    entries = examples(key)
    rows[entries[0].route].click()
    settle()
    page = window._stack._current
    chooser = page.article.chooser
    assert chooser._current == entries[0]
    _, grid, _ = chooser._targets[entries[0].name]
    cards = grid.cards
    edit = window._sidebar._search
    for item in entries:
        for text in (item.title, item.name):
            edit.setText(text)
            QTest.keyClick(edit, Qt.Key_Return)
            assert chooser._current == item
            assert window._current == key and window._location == "example/" + item.name
        settle()
        assert item.route in rows and window._path.title.text() == item.label
        panel = page.article.api
        assert panel.owner.currentText() == item.name
        assert panel._drawn and all(b.member.owner == item.name for b in panel._drawn)
        _, group, card = chooser._targets[item.name]
        assert grid is group
        assert [c for c in cards if c.isVisible()] == [card]
        assert not page.horizontalScrollBar().maximum(), item
        companion = chooser._codes[grid]
        assert companion.code.text.toPlainText() == item.source(card).rstrip()
        assert chooser.signature.text.toPlainText() == item.signature
        if item.name == "pulse_glow":
            card.controls["duration"].setValue(1942)
            assert "duration=1942" in companion.code.text.toPlainText()
            companion.full.click()
            assert companion.code.text.toPlainText() == item.source(card, True).rstrip()
            companion.full.click()
            chooser.next.click()
            window.back()
            settle()
            assert chooser._current == item
    anchor = "clear_ripple.clear_ripple" if key == "anim_property" else "FlipCard.flip"
    window.locate(key, "api/" + anchor)
    settle()
    assert panel._selected.member.anchor == anchor
    if key == "anim_painted":
        assert chooser._current.name == "FlipCard"
    window.back()
    settle()
    chooser.all.click()
    settle()
    assert panel.owner.currentIndex() == 0
    assert grid.cols == 2 and grid.cards == cards and all(c.isVisible() for c in cards)
    if key == "anim_property":
        assert chooser._targets["pulse_glow"][2].opts["duration"] == 1942
    window.resize(1440, 860)
    settle()
    assert grid.cols == 3 and grid.cards == cards
    chooser._buttons[entries[0].name].click()
    settle()
    assert chooser._current == entries[0]
    print(f"[通过] {len(entries)} 个动效的分类、双语直达、单项参数和宽窄屏重排")


def check_native(window):
    entries = examples("basic_widgets")
    assert len(entries) == 33
    edit = window._sidebar._search
    window.navigate("basic_widgets")
    page = window._stack._current
    article = page.article
    for item in entries:
        edit.setText(item.name)
        QTest.keyClick(edit, Qt.Key_Return)
        settle()
        assert article.chooser._current == item, item
        assert sum(section.isVisible() for section in article._sections) == 1
        box = article.chooser._targets[item.name][0]
        assert box.section_heading.text() == item.label
        assert item.name in box.controls
        for name, controls in box.controls.items():
            assert all(widget.isVisible() == (name == item.name) for widget in controls)
        if item.name == "QDial":
            dial = box.controls["QDial"][0]
            QTest.keyClick(dial, Qt.Key_End)
        if item.name == "QProgressBar":
            assert box.controls[item.name][0].value() == box._value_input.value() == 100
            box._value_input.setValue(67)
        if item.name == "QLCDNumber":
            assert box.controls[item.name][0].intValue() == 67
        assert not article.sample.isVisible()
        assert article.jump("当前代码")
        code = article.chooser._codes[None].code.text.toPlainText()
        assert code == item.source(None)
        script = item.source(None, True)
        script = script.replace("app = QApplication([])", "app = QApplication.instance()")
        # 共享进程已经应用同一份主题，逐个执行脚本时避免对整棵手册重复换肤。
        assert script.count("ThemeManager.instance().apply(app)") == 1
        script = script.replace("ThemeManager.instance().apply(app)", "")
        script = script.replace("view.show()", "view.setAttribute(quiet)\nview.show()")
        ns = {"quiet": Qt.WA_ShowWithoutActivating}
        exec(compile(script.replace("app.exec()", ""), item.name, "exec"), ns)
        assert ns["control"].isVisible()
        delete(ns["view"])
    article.chooser.all.click()
    settle()
    assert len(article._sections) == 10 and all(section.isVisible() for section in article._sections)
    assert article.sample.isVisible()
    for group in article._sections:
        assert group.section_heading.text() == group.section_title
        assert all(w.isVisible() for controls in group.controls.values() for w in controls)
    assert dial.isVisible() and dial.value() == 67
    print("[通过] 33 个原生控件逐一检索、单独试用、运行独立脚本并恢复总览联动")


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        w = MainWindow()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        try:
            w.show()
            check_motion(w, "anim_property")
            check_motion(w, "anim_painted")
            check_native(w)
        finally:
            w.close()
            delete(w)
            settle()


if __name__ == "__main__":
    main()
