# -*- coding: utf-8 -*-
"""仪表分类页的实时预览。只运行所选场景，停留位置和暂停状态各自保留。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.components import SegmentedControl
from InstructionX_UIKit.theme import T, set_property

from ..manual.examples import lessons
from ..manual.primitives import Link, column
from ..pages.common import flow_row
from .catalog import _ENTRIES
from .live import LiveBar
from .motion import simulation


class _Strip(QWidget):
    """三个单表读取同一时刻的数据，窄栏只展示中间的主表。"""

    requested = Signal(str)

    def __init__(self, parent, codes):
        super().__init__(parent)
        set_property(self, "role", "plain")
        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(T("layout.gutter"))
        self.slots = []
        self.drivers = []
        self._wide = None
        self._required = 2*body.spacing()
        for code in codes:
            key, name, title, _ = _ENTRIES[code]
            slot = QWidget(self)
            set_property(slot, "role", "plain")
            stack = column(slot, "space.1")
            view = lessons()[key].build()
            view.setParent(slot)
            if hasattr(view, "set_reduced_motion"):
                view.set_reduced_motion(True)
            self._required += view.minimumSizeHint().width()
            stack.addWidget(view, 1)
            link = Link(title, key, slot, after="nav-arrow-right", scale="md")
            link.requested.connect(self.requested)
            stack.addWidget(link, 0, Qt.AlignHCenter)
            body.addWidget(slot, 1)
            self.slots.append(slot)
            self.drivers.append((simulation(code, view.data())[0], view))
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setMinimumWidth(self.slots[1].minimumSizeHint().width())
        self._arrange()

    def _arrange(self):
        wide = self.width() >= self._required
        if wide != self._wide:
            self._wide = wide
            for i in (0, 2):
                self.slots[i].setVisible(wide)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def publish(self, seconds):
        for build, view in self.drivers:
            view.set_data(build(seconds))


class Showcase(QWidget):
    """展示同步读数、动态回波与连续声呐，可直接跳至对应条目的详细用法。"""

    requested = Signal(str)
    _groups = (
        ("飞行", "B02", ("A01", "A02", "A05")),
        ("航行", "B03", ("M02", "M01", "M05")),
        ("雷达", "R02", ()),
        ("声呐", "R22", ()),
    )

    def __init__(self, parent):
        super().__init__(parent)
        set_property(self, "role", "plain")
        self._views = {}
        self._current = None
        self._body = column(self, "space.3")
        self.tabs = SegmentedControl([item[0] for item in self._groups], current=0, parent=self)
        self.tabs.setAccessibleName("选择仪表实时示例")
        self.open = Link("", parent=self, after="nav-arrow-right", scale="md")
        self.open.requested.connect(self.requested)
        self._body.addWidget(flow_row(self.tabs, self.open))
        self.tabs.currentChanged.connect(self.select)
        self.select(0)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def select(self, index):
        if index == self._current:
            return
        if self._current is not None:
            self._views[self._current].hide()
        self._current = index
        _, code, dials = self._groups[index]
        key, _, title, _ = _ENTRIES[code]
        self.open.setText("查看"+title)
        self.open.setAccessibleName(self.open.text())
        self.open.target = key
        self.open.updateGeometry()
        if index not in self._views:
            frame = QWidget(self)
            set_property(frame, "role", "plain")
            body = column(frame, "space.2")
            if dials:
                strip = _Strip(frame, dials)
                strip.requested.connect(self.requested)
                strip.setFixedHeight(276)
                body.addWidget(strip)
                frame.live = LiveBar(frame, strip, lambda t: t, 16, strip.publish)
                body.addWidget(frame.live)
            else:
                from .preview import window
                view = lessons()[key].build()
                view.setFixedHeight(282)
                preview = window(key, view, parent=frame)
                frame.live = preview.findChild(LiveBar)
                body.addWidget(preview)
            self._views[index] = frame
            self._body.addWidget(frame)
        self._views[index].show()
        self._fit()

    def _fit(self):
        height = self._body.heightForWidth(self.width())
        if height > 0 and self.minimumHeight() != height:
            self.setMinimumHeight(height)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()
