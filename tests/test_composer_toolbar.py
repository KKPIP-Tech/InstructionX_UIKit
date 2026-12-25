# -*- coding: utf-8 -*-
"""附件工具栏控件替换、原生信号、生命周期和窄栏换行。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit.components import AttachmentComposer, Button, CheckBox, ComboBox, SegmentedControl
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def main():
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    host = QWidget()
    host.setAttribute(Qt.WA_ShowWithoutActivating)
    w = AttachmentComposer(text="正文", modes=["问答", "编辑"], models=["甲", "乙"],
                           show_assist=True, parent=host)
    QVBoxLayout(host).addWidget(w)
    host.resize(880, 360)
    host.show()
    QTest.qWait(40)
    defaults = {s: w.tool_widget(s) for s in ("add", "mode", "model", "assist", "submit")}
    buttons = dict(add=Button("添加附件", parent=w), mode=ComboBox(parent=w),
                   model=SegmentedControl(parent=w), assist=CheckBox("辅助", parent=w),
                   submit=Button("发送", parent=w))
    for slot, button in buttons.items():
        assert w.set_tool_widget(slot, button) is None
        assert w.tool_widget(slot) is button and defaults[slot].isHidden()
    added, sent, mode, model = [], [], [], []
    w.add_requested.connect(lambda: added.append(True))
    w.submitted.connect(sent.append)
    w.mode_changed.connect(mode.append)
    w.model_changed.connect(model.append)
    buttons["add"].click()
    buttons["assist"].click()
    buttons["mode"].setCurrentIndex(1)
    buttons["model"].set_current(1)
    buttons["submit"].click()
    assert added == [True] and sent == [w.draft()] and sent[0].assist
    assert mode == ["编辑"] and model == ["乙"]
    assert (sent[0].mode, sent[0].model) == ("编辑", "乙")
    w.set_assist(False)
    w.set_modes(["问答", "翻译"], "翻译")
    w.set_models(["通用模型", "长文分析", "快速校对"], "长文分析")
    assert not buttons["assist"].isChecked()
    assert buttons["mode"].currentText() == "翻译" and buttons["model"].current_text() == "长文分析"
    w.set_model("快速校对")
    w.set_mode("问答")
    assert buttons["model"].current() == 2 and buttons["mode"].currentIndex() == 0
    assert mode == ["编辑", "翻译", "问答"] and model == ["乙", "长文分析", "快速校对"]
    for busy in (True, False):
        w.set_submitting(busy)
        assert buttons["submit"].isEnabled() != busy
    for invalid in (host, w, defaults["model"], w.editor(), buttons["submit"]):
        try:
            w.set_tool_widget("add", invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("不允许复用内部控件、祖先及已安装的工具")
        assert w.tool_widget("add") is buttons["add"]
    print("[通过] 控件替换、自动绑定、草稿一致和无效输入")
    density = DensityManager(w)
    for name in ("compact", "standard", "touch"):
        density.apply(name)
        theme.toggle()
        for width in (880, 388, 332, 880):
            host.resize(width, 400)
            QTest.qWait(45)
            assert len(w._lines) == 1 if width == 880 else len(w._lines) > 1
            tools = list(buttons.values())
            for i, tool in enumerate(tools):
                assert tool.isVisible() and w._panel.rect().contains(tool.geometry())
                assert all(not tool.geometry().intersects(other.geometry()) for other in tools[i + 1:])
    print("[通过] 窄窗口换行和三档密度")
    for slot, button in buttons.items():
        w.set_tool_visible(slot, False)
        assert button.isHidden()
        prior = w.set_tool_widget(slot, None)
        assert prior is button and prior.isHidden() and prior.parentWidget() is None
        w.set_tool_visible(slot, True)
        assert w.tool_widget(slot) is defaults[slot]
    buttons["submit"].click()
    buttons["add"].click()
    buttons["mode"].setCurrentIndex(1)
    assert w.mode() == "问答" and len(sent) == len(added) == 1
    custom = ComboBox(["自定义一", "自定义二"], parent=w)
    w.set_tool_widget("mode", custom, bind=False)
    custom.setCurrentIndex(1)
    w.set_modes(["处理", "审阅"])
    assert custom.currentText() == "自定义二" and w.mode() == "处理"
    tip = QLabel("由宿主定义", parent=w)
    w.set_tool_widget("add", tip)
    delete(tip)
    app.processEvents()
    assert w.tool_widget("add") is defaults["add"] and defaults["add"].isVisible()
    w.set_tool_widget("model", Button("选择", parent=w))
    delete(host)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    theme.toggle()
    app.processEvents()
    print("[通过] 恢复默认、解除信号、宿主自定义及销毁清理")


if __name__ == "__main__":
    with checked_callbacks():
        main()
