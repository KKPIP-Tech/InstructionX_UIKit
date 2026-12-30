# -*- coding: utf-8 -*-
"""按需载入的交互图鉴。控件、代码与回放都使用同一条目。"""

import json
from time import monotonic_ns

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QListWidget, QSizePolicy, QStackedWidget,
    QVBoxLayout, QWidget,
)

from InstructionX_UIKit.components import Button, ComboBox, LineEdit, ListWidget, SegmentedControl
from InstructionX_UIKit.theme import T, ThemeManager, set_property
from ...manual.primitives import Link, Paper, Rule, column, label
from .catalog import ENTRIES, resolve
from .details import DETAILS, _comparison, location
from .features.panel import FeatureBar
from .features.registry import options
from .readouts import compare_item, group_selection
from .browse import OWNER, TOPICS, matching_field, search
from ..cadence import PlaybackClock
from .player import Player
from .sources import source
from .variants import VARIANTS, feature_values, variant


_TURN_RATES = (.2,.4,.6,.8)
_PRESETS = (None,"analysis","monitor","report")
_FACES = (None,"+Z","-Z","-Y","+Y","+X","-X")
_FACE_NAMES = ("自由视角","XY  ·  +Z","XY  ·  −Z","XZ  ·  −Y","XZ  ·  +Y","YZ  ·  +X","YZ  ·  −X")


def _row():
    layout = QHBoxLayout()
    layout.setSpacing(T("layout.inline.gap"))
    return layout


def _button(parent, text, slot, *, primary=False):
    result = Button(text,variant="primary" if primary else "default",parent=parent)
    result.clicked.connect(slot)
    return result


def _abbreviate(value):
    if isinstance(value,dict):
        return "   ".join(f"{k}  {_abbreviate(v)}" for k,v in list(value.items())[:4])
    if isinstance(value,(tuple,list)) or getattr(value,"ndim",0)>0:
        return "  /  ".join(_abbreviate(v) for v in value[:4])
    if isinstance(value,float):
        return f"{value:.5g}"
    return "—" if value is None else str(value)[:60]


