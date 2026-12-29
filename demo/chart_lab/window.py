# -*- coding: utf-8 -*-
"""图表应用场景的独立窗口。每次只创建一个工作台。"""

from importlib import import_module
from inspect import getsource

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from InstructionX_UIKit.components import Button, ComboBox
from InstructionX_UIKit.theme import T, ThemeManager
from ..manual.primitives import Paper, Rule, label


SCENES = {
    "monitor": ("监控", "实时监控", "对照延迟曲线和参考区间，点选分布柱回到对应的采样时段。"),
    "engineering": ("工程", "工程测量与频谱", "在波形上移动游标，查看同一时刻的频谱切片。"),
    "business": ("经营", "经营与项目排程", "对照期初余额、项目达成率和计划工期，选择任务读取完整区间。"),
    "finance": ("行情", "量价与交易时段", "滚轮缩放价格和成交量，查看同一交易时段的开收盘价与成交量。"),
    "science": ("科学", "空间响应与剖面", "旋转三维曲面，拖动剖线，沿实际距离读取场值。"),
}


def create_session(key, parent):
    if key not in SCENES:
        raise KeyError(key)
    return getattr(import_module("." + key, __package__), key.title())(parent)


def script(key, rate=60, *, settings=None):
    """合并当前场景的独立类与基础宿主，复制结果仅依赖已安装的 UIKit。"""
    if key not in SCENES:
        raise KeyError(key)
    from . import sessions, cadence
    if rate not in (30, 60):
        raise ValueError("更新频率应为 30 或 60 Hz")
    base = "\n".join(s for s in getsource(sessions).splitlines() if not s.startswith("from .cadence "))
    scene = getsource(import_module("." + key, __package__))
    scene = "\n".join(line for line in scene.splitlines() if not line.startswith("from .sessions "))
    return getsource(cadence).rstrip()+"\n\n"+base.rstrip()+"\n\n"+scene+"\n\n"+f"""if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication
    from InstructionX_UIKit.theme import ThemeManager
    app = QApplication([])
    ThemeManager.instance().apply(app)
    view = {key.title()}()
    view.rate.setCurrentIndex({int(rate==30)})
    view.restore_settings({settings or {}!r})
    view.resize(1200, 740)
    view.show()
    app.exec()
"""


class LabWindow(Paper):
    def __init__(self, key="monitor", parent=None, *, embedded=False):
        super().__init__(parent, Qt.Widget if embedded else Qt.Window)
        self.embedded = embedded
        if not embedded:
            self.setAttribute(Qt.WA_DeleteOnClose)
            self.setWindowTitle("图表应用场景 · InstructionX UIKit")
            self.resize(1240, 786)
        self.current = self.key = None
        self.body = QVBoxLayout(self)
        pad = 0 if embedded else T("layout.page.pad")
        self.body.setContentsMargins(pad, pad, pad, pad)
        self.body.setSpacing(T("layout.gutter"))
        header = QHBoxLayout()
        header.setSpacing(T("layout.card.gap"))
        self.title = label(self, "应用场景", "title.lg" if embedded else "title.sm", "semibold")
        header.addWidget(self.title)
        self.selector = ComboBox([entry[1] for entry in SCENES.values()], parent=self)
        self.selector.setAccessibleName("选择图表工作台")
        header.addWidget(self.selector)
        header.addStretch(1)
        self.copy = Button("复制完整脚本", parent=self)
        self.copy.clicked.connect(self._copy)
        header.addWidget(self.copy)
        theme = Button("切换主题", parent=self)
        theme.clicked.connect(self._toggle_theme)
        header.addWidget(theme)
        if embedded:
            self.selector.hide()
            theme.hide()
        self.body.addLayout(header)
        self.body.addWidget(Rule(self))
        self.guide = label(self, "", "lg", role="secondary", wrap=True)
        self.body.addWidget(self.guide)
        self.selector.currentIndexChanged.connect(self._change)
        self.select(key)

    def select(self, key):
        self.selector.setCurrentIndex(tuple(SCENES).index(key))
        if key != self.key:
            self._change(self.selector.currentIndex())

    def _change(self, index):
        key = tuple(SCENES)[index]
        if key == self.key:
            return
        view = create_session(key, self)
        if self.current is not None:
            old = self.current
            view.rate.setCurrentIndex(old.rate.currentIndex())
            self.body.removeWidget(old)
            old.hide()
            old.deleteLater()
        self.key = key
        self.current = view
        if self.embedded:
            self.title.setText(SCENES[key][1])
        self.guide.setText(SCENES[key][2])
        self.copy.setText("复制完整脚本")
        self.body.addWidget(view, 1)
        view.show()

    def _copy(self):
        QApplication.clipboard().setText(script(self.key, self.current.clock.rate, settings=self.current.settings()))
        self.copy.setText("已复制脚本")

    def _toggle_theme(self):
        ThemeManager.instance().toggle()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and getattr(self, "current", None):
            if self.isMinimized():
                self.current.on_ui_deactivated()
            else:
                self.current.on_ui_activated()

    def closeEvent(self, event):
        if self.current:
            self.current.on_ui_deactivated()
        super().closeEvent(event)


class Launchers(QWidget):
    """图表手册中的入口。保留旧卡片 ID、顺序和选项表单。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.lab = self.atlas = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(T("layout.card.gap"))
        self.select = ComboBox([entry[1] for entry in SCENES.values()], parent=self)
        self.select.setAccessibleName("应用场景")
        row.addWidget(self.select, 1)
        self.open = Button("打开工作台", variant="primary", parent=self)
        self.open.clicked.connect(self.launch)
        row.addWidget(self.open)
        self.browse = Button("打开图鉴", parent=self)
        self.browse.clicked.connect(self.open_atlas)
        row.addWidget(self.browse)

    def open_atlas(self):
        self.show_entry()

    def show_entry(self,key=None, *, preview=None):
        from .atlas.window import AtlasWindow
        if self.atlas is None:
            self.atlas = AtlasWindow(key or "rangeArea",self)
            self.atlas.destroyed.connect(self._atlas_released)
        elif key:
            self.atlas.select(key)
        if preview is not None:
            self.atlas.copy_preview(preview)
        self.atlas.showNormal()
        self.atlas.raise_()
        self.atlas.activateWindow()

    def _atlas_released(self):
        self.atlas = None

    def launch(self, *, preview=None):
        key = tuple(SCENES)[self.select.currentIndex()]
        if self.lab is None:
            self.lab = LabWindow(key, self)
            self.lab.destroyed.connect(self._released)
        else:
            self.lab.select(key)
        if preview is not None:
            self.lab.current.rate.setCurrentIndex(preview.rate.currentIndex())
            self.lab.current.restore_settings(preview.settings())
        self.lab.showNormal()
        self.lab.raise_()
        self.lab.activateWindow()

    def _released(self):
        self.lab = None
