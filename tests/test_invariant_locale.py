# -*- coding: utf-8 -*-
"""在嵌套的两个宿主之间重新挂载，按操作顺序核对语言、读屏和宿主状态。"""

from itertools import permutations
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QAccessible
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translation_catalog
from InstructionX_UIKit.components import Attachment, AttachmentComposer, Empty, HoldToButton
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)



class LanguageScopes(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.theme = ThemeManager.instance()
        self.addCleanup(self.theme.set_mode, self.theme.mode)
        self.outer = QWidget()
        self.addCleanup(dispose, self.outer)
        self.left, self.right = QWidget(self.outer), QWidget(self.outer)
        set_language("zh", root=self.outer)
        set_language("en", root=self.right)
        self.container = QWidget(self.left)
        self.confirm = HoldToButton(parent=self.container)
        self.pinned = HoldToButton(text="归档选项", parent=self.container)
        self.blank = Empty("", parent=self.container)
        self.neighbor = Empty(parent=self.right)
        self.inherited = Empty(parent=self.container)
        self.composer = c = AttachmentComposer(
            [Attachment("item", "扩展字.txt")], text="甲\U00020000乙", models=("甲", "乙"),
            modes=("编辑", "审阅"), parent=self.container)
        c.set_mode("审阅")
        c.set_model("乙")
        self.before = c.draft()
        self.spies = [QSignalSpy(signal) for signal in (
            c.submitted, c.attachments_changed, c.model_changed, c.mode_changed, c.text_changed,
            self.confirm.confirmed, self.confirm.canceled,
        )]
        self.names = {lang: translation_catalog(lang) for lang in ("zh", "en")}

    def check(self, right, specific, override):
        APP.processEvents()
        texts = self.names["en" if right else "zh"]
        self.assertEqual(self.inherited.description(), texts["empty.description"])
        self.assertEqual(self.neighbor.description(), self.names["en"]["empty.description"])
        self.assertEqual(self.blank.description(), "")
        self.assertEqual(self.pinned.text(), "归档选项")
        label = "档案确认" if right and override else texts["hold.text"]
        self.assertEqual(self.confirm.text(), label)
        self.assertEqual(self.confirm.accessibleName(), label)
        info = QAccessible.queryAccessibleInterface(self.confirm.button())
        self.assertEqual(info.text(QAccessible.Name), label)
        name = "局部输入" if specific else "外层输入" if right and override else texts["composer.editor"]
        self.assertEqual(self.composer.editor().accessibleName(), name)
        self.assertEqual(self.composer.tool_widget("submit").toolTip(), texts["composer.submit_tip"])
        self.assertEqual(self.composer.draft(), self.before)
        self.assertEqual([spy.count() for spy in self.spies], [0] * len(self.spies))

    def test_reparent_and_overrides_commute(self):
        """穷举先重挂还是先覆盖，逐步校验；反向撤去各层配置应回到原状态。"""
        for path in permutations(("挂载", "宿主覆盖", "局部覆盖")):
            with self.subTest(path=path):
                changes = set()
                for applying, steps in ((True, path), (False, reversed(path))):
                    for event in steps:
                        if applying:
                            changes.add(event)
                        else:
                            changes.remove(event)
                        if event == "挂载":
                            self.container.setParent(self.right if applying else self.left)
                        elif event == "宿主覆盖":
                            texts = {"composer.editor": "外层输入", "hold.text": "档案确认"}
                            set_translations(texts if applying else None, root=self.right)
                        else:
                            texts = {"composer.editor": "局部输入"}
                            set_translations(texts if applying else None, root=self.composer)
                        self.check("挂载" in changes, "局部覆盖" in changes, "宿主覆盖" in changes)

    def test_invalid_update_is_atomic_in_both_themes(self):
        self.container.setParent(self.right)
        overrides = {"composer.editor": "外层输入", "hold.text": "档案确认"}
        set_translations(overrides, root=self.right)
        overrides.clear()
        for mode in ("dark", "light"):
            self.theme.set_mode(mode)
            self.check(True, False, True)
            for template in ("{missing}", "{seconds!r}", "{seconds:012d}", "{"):
                with self.subTest(mode=mode, template=template):
                    with self.assertRaises(ValueError):
                        set_translations({"hold.text": "无效变化", "hold.instructions": template},
                                         root=self.right)
                    self.check(True, False, True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