class AtlasWindow(Paper):
    def __init__(self, entry="rangeArea", parent=None, *, embedded=False):
        super().__init__(parent, Qt.Widget if embedded else Qt.Window)
        self.embedded = embedded
        if not embedded:
            self.setWindowTitle("图表图鉴 · InstructionX UIKit")
            self.setAttribute(Qt.WA_DeleteOnClose)
        self.player = self.editor = self.comparison = None
        self._applying_brush = False
        self._playing = False
        self._in_tick = False
        self._code = ""
        self._compact = None
        self.clock = PlaybackClock(self)
        self.clock.tick.connect(self._tick)
        self._next_state = 0
        self.refresh = QTimer(self)
        self.refresh.setSingleShot(True)
        self.refresh.setInterval(160)
        self.refresh.timeout.connect(self._state)
        layout = _row()
        self.setLayout(layout)
        pad = 0 if embedded else T("layout.page.pad")
        layout.setContentsMargins(pad,pad,pad,pad)
        layout.setSpacing(pad)
        self.detail = QWidget(self)
        self.detail.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        if not embedded:
            self.resize(1280,800)
            self.sidebar = QWidget(self)
            self.sidebar.setFixedWidth(T("layout.sidebar.w"))
            self.divider = Rule(self,vertical=True)
            layout.addWidget(self.sidebar)
            layout.addWidget(self.divider)
            self._catalog()
        layout.addWidget(self.detail,1)
        self._article()
        self.detail.installEventFilter(self)
        self._compact_layout()
        self.select(entry)
        ThemeManager.instance().theme_changed.connect(self._on_theme)

    @property
    def entry(self):
        return self.player.entry if self.player else None

    def _catalog(self):
        side = column(self.sidebar)
        bar = _row()
        bar.addWidget(label(self.sidebar,"图表图鉴","title.lg","semibold"))
        bar.addStretch()
        self.count = label(self.sidebar,"","md",role="secondary")
        bar.addWidget(self.count)
        self.back = _button(self.sidebar,"返回",self._toggle_menu)
        bar.addWidget(self.back)
        side.addLayout(bar)
        self.search = LineEdit(placeholder="搜索名称、编号或配置项",clearable=True,parent=self.sidebar)
        self.search.setAccessibleName("搜索图表")
        self.search.returnPressed.connect(self._choose_first)
        self.filter = ComboBox(["所有分类", "三维视图", "二维视图",
                                *(t.title for t in TOPICS)], parent=self.sidebar)
        self.filter.setAccessibleName("按图表分类筛选")
        self.listing = ListWidget(item_height=T("layout.control.h.lg"),parent=self.sidebar)
        self.listing.setAccessibleName("图表目录")
        self.listing.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.listing.setVerticalScrollMode(ListWidget.ScrollPerPixel)
        for entry in ENTRIES:
            row = self.listing.add_item(entry.label,data=entry.key)
            row.setToolTip(f"{OWNER[entry.key].title}  ·  {entry.title}  ·  {entry.key}")
            row.setData(Qt.AccessibleTextRole,entry.label+" "+entry.key)
        self.nothing = label(self.sidebar,"未找到匹配项。试试编号或英文标识。","md",role="secondary",wrap=True)
        self.nothing.hide()
        side.addWidget(self.search)
        side.addWidget(self.filter)
        side.addWidget(self.nothing)
        side.addWidget(self.listing,1)
        self.search.textChanged.connect(self._filter)
        self.filter.currentIndexChanged.connect(self._filter)
        self.listing.currentRowChanged.connect(self._row_changed)
        self.listing.itemActivated.connect(self._activate)
        self.listing.itemClicked.connect(self._activate)

    def _article(self):
        body = column(self.detail,"layout.card.gap" if self.embedded else "layout.gutter")
        top = _row()
        self.menu = _button(self.detail,"目录",self._toggle_menu)
        self.menu.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        top.addWidget(self.menu)
        self.heading = label(self.detail,"","title.lg","semibold")
        self.identifier = label(self.detail,"","lg","medium","secondary")
        self.identifier.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        top.addWidget(self.heading)
        top.addWidget(self.identifier,1)
        self.tab = SegmentedControl(["预览","配置","脚本","数据"],parent=self.detail)
        self.tab.setAccessibleName("展示内容")
        self.tab.currentChanged.connect(self._page)
        top.addStretch(1)
        self.adjust = Link("显示选项", parent=self.detail, after="nav-arrow-down", scale="md")
        self.adjust.setCheckable(True)
        self.adjust.setToolTip("在当前图上调节读数和坐标显示，改动同步到配置与脚本")
        top.addWidget(self.adjust)
        top.addWidget(self.tab)
        self.theme = _button(self.detail,"切换主题",self._theme)
        top.addWidget(self.theme)
        if self.embedded:
            self.menu.hide()
            self.theme.hide()
        body.addLayout(top)
        self.guide = label(self.detail,"","lg",wrap=True)
        body.addWidget(self.guide)
        self.pages = QStackedWidget(self.detail)
        self.pages.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        body.addWidget(self.pages,1)
        self.preview = QWidget(self.pages)
        self.pages.addWidget(self.preview)
        preview = column(self.preview,"layout.card.gap")
        from .display import Display
        self.display = Display(self.preview)
        self.display.hide()
        self.display.changed.connect(self._display_changed)
        self.adjust.toggled.connect(self._toggle_display)
        preview.addWidget(self.display)
        self.surface = QFrame(self.preview)
        set_property(self.surface,"role","card")
        self.graph = QHBoxLayout(self.surface)
        inset = T("layout.inset.pad_y")
        self.graph.setContentsMargins(inset,inset,inset,inset)
        self.graph.setSpacing(T("layout.inline.gap"))
        preview.addWidget(self.surface,1)
        self.result = label(self.preview,"","md",role="secondary")
        self.result.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.result.setAccessibleName("当前图表读数")
        self.result.setTextFormat(Qt.PlainText)
        self._show_volume_stats = False
        reading = _row()
        reading.addWidget(self.result, 1)
        self.linked = Link("", parent=self.preview, scale="md", height="space.6")
        self.linked.clicked.connect(self._toggle_pair)
        reading.addWidget(self.linked)
        preview.addLayout(reading)
        self.features = FeatureBar(self.preview)
        self.features.changed.connect(self._features)
        preview.addWidget(self.features)
        controls = _row()
        self.play = _button(self.preview,"播放",self._play,primary=True)
        self.step = _button(self.preview,"单步",self._step)
        self.rate = ComboBox(["60 Hz","30 Hz"],parent=self.preview)
        self.rate.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.rate.setAccessibleName("演示数据更新频率")
        self.rate.setToolTip("每秒更新数据的目标次数。播放速度保持一致，实际显示受绘制耗时与设备限制。")
        self.rate.currentIndexChanged.connect(self._speed)
        self.patch = _button(self.preview,"局部修订",self._patch)
        self.rejoin = _button(self.preview,"重连",self._reconnect)
        self.reset = _button(self.preview,"重置",self._reset)
        self.export = _button(self.preview,"导出 PNG",self._export)
        self.preset = ComboBox(["示例样式","分析","监控","报告"],parent=self.preview)
        self.preset.setAccessibleName("图表样式预设")
        self.preset.currentIndexChanged.connect(self._restyle)
        self.variant = ComboBox(parent=self.preview)
        self.variant.setAccessibleName("当前图表的快捷样式")
        self.variant.setToolTip("快速切换当前图的样式，也可在上方特性栏中逐项调整。")
        self.variant.setPlaceholderText("自定义")
        self.variant.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.variant.currentIndexChanged.connect(self._variant)
        self.plane = ComboBox(_FACE_NAMES,parent=self.preview)
        self.plane.setAccessibleName("平面与观察方向")
        self.plane.setToolTip("从标注的轴端看向原点。选择自由视角恢复斜视，保持缩放和投影。")
        self.plane.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.plane.currentIndexChanged.connect(self._align)
        self.turn = ComboBox([f"旋转 {s:g}°" for s in _TURN_RATES],parent=self.preview)
        self.turn.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.turn.setAccessibleName("每个逻辑像素的旋转角度")
        self.turn.setToolTip("主图和导航器拖动一个逻辑像素时转过的角度。默认 0.4°。")
        self.turn.setCurrentIndex(1)
        self.turn.currentIndexChanged.connect(self._turn)
        self.nav = _button(self.preview,"隐藏导航",self._navigator)
        self.projection = _button(self.preview,"切换投影",self._project)
        if self.embedded:
            for control in (self.play,self.rate,self.step,self.patch,self.rejoin,self.reset,self.export,
                            self.variant,self.preset,self.plane,self.turn,self.projection,self.nav):
                control.set_size("sm")
        self._tool_groups = ((self.play,self.rate,self.step,self.patch,self.rejoin,self.reset),
                             (self.variant,self.preset,self.plane,self.turn,self.projection,self.nav,self.export))
        self._tool_rows = [controls]
        self._tool_sizes = None
        self.preview_box = preview
        preview.addLayout(controls)
        self.code = QWidget(self.pages)
        self.pages.addWidget(self.code)
        self.code_box = column(self.code,"layout.card.gap")
        code_top = _row()
        self.explain = label(self.code,"","md",role="secondary",wrap=True)
        code_top.addWidget(self.explain,1)
        self.copy = _button(self.code,"复制",self._copy,primary=True)
        code_top.addWidget(self.copy)
        self.code_box.addLayout(code_top)
        from .records import Records
        self.records = Records(self.pages)
        self.pages.addWidget(self.records)
        self.division = Rule(self.detail)
        body.addWidget(self.division)
        self.shape = label(self.detail,"","md",role="secondary",wrap=True)
        self.style = label(self.detail,"","md",role="secondary",wrap=True)
        self.backend = label(self.detail,"","md","medium","secondary",wrap=True)
        notes = QVBoxLayout()
        notes.setSpacing(T("layout.card.title_gap"))
        for line in (self.shape,self.style,self.backend):
            notes.addWidget(line)
        body.addLayout(notes)

    def _toggle_menu(self):
        if self._compact:
            self.sidebar.setVisible(self.sidebar.isHidden())
            self.detail.setVisible(self.sidebar.isHidden())
            if not self.sidebar.isHidden():
                self.listing.setFocus()
            self._sync()

    def _compact_layout(self):
        compact = self.width()<T("breakpoint.lg")
        if not self.embedded and self._compact != compact:
            self._compact = compact
            self.menu.setVisible(compact)
            self.sidebar.setVisible(not compact)
            self.divider.setVisible(not compact)
            self.detail.show()
            self.back.setVisible(compact)
            if compact:
                self.sidebar.setMinimumWidth(0)
                self.sidebar.setMaximumWidth(T("breakpoint.lg"))
            else:
                self.sidebar.setFixedWidth(T("layout.sidebar.w"))
            self._sync()
        self._fit_tools()

    def _fit_tools(self):
        """按有效宽度安排播放、数据、视角与导出。窄窗优先成组换行。"""
        width = max(self.detail.width(),T("breakpoint.sm")//2)
        self.identifier.setVisible(width>=T("breakpoint.sm"))
        if self.embedded:
            self._fit_notes()
        gap = self._tool_rows[0].spacing()
        groups = [tuple(b for b in group if not b.isHidden()) for group in self._tool_groups]
        groups = [group for group in groups if group]
        def need(group):
            return sum(max(b.minimumSizeHint().width(),b.minimumWidth()) for b in group)+gap*(len(group)-1)
        rows = []
        if not groups:
            return
        if all(need(g)<=width for g in groups):
            flat = sum(groups,())
            if need(flat)+T("space.4") <= width:
                rows = [flat]
            else:
                rows = groups
        else:
            row = ()
            for group in groups:
                for button in group:
                    if row and need(row+(button,))>width:
                        rows.append(row)
                        row = ()
                    row += (button,)
            if row:
                rows.append(row)
        if rows==self._tool_sizes:
            return
        self._tool_sizes = rows
        while len(self._tool_rows)>len(rows):
            layout = self._tool_rows.pop()
            while layout.count():
                layout.takeAt(0)
            self.preview_box.removeItem(layout)
            layout.deleteLater()
        for layout in self._tool_rows:
            while layout.count():
                layout.takeAt(0)
        for index,row in enumerate(rows):
            if index==len(self._tool_rows):
                self._tool_rows.append(_row())
                self.preview_box.addLayout(self._tool_rows[-1])
            layout = self._tool_rows[index]
            for b in row:
                if len(rows)==1 and b is groups[-1][0]:
                    layout.addStretch()
                layout.addWidget(b)
            if len(rows)>1:
                layout.addStretch()

    def _fit_notes(self):
        """联动图至少容纳两个原生视口，避免在小窗口里裁掉下方坐标轴。"""
        preview = self.tab.current() == 0
        paired = self.player is not None and len(self.player.views) > 1
        tight = preview and paired and self.detail.height() < T("breakpoint.sm")-T("space.16")
        self.adjust.setVisible(preview)
        self.guide.setVisible(not (tight and self.adjust.isChecked()))
        for note in (self.shape, self.style):
            note.setVisible(not preview)
        self.division.setVisible(not tight)
        self.backend.setVisible(not tight)

    def eventFilter(self, watched, event):
        if watched is self.detail and event.type()==QEvent.Resize:
            self._fit_tools()
        return super().eventFilter(watched,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"menu"):
            self._compact_layout()

    def _filter(self,*_):
        index = self.filter.currentIndex()
        hits = search(self.search.text(),TOPICS[index-3].key if index>=3 else "")
        if index in (1,2):
            hits = [e for e in hits if e.spatial==(index==1)]
        self._first_match = hits[0].number-1 if hits else -1
        keys = {e.number for e in hits}
        self.count.setText(f"{len(hits)} / {len(ENTRIES)}")
        self.nothing.setVisible(not hits)
        with QSignalBlocker(self.listing):
            for i in range(self.listing.count()):
                self.listing.item(i).setHidden(i+1 not in keys)
            if self.entry and self.entry.number in keys:
                self.listing.setCurrentRow(self.entry.number-1)
            else:
                self.listing.setCurrentRow(-1)

    def _choose_first(self):
        if self._first_match>=0:
            self._choose(self._first_match)

    def select(self, key):
        entry = resolve(key)
        if self.embedded:
            if entry!=self.entry:
                self._load(entry)
            return
        with QSignalBlocker(self.filter), QSignalBlocker(self.search):
            self.filter.setCurrentIndex(0)
            self.search.clear()
        self._filter()
        self._choose(entry.number-1)

    def _activate(self,item):
        self._choose(self.listing.row(item))

    def _row_changed(self,row):
        if not self._compact:
            self._choose(row)

    def _choose(self, row):
        if not 0<=row<len(ENTRIES) or self.listing.item(row).isHidden():
            return
        with QSignalBlocker(self.listing):
            self.listing.setCurrentRow(row)
        if self._compact:
            self.sidebar.hide()
            self.detail.show()
        entry = ENTRIES[row]
        if self.entry != entry:
            self._load(entry)
        if field := matching_field(entry, self.search.text()):
            self.features.focus_option(field, focus=False)
        self.listing.scrollToItem(self.listing.item(row),QListWidget.EnsureVisible)
        self._sync()

    def copy_preview(self, other):
        """复制当前演示时刻和设置，独立窗口使用自己的时钟、数据源与摄像机。"""
        self.tab.set_current(0, False)
        if self.entry != other.entry or self.player.number != other.player.number or self.player.sequence or self._playing:
            self._load(other.entry, frame=other.player.number)
        self.rate.setCurrentIndex(other.rate.currentIndex())
        self.preset.setCurrentIndex(other.preset.currentIndex())
        self.adjust.setChecked(other.adjust.isChecked())
        self.display.restore(other.display.patch())
        self._brush_domain = None
        self.features.copy_values(other.features)
        self._features(dict(other.player.edits))
        if (index := other.variant.currentIndex()) >= 0:
            # 快捷切换直接更新系列，不一定有表单补丁。复制时沿用同一条路径。
            self.variant.setCurrentIndex(index)
        if other.comparison:
            self._show_pair(other._selected)
        else:
            self._close_pair()
        target, original = self.player.widget, other.player.widget
        if self.entry.spatial:
            camera = dict(original.camera.snapshot(), sensitivity=original.camera.sensitivity)
            show = not original.navigator.isHidden()
            target.update_option({"camera": camera, "viewNavigator": {"show": show}})
            self.nav.setText("隐藏导航" if show else "显示导航")
            with QSignalBlocker(self.turn):
                self.turn.setCurrentIndex(other.turn.currentIndex())
            self._camera_state()
        elif self.entry.mode == "section":
            if (section := original.section()) is not None:
                target.set_path(section["path"].copy(), step=self.player.config["step"])
        elif self.entry.key == "timeline":
            def period(chart):
                return next(c for c in chart.components if c.option_key == "timeline")
            period(target).goto(period(original).current)
        if self.entry.mode in ("linked", "2d"):
            for view, source_view in zip(self.player.views, other.player.views):
                for series in source_view.option().get("series", ()):
                    name = series.get("name")
                    if name and view.is_series_visible(name) != source_view.is_series_visible(name):
                        view.set_series_visible(name, source_view.is_series_visible(name))
        if self.entry.mode == "2d":
            selected = other.player.selected_series()
            for i in self.player.selected_series():
                if i not in selected:
                    target.set_series_selected(i, False)
            for i in selected:
                target.set_series_selected(i)
        self._brush_domain = other._brush_domain
        self._restore_brush()
        self._range = other._range
        self._restore_range()
        self._sync()

    def _load(self,entry, *, frame=0):
        self._brush_domain = self._range = None
        self.clock.stop()
        self.records.release()
        self._close_pair()
        old = self.player
        self._playing = False
        self.play.setText("播放")
        with QSignalBlocker(self.preset):
            self.preset.setCurrentIndex(0)
        self.player = Player(entry,self.surface,frame=frame)
        if old:
            if old.entry.mode == "2d":
                old.widget.legend.on_toggle = old.widget.set_series_visible
            old.widget.on_ui_deactivated()
            self.graph.removeWidget(old.widget)
            old.widget.hide()
            old.widget.deleteLater()
        self.display.bind(self.player)
        self.graph.addWidget(self.player.widget, 3)
        self._pair_label()
        self.player.widget.show()
        self.heading.setText(entry.title)
        self.identifier.setText(f"{entry.number:03d}   /   {entry.key}")
        self.guide.setText(entry.source.__doc__)
        self.shape.setText("数据    "+entry.shape)
        self.style.setText("样式    "+entry.styles)
        choices = VARIANTS.get(entry.key,())
        with QSignalBlocker(self.variant):
            self.variant.set_items([label for label,_ in choices])
            self.variant.setCurrentIndex(0 if choices else -1)
        self.features.bind(options(entry))
        if entry.mode == "2d" and any(key.startswith("!visible.") for key in self.features.fields):
            self.player.widget.legend.on_toggle = self._legend
        self.variant.setVisible(bool(choices))
        self.plane.setVisible(entry.spatial)
        self.turn.setVisible(entry.spatial)
        if entry.spatial:
            with QSignalBlocker(self.turn):
                self.turn.setCurrentIndex(_TURN_RATES.index(self.player.widget.camera.sensitivity))
            self.player.widget.camera_changed.connect(self._camera_state)
            self._camera_state()
        self.nav.setVisible(entry.spatial)
        self.projection.setVisible(entry.spatial)
        self.nav.setText("隐藏导航")
        self.preset.setVisible(entry.mode in ("linked","2d"))
        self._fit_tools()
        self.player.widget.setAccessibleName(entry.title)
        for view in self.player.views:
            view.item_clicked.connect(self._read)
            if entry.key in DETAILS:
                view.item_clicked.connect(self._picked)
            if not entry.spatial or entry.key in ("scatter3D","bubble3D"):
                view.selection_changed.connect(self._read_selection)
        if entry.key in ("dataZoom", "toolbox"):
            self.player.widget.view_range_changed.connect(self._view_range)
        if entry.mode=="section":
            self.player.widget.probe_changed.connect(self._read_probe)
        if entry.key in ("scatter3D","bubble3D"):
            self._message("拖动旋转  ·  Alt 框选可见点  ·  Shift 平移  ·  滚轮缩放")
        else:
            self._message("点选后拖动旋转  ·  双击居中  ·  Shift 平移  ·  滚轮缩放" if entry.spatial
                          else "点选查看读数  ·  方向键换点和系列  ·  Enter 固定  ·  Esc 清除")
        if self.tab.current()==3:
            # 在数据页切换到另一张图时，先为尚未显示过的视图分配预览尺寸。
            self.pages.setCurrentWidget(self.preview)
            self.preview.layout().activate()
            self.graph.activate()
            if self.player.widget.layout():
                self.player.widget.layout().activate()
        self._page(self.tab.current())
        self.refresh.start()

    def _legend(self, name, visible):
        """原图例继续控制系列，表单和可复制代码反映手动显隐，不必重新生成整帧。"""
        self.player.widget.set_series_visible(name, visible)
        key = "!visible."+name
        if key not in self.features.fields:
            return
        self.player.edits = self.features.shortcut({key: visible})

    def _toggle_pair(self):
        if self.comparison:
            self._close_pair()
        else:
            key = self.entry.key
            selected = DETAILS[key][2]
            if key == "waterfall3D":
                selected = self.player.edits.get("@selected", selected)
            self._show_pair(selected)

    def _picked(self, hit):
        if hit:
            self._show_pair(location(self.entry.key, hit))

    def _pair_label(self):
        name = DETAILS.get(self.entry.key, ("",))[0]
        self.linked.setVisible(bool(name))
        self.linked.setText(("收起" if self.comparison else "查看")+name)
        self.linked.setAccessibleName(self.linked.text())
        self.linked.setToolTip("点选主图中的数据也可切换联动内容")
        self.linked.updateGeometry()

    def _show_pair(self, selected):
        if not self.comparison:
            from InstructionX_UIKit.charts import ChartWidget
            self.comparison = ChartWidget(self.surface)
            self.graph.addWidget(self.comparison, 2)
            self._pair_label()
        self._selected = selected
        self._update_pair(reset=True)
        self.comparison.show()

    def _update_pair(self, *, reset=False):
        if self.comparison:
            p = self.player
            build = DETAILS[p.entry.key][1]
            if not _comparison(p.widget, self.comparison, build, p.number, self._selected, reset=reset):
                self._message("联动数据未更新，请重新选取位置")

    def _close_pair(self):
        if self.comparison:
            self.comparison.on_ui_deactivated()
            self.graph.removeWidget(self.comparison)
            self.comparison.hide()
            self.comparison.deleteLater()
            self.comparison = None
            self._pair_label()

    def _message(self,text):
        self._show_volume_stats = False
        self.result.setText(text)
        self.result.setToolTip(text)

    def _read(self,info):
        if not info:
            return
        if detail := compare_item(self.player, info):
            detail.append(f"版本  {info.get('revision', self.player.sequence)}")
            self._message("    ·    ".join(detail))
            return
        name = info.get("series",self.entry.title)
        raw = info.get("rawValue")
        if raw is None:
            raw = info.get("value")
        if raw is None:
            raw = info.get("world",info.get("position"))
        index = info.get("sourceIndex",info.get("dataIndex",info.get("id")))
        fields = [str(name)]
        if index is not None:
            fields.append(f"样本  {index}")
        if self.entry.key in ("map","heatmap","themeRiver","lines","boxplot","tree",
                             "pie","radar","funnel","gauge","sunburst","treemap"):
            if info.get("name"):
                fields.append(str(info["name"]))
            raw = info.get("value")
            if info.get("missing"):
                fields.append("未上报")
        if self.entry.key in ("sankey","graph"):
            fields = [str(name),str(info.get("name",""))]
            if info.get("kind")=="link":
                if self.entry.key=="sankey":
                    fields.append(f"流量 {info['weight']:g}")
                    for key,side in (("sourceShare","流出"),("targetShare","流入")):
                        share = info[key]
                        fields.append(f"占{side} {share:.1%}" if share is not None else f"{side} —")
            elif info.get("kind")=="node":
                if self.entry.key=="sankey":
                    fields.extend([f"流入 {info['incoming']:g}",f"流出 {info['outgoing']:g}",
                                   f"差额 {info['balance']:g}"])
                else:
                    fields.extend([f"上游 {len(info['upstream'])} 项",f"下游 {len(info['downstream'])} 项"])
            raw = None
        if self.entry.key in ("tree","treemap","sunburst") and info.get("breadcrumb"):
            fields[-1] = " / ".join(info["breadcrumb"])
        if self.entry.key == "network3D":
            if info.get("role") == "node":
                fields = [f"节点 {info['id']}", f"组 {info['group']+1}"]
                if len(info["members"]) > 1:
                    fields.append(f"合并 {len(info['members'])} 项")
                elif self.player.edits.get("@motion"):
                    fields.append("固定" if info["fixed"] else "随帧移动")
                raw = None
            elif info.get("role") == "edge":
                fields = [" → ".join(map(str, info["endpoints"])), "权重 "+_abbreviate(raw)]
                raw = None
        if self.entry.key == "voxel3D" and "voxel" in info:
            fields = ["体素 "+_abbreviate(info["voxel"])]
            if self.player.edits.get("@classes"):
                fields.append(("低密度", "中密度", "高密度")[int(raw)])
                raw = None
        if self.entry.key=="radar" and "comparisons" in info:
            fields.extend(f"{name} {value:g}" if value is not None else f"{name} —"
                          for name,value in info["comparisons"])
        elif raw is not None:
            unit = {"pie": " kWh", "gauge": "%"}.get(self.entry.key, "")
            fields.append(_abbreviate(raw)+unit)
        if self.entry.key=="pictorialBar" and "available" in info:
            fields.append(f"可用 {info['available']:g}    ·    完整空格 {info['emptySlots']}")
        if self.entry.key=="pie" and "percent" in info:
            fields.append(f"占比 {info['percent']:.1f}%")
        if self.entry.key=="gauge":
            for key, title in (("peak", "峰值"), ("target", "目标")):
                if info.get(key) is not None:
                    fields.append(f"{title} {info[key]:g}%")
            if info.get("stale") and info.get("timestamp") is not None:
                fields.append(f"上次更新 {info['timestamp']}")
        if self.entry.key=="funnel" and "previousShare" in info:
            for key,label in (("previousShare","相邻"),("totalShare","全程")):
                v = info[key]
                fields.append(f"{label} {v:.1%}" if v is not None else f"{label} —")
        if self.entry.key == "mesh3D" and isinstance(info.get("id"), str):
            fields.insert(1, "面 "+info["id"])
        if self.entry.spatial and "world" in info and raw is not info["world"]:
            fields.append("XYZ  "+_abbreviate(info.get("original",info["world"])))
        if self.entry.key=="themeRiver" and "total" in info:
            fields.append(f"{info['x']} 合计 {info['total']:g}")
        if self.entry.key=="boxplot" and info.get("count"):
            fields.append(f"样本量 {info['count']}")
        if info.get("unit") and self.entry.key not in ("pie", "gauge"):
            fields.append(str(info["unit"]))
        fields.append(f"版本  {info.get('revision',self.player.sequence)}")
        self._message("    ·    ".join(fields))

    def _read_selection(self,info):
        if isinstance(info,dict):
            if self.entry.spatial:
                if info.get("kind")=="brush3D":
                    items = info["items"]
                    through = info.get("through", self.player.edits.get("brush3D.through", False))
                    if items:
                        ids = "、".join(str(item["id"]) for item in items[:5])
                        more = "…" if len(items)>5 else ""
                        label = f"穿透框选 {len(items)} 个点" if through else f"框选 {len(items)} 个可见点"
                        self._message(f"{label}    ·    ID {ids}{more}    ·    帧 {self.player.sequence}")
                    else:
                        action = "穿透框选测点" if through else "框选当前视角的可见点"
                        self._message(f"未选择测点    ·    按住 Alt 拖动，{action}")
                elif not info.get("items"):
                    message = "点击测点读值"
                    if self.player.edits.get("brush3D.enabled", True):
                        action = "穿透框选" if self.player.edits.get("brush3D.through") else "框选可见点"
                        message += "    ·    Alt "+action
                    self._message(message)
                return
            if "domain" in info and info.get("primary") and self.entry.mode == "2d":
                self._brush_domain = info["domain"]
                # 拖动或单击清空后，旧的预选不再代表图上的选区。
                preset = self.player.edits.get("!brush")
                if preset and preset != self._brush_domain and not self._applying_brush:
                    self.features.shortcut({"!brush": 0})
                    self.player.edits.pop("!brush")
            if info.get("kind")=="fixed":
                self._message(f"节点 {info['nodeId']} 已固定    ·    重置可恢复布局")
                return
            if info.get("kind")=="network":
                return
            if info.get("kind")=="branch":
                self._message("当前位置    "+(" / ".join(map(str,info["path"])) or "全部"))
                return
            if info.get("kind")=="parallel":
                if self.entry.key != "parallel" or self.sender() is not self.player.widget:
                    return
                self.player.edits = self.features.reflect_choices({
                    "series.0.axisOrder": list(info["order"]),
                    "series.0.axisFilters": {i: list(span) for i, span in info["filters"].items()},
                })
                with QSignalBlocker(self.variant):
                    self.variant.setCurrentIndex(-1 if self.features.values else 0)
                filters = len(info["filters"])
                count = len(info["sourceIndices"])
                self._message(f"已筛选 {filters} 个维度    ·    符合条件 {count} 项")
                return
            values = info.get("indices",info.get("items",info.get("dataIndices",())))
            if isinstance(values,(list,tuple)):
                self._message(group_selection(self.entry.key, values))

    def _read_probe(self,info):
        if info:
            self._message("剖线    "+_abbreviate(info))

    def _volume_stats(self):
        """取自当前体图的实际输入和分块结果。切换参数时不改变精度。"""
        stats = self.player.widget.diagnostics()["volume"][0]
        blocks = (f"空块 {stats['emptyBricks']}/{stats['bricks']}" if stats["bricks"] > 1 else "未跳过空块")
        budget = stats["textureBudget"]
        limit = f"{budget >> 20} MiB" if budget >= 1 << 20 else f"{budget >> 10} KiB"
        self._message(f"{blocks}    ·    每条射线最多 {stats['maxSteps']} 步    ·    "
                      f"纹理 {stats['requiredBytes']/1024:.1f} KiB / {limit}")
        self._show_volume_stats = True

    def _state(self):
        if not self.player:
            return
        if self.entry.key == "volume3D" and self._show_volume_stats:
            self._volume_stats()
        devices = []
        for view in self.player.views:
            cap = view.capabilities()
            api = cap.get("graphicsApi")
            names = {"_RasterViewport":"软件绘制","software-reference":"软件参考",
                     "_RhiViewport":"RHI 快照","CanvasItemLineChartViewport":"Canvas"}
            name = ("Canvas · "+str(api) if api else names.get(cap["backend"],cap["backend"]))
            if cap.get("fallbackReason") and cap["fallbackReason"]!=cap["backend"]:
                name += " · "+cap["fallbackReason"]
            if name not in devices:
                devices.append(name)
        p = self.player
        state = "播放中" if self.clock.isActive() else ("静态" if p.sequence==0 else "暂停")
        self.backend.setText(f"后端    {' / '.join(devices)}     ·     {state}     ·     数据源 {p.generation}     ·     帧 {p.sequence}")
        if self.embedded:
            self.heading.setToolTip(self.backend.text())

    def _sync(self):
        visible = (self.isVisible() and not self.window().isMinimized() and not self.detail.isHidden()
                   and self.tab.current()==0)
        if self.player:
            if visible:
                self.player.widget.on_ui_activated()
            else:
                self.player.widget.on_ui_deactivated()
        if self.comparison:
            if visible:
                self.comparison.on_ui_activated()
            else:
                self.comparison.on_ui_deactivated()
        if visible and self._playing:
            if not self.clock.isActive():
                self.clock.start()
        else:
            self.clock.stop()
        self._state()

    def _page(self,index):
        self.pages.setCurrentIndex((0,1,1,2)[index])
        if self.embedded:
            self._fit_notes()
        else:
            self.adjust.setVisible(index == 0)
        if index==3 and self.player:
            self._sync()
            self.records.show_data(self.player)
            return
        self.records.release()
        if index and self.player:
            if self.editor is None:
                from InstructionX_UIKit.code_editor import CodeEditor
                self.editor = CodeEditor(parent=self.code)
                self.editor.set_readonly(True)
                self.editor.set_minimap_visible(False)
                self.editor.set_language("python")
                self.code_box.addWidget(self.editor,1)
            full = index==2
            camera,show_navigation = None,None
            if self.entry.spatial:
                view = self.player.widget
                camera = dict(view.camera.snapshot(),sensitivity=view.camera.sensitivity)
                show_navigation = not view.navigator.isHidden()
            period = 0
            if self.entry.key == "timeline":
                period = next(c.current for c in self.player.widget.components if c.option_key == "timeline")
            category_brush = False
            if self._brush_domain:
                coord = self.player.widget.primary_coord()
                category_brush = any(axis.type == "category" for axis in (coord.x_axis, coord.y_axis))
            self._code = source(self.entry,runnable=full,preset=self.player.preset,rate=self.clock.rate,
                                brush=self._brush_domain, category_brush=category_brush, view_range=self._range,
                                frame=self.player.number, period=period,
                                camera=camera,show_navigation=show_navigation,
                                display=self.display.patch(),
                                edits=self.player.export_edits(), selected=self.player.selected_series(),
                                comparison=(self._selected,) if self.comparison else (),
                                choice=0 if self.player.edits else max(0,self.variant.currentIndex()),
                                dark=ThemeManager.instance().effective_mode=="dark")
            self.editor.set_text(self._code)
            self.copy.setText("复制脚本" if full else "复制配置")
            note = "按当前时刻生成完整数据，不回放局部修订。" if self.player.partial else ""
            caption = (f"保存为 Python 文件即可运行。目标每秒更新 {self.clock.rate} 次，隐藏时暂停。"
                       if full else "当前配置，需先创建 QApplication。数据由调用方生成。")
            self.explain.setText(note+caption)
        self._sync()

    def _copy(self):
        QApplication.clipboard().setText(self._code)
        self.copy.setText("已复制")

    def _theme(self):
        ThemeManager.instance().toggle()

    def _on_theme(self,*_):
        if self.player and self.player.edits and (
                self.player.entry.key in {"correlation", "visualMap", "graphic", "calendar", "voxel3D"}
                or {"@gradient", "@levels", "@cold", "@warm", "@hot"}.intersection(self.player.edits)):
            self._configure(self.player.edits)
        if self.tab.current() in (1,2):
            self._page(self.tab.current())
        self.refresh.start()

    def _speed(self,index):
        self.clock.set_rate((60,30)[index])

    def _play(self):
        self._playing = not self._playing
        self.play.setText("暂停" if self._playing else "播放")
        self._sync()

    def _change(self,*,local=False,reconnect=False,elapsed=None):
        if self._in_tick or not self.player:
            return
        self._in_tick = True
        try:
            if elapsed is not None:
                ok = self.player.play(elapsed)
            elif reconnect:
                ok = self.player.reconnect()
            else:
                ok = self.player.advance(local=local,steps=6 if local else 1)
            if not ok:
                self._playing = False
                self.play.setText("播放")
                self._sync()
                self._message("本次输入被拒绝，已保留上一帧")
            elif local or reconnect:
                self._message("已在新数据源接收完整帧" if reconnect else "已按基准版本修订数据")
            if ok:
                self._update_pair()
            now = monotonic_ns()
            if elapsed is None or now>=self._next_state:
                self._state()
                self._next_state = now+250_000_000
        finally:
            self._in_tick = False

    def _tick(self,elapsed):
        if self.isVisible() and not self.window().isMinimized() and self._playing:
            self._change(elapsed=elapsed)
        else:
            self.clock.stop()

    def _step(self):
        if self._playing:
            self._play()
        self._change()

    def _patch(self):
        if self._playing:
            self._play()
        self._change(local=True)

    def _reconnect(self):
        self._change(reconnect=True)

    def _view_range(self, event):
        if self.player and self.sender() is self.player.widget:
            self._range = (event["start"], event["end"])

    def _restore_range(self):
        if self._range is not None:
            self.player.widget.set_view_range(*self._range)

    def _restore_brush(self):
        if self._brush_domain is None:
            return
        # 保留拖动产生的浮点类目边界，和 ChartLink 同步两个视口时的坐标约定相同。
        from InstructionX_UIKit.charts.selection import select
        if not select(self.player.widget, *self._brush_domain, origin=None, linked=True):
            self._brush_domain = None
            self._message("选区已清除")

    def _configure(self, edits):
        previous = self.player.edits
        domain = self._brush_domain
        if (previous.get("!brush") != edits.get("!brush")
                or (domain and any(k.startswith("@") and previous.get(k) != edits.get(k)
                                   for k in previous.keys() | edits.keys()))):
            domain = None
        if self._range and any(previous.get(k) != edits.get(k) for k in (
                "@start", "@end", "dataZoom.0.start", "dataZoom.0.end")):
            self._range = None
        self._applying_brush = True
        try:
            self.player.configure(edits, self.display.patch())
        finally:
            self._applying_brush = False
        self._restore_range()
        if domain is not None:
            self._brush_domain = domain
            self._restore_brush()
        elif "!brush" not in edits and self._brush_domain is not None:
            self._brush_domain = None
            self._message("选区已清除")

    def _features(self, edits):
        previous = self.player.edits
        self._configure(edits)
        if self.entry.key == "volume3D":
            self._volume_stats()
        if self.comparison:
            if self.entry.key == "waterfall3D" and previous.get("@selected") != edits.get("@selected"):
                self._selected = edits.get("@selected", -1)
            self._update_pair(reset=True)
        if self.variant.count():
            with QSignalBlocker(self.variant):
                self.variant.setCurrentIndex(-1 if self.features.values else 0)
        self.refresh.start()

    def _toggle_display(self, expanded):
        self.adjust.after = "nav-arrow-up" if expanded else "nav-arrow-down"
        self.adjust.update()
        self.display.setVisible(expanded)
        if self.embedded:
            self._fit_notes()

    def _display_changed(self, patch):
        for view in self.player.views:
            view.update_option(patch)
        self._restore_brush()
        self._restore_range()
        self.refresh.start()

    def _restyle(self,index):
        if self.player and self.entry.mode in ("2d","linked"):
            self.player.preset = _PRESETS[index]
            for n,view in enumerate(self.player.views):
                preset = self.player.preset or self.player.presets[n]
                view.update_option({"chartStyle":dict(preset=preset)})
            self._restore_brush()
            self._restore_range()
            self.refresh.start()

    def _reset(self):
        self._load(self.entry)

    def _variant(self,index):
        if not self.player or index<0 or self.entry.key not in VARIANTS:
            return
        key = self.entry.key
        edits = self.features.shortcut(feature_values(key, index, self.features.fields))
        if self.player.edits:
            # 叠加在自定义配置上的快捷选择必须保留其余选项。
            self._configure(edits)
        else:
            # 仅快速切换样式时沿用原路径和数据版本。
            target, patch = variant(key, index)
            self.player.widget.update_series(target, patch)
            if key == "bar":
                self.player.widget.update_series(0, patch)
            self._restore_brush()
        self.refresh.start()

    def _camera_state(self,*_):
        if not self.player or not self.entry.spatial:
            return
        from InstructionX_UIKit.charts.three.camera import FACES
        pose = self.player.widget.camera.pose
        face = pose.face()
        if face and (pose.yaw,pose.tilt)!=FACES[face]:
            face = None
        with QSignalBlocker(self.plane):
            self.plane.setCurrentIndex(_FACES.index(face))

    def _align(self,index):
        if not self.player or not self.entry.spatial or index<0:
            return
        camera = self.player.widget.camera
        if index:
            camera.align(_FACES[index],flip=False)
        else:
            from InstructionX_UIKit.charts.three.camera import Pose
            defaults = Pose()
            initial = self.player.initial_camera
            camera.set_camera(dict(yaw=initial.get("yaw",defaults.yaw),tilt=initial.get("tilt",defaults.tilt)))

    def _turn(self,index):
        if self.player and self.entry.spatial and index>=0:
            self.player.widget.update_option({"camera":{"sensitivity":_TURN_RATES[index]}})

    def _navigator(self):
        widget = self.player.widget
        show = widget.navigator.isHidden()
        widget.update_option({"viewNavigator":{"show":show}})
        self.nav.setText("隐藏导航" if show else "显示导航")

    def _project(self):
        self.player.widget.camera.switch_projection()

    def snapshot(self):
        """在文件选择框打开前冻结可见帧。双视口逐个使用公开抓取接口。"""
        player = self.player
        if self.entry.spatial:
            image = player.widget.export_image(include_navigator=True)
        elif len(player.views)==1:
            image = player.widget.grab().toImage()
        else:
            widget = player.widget
            ratio = widget.devicePixelRatioF()
            image = QImage(widget.size()*ratio,QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(ratio)
            image.fill(QColor(T("color.bg.base")))
            painter = QPainter(image)
            try:
                for view in player.views:
                    painter.drawPixmap(view.pos(),view.grab())
            finally:
                painter.end()
        if self.comparison:
            companion = self.comparison.grab()
            ratio = self.surface.devicePixelRatioF()
            combined = QImage(self.surface.size()*ratio, QImage.Format_ARGB32_Premultiplied)
            combined.setDevicePixelRatio(ratio)
            combined.fill(QColor(T("color.bg.base")))
            painter = QPainter(combined)
            try:
                painter.drawImage(player.widget.pos(), image)
                painter.drawPixmap(self.comparison.pos(), companion)
            finally:
                painter.end()
            image = combined
            image.setText("comparison", self.comparison.title.text)
        image.setText("entry",self.entry.key)
        image.setText("sourceGeneration",str(player.generation))
        image.setText("frame",str(player.sequence))
        image.setText("views",json.dumps([v.data_status() for v in player.views]))
        return image

    def _export(self):
        image = self.snapshot()
        path,_ = QFileDialog.getSaveFileName(self,"保存当前图表",self.entry.key+".png","PNG (*.png)")
        if path:
            self._message("已保存当前帧" if image.save(path,"PNG") else "图表保存失败")

    def showEvent(self,event):
        super().showEvent(event)
        self._sync()
        if self.entry and not self.embedded:
            self.listing.scrollToItem(self.listing.item(self.entry.number-1),QListWidget.PositionAtCenter)
        self.refresh.start()

    def hideEvent(self,event):
        if self.player:
            self.clock.stop()
            self.player.widget.on_ui_deactivated()
        if self.comparison:
            self.comparison.on_ui_deactivated()
        super().hideEvent(event)

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.WindowStateChange and getattr(self,"player",None):
            self._sync()

    def closeEvent(self,event):
        self._playing = False
        self.clock.stop()
        self.refresh.stop()
        if self.player:
            self.player.widget.on_ui_deactivated()
        super().closeEvent(event)
