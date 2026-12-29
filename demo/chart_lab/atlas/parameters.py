# -*- coding: utf-8 -*-
"""把原有 27 份参数表单逐项装入右栏，图表和 Python 代码共用当前配置。"""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QBoxLayout, QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.components import SegmentedControl
from InstructionX_UIKit.theme import T
from ...manual.focus import _ExampleCode
from ...manual.primitives import Link, column, label
from ...pages.charts import ChartDemoCard
from ...manual.chart_examples import definitions


class Parameters(QWidget):
    """只保留一张活动卡。切换时保存小型参数值，不缓存图表或渲染资源。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.card = None
        self.options = {}
        self.definitions = {name: record for _, name, record in definitions()}
        body = column(self, "layout.gutter")
        header = QHBoxLayout()
        self.title = label(self, "", "title.lg", "semibold")
        header.addWidget(self.title, 1)
        self.tab = SegmentedControl(["调参", "代码"], parent=self)
        self.tab.setAccessibleName("当前图表的示例内容")
        self.tab.currentChanged.connect(self._fit)
        header.addWidget(self.tab)
        self.reset = Link("重置参数", parent=self, scale="md")
        self.reset.clicked.connect(self._reset)
        header.addWidget(self.reset)
        body.addLayout(header)
        self.split = QBoxLayout(QBoxLayout.TopToBottom)
        self.split.setSpacing(T("layout.gutter"))
        body.addLayout(self.split)
        self.source = _ExampleCode(self)
        self.split.addWidget(self.source, 1, Qt.AlignTop)
        self.detail = label(self, "", "lg", role="secondary", wrap=True)
        body.addWidget(self.detail)
        body.addStretch()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def _reset(self):
        self.card.form.reset()

    def select(self, entry):
        if self.source.entry == entry:
            return
        if self.card is not None:
            self.options[self.source.entry.name] = self.card.form.values()
            self.source.bind(None, None)
            self.split.removeWidget(self.card)
            self.card.hide()
            self.card.deleteLater()
        title, build, specs, hint = self.definitions[entry.name]
        self.title.setText(entry.title)
        self.card = ChartDemoCard(title, build, specs, hint=hint, auto_apply=False, parent=self)
        saved = self.options.get(entry.name, {})
        # 各字段仍通过回调写入 opts，等所有值就绪后只重建一次图表。
        with QSignalBlocker(self.card.form):
            for key, value in saved.items():
                control = self.card.controls[key]
                if hasattr(control, "setChecked"):
                    control.setChecked(value)
                elif hasattr(control, "currentData"):
                    control.setCurrentIndex(control.findData(value))
                else:
                    control.setValue(value)
        self.card.apply()
        self.split.insertWidget(0, self.card, 1, Qt.AlignTop)
        self.source.bind(entry, self.card)
        self.detail.setText(entry.detail)
        self.tab.set_current(0, animate=False, emit=False)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.card:
            self._fit()

    def _fit(self):
        wide = self.width() >= T("breakpoint.md")
        self.tab.setVisible(not wide)
        self.card.setVisible(wide or self.tab.current() == 0)
        self.source.setVisible(wide or self.tab.current() == 1)
        self.split.setDirection(QBoxLayout.LeftToRight if wide else QBoxLayout.TopToBottom)
        size = T("breakpoint.sm")//2
        self.card.chart.setMinimumWidth(size)
        extra = T("space.16") if self.width() >= T("breakpoint.lg") else 0
        self.card.chart.setFixedHeight(size + extra)
