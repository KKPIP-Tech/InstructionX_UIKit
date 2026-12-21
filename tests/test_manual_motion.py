# -*- coding: utf-8 -*-
"""把每个动效的参数示例放进真实的 Qt 事件循环，验证播放中关闭和代码复制。"""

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

from InstructionX_UIKit.anim import ScrollReveal
from InstructionX_UIKit.theme import T, ThemeManager
from demo.pages.playground import ParamCard
from demo.manual import motion
from demo.pages import anim_property, anim_painted
from tests.perf.qt_window_check import checked_callbacks


def settle():
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_examples(module, count):
    key = module.__name__.split(".")[-1]
    cards = module._cards()
    entries = [entry for _, group in motion.SECTIONS[key] for entry in group]
    assert len(entries) == len(cards) == count
    assert len({name for name, _ in entries}) == count
    for i in range(0, count, 7):
        samples = []
        for card, (name, title) in zip(cards[i:i+7], entries[i:i+7]):
            assert card.title_text == name + " " + title
            purpose, signature, detail = motion.description(name)
            assert purpose and signature.startswith(name) and detail
            assert "**" not in detail and "示例::" not in detail
            code = motion.source(name, title, card.opts, runnable=True)
            assert "from demo" not in code
            compile(motion.source(name, title, card.opts), name, "exec")
            # 仅执行来自仓库固定默认值的测试样本，复用本进程应用。
            code = code.replace("app = QApplication([])", "app = QApplication.instance()")
            # 共享进程已经应用同一份主题，逐个执行脚本时避免对整棵手册重复换肤。
            assert code.count("ThemeManager.instance().apply(app)") == 1
            code = code.replace("ThemeManager.instance().apply(app)", "")
            code = code.replace("view.show()", "view.setAttribute(quiet)\nview.show()")
            code = code.replace("app.exec()", "")
            ns = {"quiet": Qt.WA_ShowWithoutActivating}
            exec(compile(code, name, "exec"), ns)
            view = ns["view"]
            assert view.isVisible()
            samples.append(ns)
            delete(card)
        QTest.qWait(400 if key == "anim_property" else 80)
        for ns in samples:
            if "play" in ns:
                assert hasattr(ns["view"], "handle"), ns["view"].windowTitle()
            delete(ns["view"])
        settle()
    print(f"[通过] {count} 项动效的标题、参数、完整脚本和播放中的窗口销毁")


def check_theme():
    page = anim_painted.create_page()
    page.setAttribute(Qt.WA_ShowWithoutActivating)
    page.resize(1100, 780)
    page.show()
    try:
        QTest.qWait(60)
        cards = page.findChildren(ParamCard)
        original = [card.demo for card in cards]
        assert len(original) == 24
        scroll = page.findChild(ScrollReveal).verticalScrollBar()
        scroll.setValue(scroll.maximum() // 2)
        offset = scroll.value()
        assert offset > 0
        labels = page.findChildren(anim_painted._Fill)
        assert labels
        for _ in range(2):
            ThemeManager.instance().toggle()
            settle()
            assert [card.demo for card in cards] == original
            assert all(T("color." + item._bg_key) in item.styleSheet() for item in labels)
            assert scroll.value() == offset
        print("[通过] 24 张动画卡换肤时保留控件和滚动位置，演示内容同步更新颜色")
    finally:
        page.close()
        delete(page)


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        check_examples(anim_property, 28)
        check_examples(anim_painted, 24)
        check_theme()


if __name__ == "__main__":
    main()
