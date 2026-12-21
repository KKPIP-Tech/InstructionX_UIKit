# -*- coding: utf-8 -*-
"""多行正文、输入法提交边界与 Qt 菜单交互。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QMimeData, QUrl, Qt
from PySide6.QtGui import QInputMethodEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components._motion import MotionMixin
from InstructionX_UIKit.components._composer_controls import DraftEdit, ModelButton


class Host(MotionMixin, QWidget):
    def __init__(self):
        super().__init__()
        self._init_motion()
        self.edit = DraftEdit(self)
        self.pick = ModelButton(self, self)
        layout = QVBoxLayout(self)
        layout.addWidget(self.edit)
        layout.addWidget(self.pick)

    def _advance(self, dt):
        return self.pick.advance(dt, False)


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    host = Host()
    host.setAttribute(Qt.WA_ShowWithoutActivating)
    edit, pick = host.edit, host.pick
    pick.set_options(["甲", "乙 & 丙"], "甲")
    host.show()
    QTest.qWait(40)
    sent, paths, selected = [], [], []
    edit.submit.connect(lambda: sent.append(edit.toPlainText()))
    edit.files.connect(paths.append)
    pick.changed.connect(selected.append)
    short = edit.preferred_height()
    edit.setPlainText("输入内容" * 80)
    app.processEvents()
    assert edit.preferred_height() > short
    edit.clear()
    QTest.keyClick(edit, Qt.Key_Return)
    assert edit.toPlainText() == "\n" and not sent
    app.sendEvent(edit, QInputMethodEvent("han", []))
    QTest.keyClick(edit, Qt.Key_Return, Qt.ControlModifier)
    assert not sent
    result = QInputMethodEvent()
    result.setCommitString("汉")
    app.sendEvent(edit, result)
    QTest.keyClick(edit, Qt.Key_Return, Qt.ControlModifier)
    assert sent == [edit.toPlainText()] and "汉" in sent[0]
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(Path(__file__).resolve()))])
    edit.insertFromMimeData(mime)
    assert len(paths) == 1 and Path(paths[0][0]).resolve() == Path(__file__).resolve()
    assert edit.toPlainText() == sent[0]
    pick.menu.actions()[1].trigger()
    assert selected == ["乙 & 丙"]
    pick.set_value(selected[0])
    wait_for_scene(lambda: pick._change.value == 1, "名称切换")
    assert pick.text() == "乙 & 丙"
    pick.set_options(["新选项"], "新选项")
    assert len(pick.menu.actions()) == 1
    delete(host)
    theme.toggle()
    app.processEvents()
    print("[通过] 换行、输入法、提交、粘贴路径、模型选择和销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
