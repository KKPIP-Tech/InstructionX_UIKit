# -*- coding: utf-8 -*-
"""按选择加载图表、参数示例、联动工作台和性能演示。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QStackedWidget, QWidget

from InstructionX_UIKit.theme import T, set_property
from ...manual.primitives import Link, column, label
from ...manual.showcase import examples
from ..window import Launchers, SCENES
from .browse import BY_TOPIC, OWNER, matching_field
from .catalog import BY_KEY


def _scroll(parent, widget):
    page = QScrollArea(parent)
    page.setWidgetResizable(True)
    page.setFrameShape(QFrame.NoFrame)
    page.setFocusPolicy(Qt.NoFocus)
    set_property(page.viewport(), "role", "plain")
    page.setWidget(widget)
    return page


class Reader(QWidget):
    requested = Signal(str)

    def __init__(self, directory, parent):
        super().__init__(parent)
        self.directory = directory
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.panel = self.form = self.lab = self.massive = self.wall = self.compare = None
        self.launcher = Launchers(self)
        self.launcher.hide()
        self.entries = {e.name: e for e in examples("charts")}
        self._current = None
        body = column(self, "space.2")
        row = QHBoxLayout()
        row.setSpacing(T("layout.inline.gap"))
        self.group = label(self, "", "md", "medium", "secondary")
        self.group.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.previous = Link("", parent=self, symbol="nav-arrow-left")
        self.next = Link("", parent=self, symbol="nav-arrow-right")
        self.position = label(self, "", "md", role="secondary")
        self.parameters = Link("参数示例", parent=self, symbol="settings", scale="md")
        self.overview = Link("同屏对照", "example/all", self, symbol="view-grid", scale="md")
        self.overview.setToolTip("并排查看全部 27 个参数示例")
        self.back = Link("返回图表", parent=self, symbol="arrow-left", scale="md")
        self.expand = Link("独立窗口", parent=self, symbol="open-new-window", scale="md")
        self.expand.clicked.connect(self._expand)
        for button in (self.previous, self.next, self.parameters, self.overview, self.back):
            button.requested.connect(self.requested)
        row.addWidget(self.group, 1)
        for control in (self.previous, self.position, self.next, self.parameters, self.overview, self.back, self.expand):
            row.addWidget(control)
        body.addLayout(row)
        self.pages = QStackedWidget(self)
        self.pages.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        body.addWidget(self.pages, 1)
        directory.filtered.connect(self._refresh_steps)

    def _expand(self):
        if self.directory.mode == "scene":
            self.launcher.select.setCurrentIndex(tuple(SCENES).index(self.lab.key))
            self.launcher.launch(preview=self.lab.current)
        else:
            self.launcher.show_entry(self.panel.entry.key, preview=self.panel)

    def _add_features(self, card, sample):
        """保留原参数示例的数据，另设直达同类图表全部选项的入口。"""
        from .features.registry import options
        key = "calendar" if sample == "calendarHeatmap" else sample
        entry = BY_KEY[key]
        text = f"查看{entry.title}的 {len(options(entry))} 项特性"
        card.explore = Link(text, "atlas/"+key, card, after="nav-arrow-right", scale="md")
        card.explore.setToolTip("打开同类图表的交互预览、特性和代码。当前示例的参数会保留。")
        card.explore.requested.connect(self._open_features)
        body = card.layout()
        body.insertWidget(body.count()-1, card.explore, 0, Qt.AlignLeft)

    def _open_features(self, route):
        self.requested.emit(route)
        if self.panel:
            self.panel.tab.set_current(0, False)
            self.panel.features.browse.setFocus(Qt.ShortcutFocusReason)

    def _toolbar(self, mode, key):
        atlas = mode == "atlas"
        self.overview.setVisible(mode == "example" and key != "all")
        self.back.setVisible(not atlas)
        last = self.panel.entry.key if self.panel else "line"
        if mode == "example" and key != "all":
            last = "calendar" if key == "calendarHeatmap" else key
        self.back.target = "atlas/"+last
        sample = self.directory.sample_for(key)
        self.parameters.setVisible(atlas and sample in self.entries)
        self.parameters.target = "example/"+sample
        self.expand.setVisible(mode in {"atlas", "scene"})
        if atlas:
            self.group.setText(OWNER[key].title)
        elif mode == "example" and key == "all":
            self.group.setText("参数示例  /  同屏对照")
        elif mode == "example":
            self.group.setText("参数示例  /  "+self.entries[key].group)
        else:
            self.group.setText("联动工作台" if mode == "scene" else "性能演示")
        self._refresh_steps()

    def _refresh_steps(self):
        """输入筛选词时保留预览；翻页只在当前结果内进行。"""
        items = self.directory.matches
        key = self.directory.route.partition("/")[2]
        entry = BY_KEY.get(key)
        visible = entry in items
        for control in (self.previous, self.next, self.position):
            control.setVisible(visible)
        index = items.index(entry) if visible else -1
        self.position.setText(f"{index+1} / {len(items)}" if visible else "")
        for offset, button in ((-1, self.previous), (1, self.next)):
            i = index+offset
            valid = visible and 0 <= i < len(items)
            button.setEnabled(valid)
            button.target = "atlas/"+items[i].key if valid else ""
            text = "上一项" if offset == -1 else "下一项"
            button.setToolTip(text+"  "+items[i].title if valid else text)
            button.setAccessibleName(button.toolTip())

    def locate(self, route):
        mode, _, key = route.partition("/")
        if mode == "category" and key in BY_TOPIC:
            self.directory.clear_atlas_search()
            mode, key = "atlas", BY_TOPIC[key].entries[0].key
            route = mode+"/"+key
        valid = {"atlas": BY_KEY, "scene": SCENES, "example": self.entries,
                 "performance": ("massive", "wall")}
        if route != "example/all" and key not in valid.get(mode, ()):
            return False
        self.directory.select(route)
        self._current = self.entries.get(key) if mode == "example" else None
        self._toolbar(mode, key)
        if mode == "atlas":
            if self.panel is None:
                from .window import AtlasWindow
                self.panel = AtlasWindow(key, self.pages, embedded=True)
                self.pages.addWidget(self.panel)
            else:
                self.panel.select(key)
            target = self.panel
            if field := matching_field(target.entry, self.directory.search.text()):
                target.features.focus_option(field, focus=False)
        elif route == "example/all":
            if self.compare is None:
                from ...manual.chart_examples import definitions
                from ...pages.charts import ChartDemoCard, create_comparison_page
                self.compare = create_comparison_page()
                samples = {record[1]: key for _, key, record in definitions()}
                for card in self.compare.findChildren(ChartDemoCard):
                    self._add_features(card, samples[card._build])
                self.pages.addWidget(self.compare)
            target = self.compare
        elif mode == "example":
            if self.form is None:
                from .parameters import Parameters
                self.form = Parameters(self.pages)
                self.form_page = _scroll(self.pages, self.form)
                self.pages.addWidget(self.form_page)
            self.form.select(self._current)
            if not hasattr(self.form.card, "explore"):
                self._add_features(self.form.card, key)
            self.form_page.verticalScrollBar().setValue(0)
            target = self.form_page
        elif mode == "scene":
            from ..window import LabWindow
            if self.lab is None:
                self.lab = LabWindow(key, self.pages, embedded=True)
                self.lab_page = _scroll(self.pages, self.lab)
                self.pages.addWidget(self.lab_page)
            else:
                self.lab.select(key)
            target = self.lab_page
        else:
            target = self._performance(key)
        self.pages.setCurrentWidget(target)
        return True

    def _performance(self, key):
        from ...pages.charts import MassiveDataDemo, MultiChartWallDemo
        if key == "massive":
            if self.massive is None:
                self.massive = MassiveDataDemo(self.pages, embedded=True)
                self.massive_page = _scroll(self.pages, self.massive)
                self.massive._watch_scroll_area(self.massive_page)
                self.pages.addWidget(self.massive_page)
            return self.massive_page
        if self.wall is None:
            self.wall = MultiChartWallDemo(self.pages)
            self.wall_page = _scroll(self.pages, self.wall)
            self.pages.addWidget(self.wall_page)
            self.wall.load_charts()
        return self.wall_page
