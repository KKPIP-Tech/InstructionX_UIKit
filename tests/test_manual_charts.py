# -*- coding: utf-8 -*-
"""核对图表索引、逐图参数、总览恢复和可复制脚本。"""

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
from demo.pages.charts import ChartDemoCard
from tests.perf.qt_window_check import checked_callbacks


def settle():
    for _ in range(3):
        QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def check_charts(window):
    edit = window._sidebar._search
    window.resize(1080, 720)
    window.navigate("charts")
    settle()
    page = window._stack._current
    chooser = page.article.chooser
    assert not page.findChildren(ChartDemoCard)
    entries = examples("charts")
    window.navigate("group/advanced#examples/charts")
    settle()
    assert window._current == "group/advanced" and window._location == "examples/charts"
    assert window._outline._anchors[window._outline._line][0].startswith("图表示例")
    window.back()
    settle()
    assert window._stack._current is page
    assert len(entries) == 27
    saved = {}
    for entry in entries:
        for key in (entry.title, "charts." + entry.name):
            edit.setText(key)
            QTest.keyClick(edit, Qt.Key_Return)
            assert window._current == "charts" and chooser._current == entry, key
        settle()
        card = chooser.form.card
        assert page.findChildren(ChartDemoCard) == [card]
        assert card.isVisible() and chooser.directory.isVisible()
        assert not chooser.form_page.horizontalScrollBar().maximum()
        assert not page.horizontalScrollBar().maximum()
        code = chooser.form.source
        assert code.code.text.toPlainText() == entry.source(card)
        before = code.code.text.toPlainText()
        form = card.form
        first = next(iter(form.controls.values()))
        if hasattr(first, "setChecked"):
            first.setChecked(not first.isChecked())
        elif hasattr(first, "currentIndex"):
            first.setCurrentIndex((first.currentIndex() + 1) % first.count())
        else:
            first.setValue(first.minimum() if first.value() != first.minimum() else first.maximum())
        settle()
        assert before != code.code.text.toPlainText(), entry
        assert code.code.text.toPlainText() == entry.source(card)
        saved[entry.name] = dict(card.opts)
        script = entry.source(card, runnable=True)
        code.full.click()
        assert code.code.text.toPlainText() == script
        code.full.click()
        assert "from demo" not in script and "app.exec()" in script
        ns = {"quiet": Qt.WA_ShowWithoutActivating}
        script = script.replace("app = QApplication([])", "app = QApplication.instance()")
        # 共享进程已经应用同一份主题，逐个执行脚本时避免对整棵手册重复换肤。
        assert script.count("ThemeManager.instance().apply(app)") == 1
        script = script.replace("ThemeManager.instance().apply(app)", "")
        script = script.replace("chart.show()", "chart.setAttribute(quiet)\nchart.show()")
        exec(compile(script.replace("app.exec()", ""), entry.name, "exec"), ns)
        assert ns["option"] == card._build(dict(card.opts))
        preview = ns["chart"]
        assert preview.isVisible()
        delete(preview)
    for key in ("tree", "calendar", "timeline"):
        edit.setText(key)
        results = {item._page_key for item in window._sidebar._results}
        assert {"charts", key} <= results
    for entry in entries:
        window.navigate(entry.route)
        settle()
        assert chooser.form.card.opts == saved[entry.name], entry.name
        chooser.form.reset.click()
        assert chooser.form.card.opts != saved[entry.name], entry.name
    chooser.overview.click()
    settle()
    cards = chooser.compare.findChildren(ChartDemoCard)
    assert len(cards) == 27 and all(c.isVisible() for c in cards)
    assert not chooser.compare.horizontalScrollBar().maximum()
    chooser.back.click()
    settle()
    assert not any(c.isVisible() for c in cards)
    assert chooser.panel.isVisible()
    assert not page.horizontalScrollBar().maximum()
    print("[通过] 27 个图表用法的参数、脚本、中文检索、同名辨别和总览恢复")


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        window = MainWindow()
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        try:
            window.show()
            check_charts(window)
        finally:
            window.close()
            delete(window)
            settle()


if __name__ == "__main__":
    main()
