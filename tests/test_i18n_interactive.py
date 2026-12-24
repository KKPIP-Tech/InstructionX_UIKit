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
from InstructionX_UIKit.components import DotFlow
from InstructionX_UIKit.components import Attachment, AttachmentComposer, Button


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


def check_composer():
    host = QWidget()
    composer = AttachmentComposer(items=[Attachment("a", "计划.txt")], text="草稿",
                                  modes=["问答", "编辑"], models=["模型1", "模型2"], parent=host)
    draft = composer.draft()
    set_language("en", root=host)
    assert composer.tool_widget("add").accessibleName() == "Add attachment"
    assert composer.editor().accessibleName() == "Message body"
    assert composer._row.accessibleDescription().startswith("计划.txt. Use Left")
    assert composer._model.accessibleName() == "Select model: 模型1"
    assert composer._mode.accessibleName() == composer._mode_list.accessibleName() == "Editing mode"
    custom = Button("上传", parent=composer)
    custom.setToolTip("我的操作")
    composer.set_tool_widget("add", custom)
    set_translations({"composer.add": "选择", "composer.model_name": "Model: {name}"}, root=composer)
    assert composer.draft() == draft and composer._model.accessibleName() == "Model: 模型1"
    composer.set_model("模型2")
    set_language("zh", root=host)
    assert composer._model.accessibleName() == "Model: 模型2"
    assert custom.text() == "上传" and custom.toolTip() == "我的操作"
    composer.set_tool_widget("add", None)
    assert composer.tool_widget("add").toolTip() == "选择"
    delete(host)
    print("[通过] 附件名称、草稿、模型和模式不被替换，工具栏自定义控件保持原样")


def check_dot_flow():
    steps = [f"步骤{i}" for i in range(7)]
    flow = DotFlow(steps, reduced_motion=True)
    flow.resize(420, 450)
    flow.set_step(5, progress=0.52, elapsed=1.5, message="运行中", timestamp="03:00")
    flow.set_paused(True)
    events = []
    flow.status_changed.connect(events.append)
    flow.progress_changed.connect(events.append)
    set_language("en_US", root=flow)
    assert flow._fold.text() == "Show earlier steps (2)"
    assert flow._fold.accessibleName() == flow._fold.text()
    flow.set_history_expanded(True)
    set_translations({"dot_flow.collapse": "Last {count}", "dot_flow.elapsed": "{seconds} sec"}, root=flow)
    assert flow._fold.text() == "Last 3" and flow._display_seconds == "1 sec"
    assert flow.progress() == 0.52 and flow.is_paused() and not events
    flow.set_presentation("timeline")
    assert not flow.grab().isNull() and flow._track.accessibleName() == "Step timeline"
    flow.fail("来自业务")
    assert flow.accessibleName() == "步骤5, failed" and flow.log()[1] == "来自业务"
    flow.set_step(6)
    flow.finish(total=9.5)
    set_translations({"dot_flow.done": "OK", "dot_flow.duration": "{seconds:.1f} sec"}, root=flow)
    assert flow.accessibleName() == "OK" and flow._display_seconds == "9.5 sec"
    assert flow.current_step() == 6 and flow.history_expanded()
    delete(flow)
    print("[通过] 步骤历史、暂停、耗时与完成状态保持，业务日志不变")


def main():
    check_dot_flow()
    check_composer()
    check_hold_and_budget()


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
