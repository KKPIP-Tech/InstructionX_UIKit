# -*- coding: utf-8 -*-
"""在主 Demo 页面检查样本生成、局部修改、播放与切页生命周期。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QElapsedTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from demo.main_window import MainWindow
from demo.pages import USAGE
from demo.pages.line_primitive import LinePrimitiveExample
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def wait_for(predicate):
    elapsed = QElapsedTimer()
    elapsed.start()
    while not predicate() and elapsed.elapsed() < 7000:
        QTest.qWait(15)
    assert predicate()


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.resize(1280, 820)
    window.show()
    app.processEvents()
    handle = window.winId()
    assert "update_data" in USAGE["line_primitive"]
    assert "line_primitive" not in window._page_cache
    window.navigate("line_primitive")
    page = window._page_cache["line_primitive"]
    example = page.findChild(LinePrimitiveExample)
    view = example.view
    wait_for(lambda: view.render_stats()["sampled_count"] > 0)
    assert window.winId() == handle
    assert view.render_stats()["source_count"] == 50_000
    assert not example.position.isEnabled()
    current = view._values.copy()
    example.pulse.click()
    assert view._values[25_000] == 1.42
    assert (current != view._values).sum() == 1
    example.pulse.click()
    assert (current == view._values).all()
    example.play.click()
    wait_for(lambda: example.position.value() > 0)
    assert example.span.current() == 1
    window.navigate("tokens")
    app.processEvents()
    assert not example._ticker.isActive() and not example._readout.isActive()
    window.navigate("line_primitive")
    wait_for(example._ticker.isActive)
    window.showMinimized()
    wait_for(lambda: not example._ticker.isActive())
    window.showNormal()
    wait_for(example._ticker.isActive)
    example.reset.click()
    assert not example._ticker.isActive()
    assert view.render_stats()["visible_range"] == (0, 50_000)
    print("[通过] 主导航按需创建，局部写入还原，切页与最小化暂停")
    example.sizes.set_current(2)
    assert example._loader.isActive()
    window.navigate("tokens")
    app.processEvents()
    assert not example._loader.isActive()
    window.navigate("line_primitive")
    for i in (1, 2, 0):
        example.sizes.set_current(i)
        wait_for(lambda: example._pending is None)
        stats = view.render_stats()
        count = example.COUNTS[i]
        assert stats["source_count"] == count
        assert view._values[count * 3 // 10] == 1.56
        assert view._values[count * 7 // 10] == -1.56
        example.span.set_current(2)
        example.position.setValue(example.position.maximum())
        assert view.render_stats()["visible_range"] == (count - count // 10, count)
        example.reset.click()
    print("[通过] 中止旧数据生成，三种样本数量、端点区间与短脉冲保真")
    window.close()
    delete(window)


if __name__ == "__main__":
    with checked_callbacks():
        main()
