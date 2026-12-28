# -*- coding: utf-8 -*-
"""图表手册的分类画廊。按需解码缩略图，只有进入详情时才创建互动视图。"""

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QGridLayout, QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.components import LineEdit, Pagination
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState
from ...manual.primitives import Link, column, icon, ink, label
from ...pages.common import _FlowLayout
from .browse import BY_TOPIC, OWNER, TOPICS, search
from .catalog import ENTRIES
from .previews import preview


class _Tile(QAbstractButton):
    """标题和标识符保留文字语义，预览按可用宽度取整并保持比例。"""

    requested = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.entry = None
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.clicked.connect(self._activate)
        ThemeManager.instance().theme_changed.connect(self.update)

    def bind(self, entry):
        self.entry = entry
        self.setVisible(entry is not None)
        if entry:
            self.setText(entry.title)
            self.setAccessibleName(f"{entry.title}  {entry.key}")
            self.setAccessibleDescription(f"{OWNER[entry.key].title}  {entry.shape}")
            self.setToolTip(f"{entry.number:03d}    {entry.title}    {entry.key}\n{entry.shape}")
            self.update()

    def _activate(self):
        if self.entry:
            self.requested.emit(self.entry.key)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Enter,Qt.Key_Return):
            self.click()
            return
        super().keyPressEvent(event)

    def sizeHint(self):
        return QSize(T("layout.sidebar.w"), self.height())

    def minimumSizeHint(self):
        return QSize(T("space.16")*2,self.height())

    def paintEvent(self, event):
        e = self.entry
        if e is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        focus = self.hasFocus() and self.window().isActiveWindow()
        hot = self.underMouse() or self.isDown() or focus
        accent = "focus" if focus else "primary" if hot else "border"
        pad = T("space.3")
        radius = T("radius.lg")
        rect = QRectF(self.rect()).adjusted(1,1,-1,-1)
        p.setPen(QPen(ink(accent),2 if focus else 1))
        p.setBrush(ink("primary.subtle" if self.isDown() else "bg.base"))
        p.drawRoundedRect(rect,radius,radius)
        text = TokenState.instance()
        area = self.rect().adjusted(pad,pad,-pad,-pad)
        footer = T("space.10")
        space = area.height()-footer-T("space.2")
        dw = min(area.width(),space*2)
        target = QRectF((self.width()-dw)/2, pad+(space-dw/2)/2,dw,dw/2)
        frame = preview(e, ThemeManager.instance().effective_mode)
        if not frame.isNull():
            p.drawImage(target,frame)
        else:
            icon("view-grid",T("space.6")).paint(p,target.toRect())
        p.setPen(ink("primary" if hot else "text.primary"))
        p.setFont(text.font("title.sm","semibold"))
        area.setTop(self.height()-pad-footer)
        side = T("space.4")
        title = area.adjusted(0,0,-side-T("space.1"),0)
        title.setHeight(footer//2)
        align = Qt.AlignVCenter | Qt.AlignLeft
        p.drawText(title,align,p.fontMetrics().elidedText(e.title,Qt.ElideRight,title.width()))
        icon("nav-arrow-right",side,"primary" if hot else "text.tertiary").paint(
            p,area.right()-side,title.center().y()-side//2,side,side)
        p.setPen(ink("text.secondary"))
        p.setFont(text.font("md"))
        area.setTop(area.top()+footer//2+T("space.05"))
        p.drawText(area,align,p.fontMetrics().elidedText(e.key,Qt.ElideRight,area.width()))
        p.end()


class Gallery(QWidget):
    """任意窗口尺寸复用十二个图片按钮，翻页及主题切换无需启动新图表。"""

    section_title = "图表图鉴"
    requested = Signal(str)
    reposition = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.topic = ""
        self.matches = ()
        self._geometry_key = None
        body = column(self,"space.3")
        top = QHBoxLayout()
        top.setSpacing(T("layout.card.gap"))
        self.caption = label(self,self.section_title,"title.lg","semibold")
        self.count = label(self,"","lg","medium","secondary")
        top.addWidget(self.caption)
        top.addWidget(self.count)
        self.expand = Link("独立窗口",parent=self,after="nav-arrow-right",scale="md")
        self.expand.setToolTip("在独立窗口打开图表图鉴")
        self.expand.setAccessibleName("在独立窗口打开图表图鉴")
        self.expand.clicked.connect(self._expand)
        top.addWidget(self.expand)
        top.addStretch(1)
        self.previous = Link("",parent=self,symbol="nav-arrow-left",pad="space.1")
        self.next = Link("",parent=self,symbol="nav-arrow-right",pad="space.1")
        for button, caption in ((self.previous,"上一页"),(self.next,"下一页")):
            button.setToolTip(caption)
            button.setAccessibleName(caption)
            button.clicked.connect(self._step)
        self.turn = label(self,"","md",role="secondary")
        for control in (self.previous,self.turn,self.next):
            top.addWidget(control)
        top.addSpacing(T("layout.inline.gap"))
        self.parameters = Link("参数演示",parent=self,symbol="settings",scale="md")
        top.addWidget(self.parameters)
        self.scenes = Link("工作台",parent=self,symbol="view-grid",scale="md")
        top.addWidget(self.scenes)
        self.search = LineEdit(placeholder="搜索图名、编号或配置项",clearable=True,parent=self)
        self.search.setAccessibleName("在图表图鉴中搜索")
        self.search.setMaximumWidth(T("layout.sidebar.w")+T("space.10"))
        self.search.setMinimumWidth(T("layout.sidebar.w")-T("space.12"))
        top.addWidget(self.search,2)
        body.addLayout(top)
        tabs = QWidget(self)
        layout = _FlowLayout(tabs,T("space.1"),T("space.1"))
        self.buttons = {}
        self.group = QButtonGroup(self)
        for key, name, help_text in [("","全部","浏览全部图鉴")]+[
                (t.key,t.title,f"{len(t.numbers)} 项    {t.description}") for t in TOPICS]:
            button = Link(name,key,tabs,scale="md",tone="text.secondary",pad="space.2")
            button.setCheckable(True)
            button.setToolTip(help_text)
            button.setAccessibleDescription(help_text)
            button.requested.connect(self.choose_topic)
            self.group.addButton(button)
            layout.addWidget(button)
            self.buttons[key] = button
        self.buttons[""].setChecked(True)
        body.addWidget(tabs)
        self.empty = QWidget(self)
        empty = QHBoxLayout(self.empty)
        empty.addWidget(label(self.empty,"没有匹配的图表。","lg",role="secondary"))
        self.reset = Link("显示全部图表",parent=self.empty)
        self.reset.clicked.connect(self.clear)
        empty.addWidget(self.reset)
        empty.addStretch(1)
        body.addWidget(self.empty)
        self.wall = QWidget(self)
        self.wall.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        body.addWidget(self.wall)
        self.grid = QGridLayout(self.wall)
        self.grid.setContentsMargins(0,0,0,0)
        self.grid.setSpacing(T("space.3"))
        self.tiles = [_Tile(self.wall) for _ in range(12)]
        for tile in self.tiles:
            tile.requested.connect(self.requested)
        paging = QHBoxLayout()
        self.interval = label(self,"","md",role="secondary")
        paging.addWidget(self.interval)
        paging.addStretch(1)
        self.pages = Pagination(len(ENTRIES),len(self.tiles),parent=self)
        self.pages.setAccessibleName("图鉴页码")
        self.pages.currentChanged.connect(self._turn)
        paging.addWidget(self.pages)
        body.addLayout(paging)
        self.search.returnPressed.connect(self._first)
        self.search.textChanged.connect(self._filter)
        self._filter()

    def attach(self, page, applications, parameters):
        self.page = page
        self.navigator = None
        self.requested.connect(self._open)
        self._applications = applications
        self._parameters = parameters
        self.reposition.connect(self._jump)
        self.scenes.clicked.connect(self._jump)
        self.parameters.clicked.connect(self._jump)

    def _expand(self):
        from ..window import Launchers
        # 保留当前分类、页码和筛选结果，从本页首项开始。空结果也可打开完整目录。
        first = self.tiles[0].entry
        self._applications.findChild(Launchers).show_entry(first.key if first else None)

    def _open(self, key):
        if self.navigator:
            self.navigator.request(key)
        else:
            from ..window import Launchers
            self._applications.findChild(Launchers).show_entry(key)

    def set_parameters_target(self, target):
        self._parameters = target

    def _jump(self):
        target = self
        if self.sender() is self.scenes:
            target = self._applications
        elif self.sender() is self.parameters:
            target = self._parameters
        if not self.isVisible():
            return
        if target is self and self.mapTo(self.page.viewport(),QPoint()).y()>=0:
            return
        y = target.mapTo(self.page.widget(), QPoint()).y()
        self.page.verticalScrollBar().setValue(y-T("layout.page.pad"))

    def choose_topic(self, key):
        if key not in self.buttons:
            raise KeyError(key)
        self.buttons[key].setChecked(True)
        self.topic = key
        self._filter()

    def clear(self):
        with QSignalBlocker(self.search):
            self.search.clear()
        self.choose_topic("")

    def _first(self):
        if self.matches:
            self.requested.emit(self.matches[0].key)

    def _filter(self):
        self.matches = search(self.search.text(),self.topic)
        with QSignalBlocker(self.pages):
            self.pages.set_total(len(self.matches))
            self.pages.set_current(1)
        self._fill()

    def _step(self):
        self.pages.set_current(self.pages.current()+(-1 if self.sender() is self.previous else 1))

    def _show_arrows(self):
        for control in (self.previous,self.turn,self.next):
            control.setVisible(self.pages.page_count()>1 and self.width()>=T("breakpoint.md"))

    def _turn(self, *_):
        self._fill()
        self.reposition.emit()

    def _fill(self):
        n = len(self.matches)
        self.count.setText(f"{n} / {len(ENTRIES)}" if self.topic or self.search.text() else f"{n} 项")
        self.previous.setEnabled(self.pages.current()>1)
        self.next.setEnabled(self.pages.current()<self.pages.page_count())
        self.turn.setText(f"{self.pages.current()} / {self.pages.page_count()}")
        self._show_arrows()
        self.count.setToolTip(BY_TOPIC[self.topic].description if self.topic else "")
        first = (self.pages.current()-1)*len(self.tiles)
        last = min(first+len(self.tiles), n)
        self.interval.setText(f"第 {first+1}–{last} 项，共 {n} 项")
        for i,tile in enumerate(self.tiles,first):
            tile.bind(self.matches[i] if i<last else None)
        self.empty.setVisible(n==0)
        self.wall.setVisible(n>0)
        self.pages.setVisible(n>len(self.tiles))
        self._arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self):
        w = self.width()
        self._show_arrows()
        self.interval.setVisible(self.pages.page_count()>1 and w>=T("breakpoint.sm"))
        spacing = self.grid.spacing()
        base = T("layout.sidebar.w")-T("space.8")
        cols = max(1,min(6,(w+spacing)//(base+spacing)))
        card = min(T("layout.sidebar.w")+T("space.16"), (w+spacing)//cols-spacing)
        height = min(card//2,T("space.16")*2)+T("space.16")
        height += height%2
        count = sum(t.entry is not None for t in self.tiles)
        key = cols, height, count
        if key==self._geometry_key:
            return
        self._geometry_key = key
        for col in range(6):
            self.grid.setColumnStretch(col,int(col<cols))
        for i,tile in enumerate(self.tiles):
            self.grid.removeWidget(tile)
            if i<count:
                tile.setFixedHeight(height)
                self.grid.addWidget(tile,i//cols,i%cols)
        rows = (count+cols-1)//cols
        self.wall.setFixedHeight(max(0,rows*(height+spacing)-spacing))
