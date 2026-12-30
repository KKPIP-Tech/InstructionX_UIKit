# -*- coding: utf-8 -*-
"""在原图上切换读数和坐标显示，导出时只附加与初始示例不同的选项。"""

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from InstructionX_UIKit.components import CheckBox
from InstructionX_UIKit.theme import T


def _fields(player):
    """每个选项对应已配置的图表能力。联动图对两个视口应用相同设置。"""
    yield "悬停提示", "tooltip", "show"
    if player.entry.spatial:
        yield "坐标框", "grid3D", "show"
        yield "刻度", "grid3D", "showTicks"
    elif player.entry.mode == "linked":
        yield "坐标轴与网格", "grid", "show"
    elif player.entry.mode == "2d":
        config = player.config
        if config.get("tooltip", {}).get("trigger") == "axis" and len(config["series"]) > 1:
            yield "同轴对比", "tooltip", "trigger"
        if config.get("legend", {}).get("show"):
            yield "图例", "legend", "show"
        if "xAxis" in config and config.get("grid", {}).get("show", True):
            yield "坐标轴与网格", "grid", "show"


class Display(QWidget):
    """控件复用且数量固定。所有开关均只调用公共 update_option 接口。"""

    changed = Signal(dict)

    def __init__(self, parent):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(T("space.4"))
        self.boxes = []
        self.fields = {}
        for _ in range(4):
            box = CheckBox(parent=self, size="sm")
            box.toggled.connect(self._toggle)
            row.addWidget(box)
            self.boxes.append(box)
        row.addStretch()

    def bind(self, player):
        self.fields.clear()
        for box, (text, section, field) in zip(self.boxes, _fields(player)):
            self.fields[box] = section, field
            box.setText(text)
            box.setToolTip(section+"."+field)
            with QSignalBlocker(box):
                box.setChecked(True)
            box.show()
        for box in self.boxes[len(self.fields):]:
            box.hide()
        self._sync()

    def _sync(self):
        active = {section: box.isChecked() for box, (section, field) in self.fields.items()
                  if field == "show"}
        for box, (section, field) in self.fields.items():
            box.setEnabled(field == "show" or active[section])

    def _option(self, box):
        section, field = self.fields[box]
        checked = box.isChecked()
        value = ("axis" if checked else "item") if field == "trigger" else checked
        return section, field, value

    def _toggle(self):
        self._sync()
        section, field, value = self._option(self.sender())
        self.changed.emit({section: {field: value}})

    def restore(self, patch):
        """还原同一示例的显示开关，由调用方统一提交图表配置。"""
        for box, (section, field) in self.fields.items():
            default = "axis" if field == "trigger" else True
            with QSignalBlocker(box):
                box.setChecked(patch.get(section, {}).get(field, default) == default)
        self._sync()

    def patch(self):
        result = {}
        for box in self.fields:
            if not box.isChecked():
                section, field, value = self._option(box)
                result.setdefault(section, {})[field] = value
        return result
