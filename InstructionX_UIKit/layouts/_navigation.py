# -*- coding: utf-8 -*-
"""窄布局的导航入口。展开时同步原按钮，选择时仍调用原按钮。"""

from ..components import DropdownButton


class CompactMenu(DropdownButton):

    def __init__(self, buttons, parent=None):
        super().__init__("菜单", parent=parent)
        self._buttons = list(buttons)
        for button in self._buttons:
            action = self.menu().addAction(button.text())
            action.triggered.connect(button.click)
        self.menu().aboutToShow.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        for action, button in zip(self.menu().actions(), self._buttons):
            action.setText(button.text())
            action.setIcon(button.icon())
            action.setEnabled(button.isEnabled())
            action.setCheckable(button.isCheckable())
            action.setChecked(button.isChecked())
