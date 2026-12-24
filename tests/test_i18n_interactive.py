# -*- coding: utf-8 -*-
"""切换界面语言时保留长按阶段与各行预算。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from InstructionX_UIKit.components import BudgetSliderGroup, BudgetSpec, HoldToButton


def check_hold_and_budget():
    host = QWidget()
    button = HoldToButton(parent=host, duration=2500)
    budget = BudgetSliderGroup(specs=[BudgetSpec("带宽", value=15, tooltip="用于测试")],
                               cap=30, parent=host)
    host.setAttribute(Qt.WA_DontShowOnScreen)
    host.show()
    QApplication.processEvents()
    events = []
    budget.valuesChanged.connect(events.append)
    button.confirmed.connect(lambda: events.append("完成"))
    button.canceled.connect(lambda: events.append("取消"))
    button._button._begin("mouse")
    button._button._set_progress(0.2)
    set_language("en", root=host)
    assert button.text() == button.accessibleName() == "Hold to confirm"
    assert button.phase() == "holding" and button.progress() == 0.2
    assert button.display_text() == "Keep holding for 2.0s" and button.done_text() == "Confirmed"
    assert "2.5s" in button._button.accessibleDescription()
    assert budget.summary.sub_label.text() == "Items: 1 · Total limit: 30"
    assert budget._rows[0].toolTip().endswith("Can add 15\n用于测试")
    set_translations({"hold.holding": "{percent}%", "budget.more": "Extra: {room}"}, root=host)
    assert button.display_text() == "20%" and not events
    assert "Extra: 15" in budget._rows[0].toolTip() and budget.values() == [15]
    button.set_text("按住确认", "完成", holding_text="再按 {seconds}")
    set_language(None, root=host)
    set_language("de_DE", root=host)
    assert button.text() == "按住确认" and button.done_text() == "完成"
    assert button.holding_text() == "再按 {seconds}"
    delete(host)
    print("[通过] 按住期间切换倒计时、百分比和提示不触发动作，不重算预算")


def main():
    check_hold_and_budget()


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
