# -*- coding: utf-8 -*-
"""组合工作台的品牌栏、命令入口和分组导航。"""

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import __version__
from InstructionX_UIKit.components import IconButton
from InstructionX_UIKit.icons import get_icon, get_pixmap
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState

from .progress import caption, divider


# 使用同一份目录生成导航、树形列表和表格示例。
CATALOG = (
    ("常用组件", "Controls", (
        ("button", "按钮", "Button", "cursor-pointer"),
        ("slider", "滑杆", "Slider", "control-slider"),
        ("switch", "开关", "Switch", "switch-on"),
        ("progress", "进度", "Progress", "check-circle"),
    )),
    ("数据视图", "Data views", (
        ("tree", "树形列表", "Tree", "network"),
        ("grid", "数据表格", "DataGrid", "table"),
    )),
    ("高级组件", "Advanced", (
        ("charts", "图表", "Charts", "graph-up"),
        ("blueprint", "蓝图", "Blueprint", "cube"),
        ("editor", "代码编辑器", "CodeEditor", "code"),
    )),
)


class CatalogRow(QAbstractButton):
    """一行对应一个真实的键盘焦点和点击目标。"""

    def __init__(self, parent, text, icon):
        super().__init__(parent)
        self.symbol = icon
        self.setText(text)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(T("layout.control.h.md"))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        ThemeManager.instance().theme_changed.connect(self.update)

    def paintEvent(self, event):
        group = self.symbol == "folder"
        selected = self.isChecked() and not group
        side = T("space.4")
        height = self.height()
        accent = T("color.primary")
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(T("color.focus"))) if self.hasFocus() else Qt.NoPen)
            if selected or self.underMouse():
                p.setBrush(QColor(T("color.primary.subtle" if selected else "color.bg.muted")))
            if selected or self.underMouse() or self.hasFocus():
                p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5),
                                  T("radius.sm"), T("radius.sm"))
            if group:
                arrow = "nav-arrow-down" if self.isChecked() else "nav-arrow-right"
                p.drawPixmap(T("space.1"), (height - T("space.3")) // 2,
                             get_pixmap(arrow, T("space.3"), T("color.text.secondary")))
            left = T("space.5") if group else T("space.6") - T("space.05")
            color = accent if selected or group else T("color.text.secondary")
            p.drawPixmap(left, (height - side) // 2, get_pixmap(self.symbol, side, color))
            p.setPen(QColor(accent if selected else T("color.text.primary")))
            p.setFont(TokenState.instance().font("md", "semibold" if group or selected else "medium"))
            x = left + side + T("space.2")
            p.drawText(QRect(x, 0, self.width() - x, height),
                       Qt.AlignVCenter | Qt.AlignLeft, self.text())


class ComponentList(QScrollArea):
    chosen = Signal(str)

    def __init__(self, parent, en):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumWidth(T("layout.sidebar.w") - T("space.12") * 2)
        self.items = {}
        self.groups = []
        self.choices = QButtonGroup(self)
        body = QWidget(self)
        self.setWidget(body)
        layout = QVBoxLayout(body)
        pad = T("space.2")
        layout.setContentsMargins(pad, T("space.4") - T("space.05"), pad, T("space.6"))
        layout.setSpacing(T("space.1"))
        for index, (zh, english, group) in enumerate(CATALOG):
            if index:
                layout.addSpacing(T("layout.nav.pad_x"))
            folder = CatalogRow(body, english if en else zh, "folder")
            folder.setChecked(True)
            self.groups.append(folder)
            layout.addWidget(folder)
            for key, title, name, symbol in group:
                row = CatalogRow(body, name if en else title, symbol)
                row.setObjectName(key)
                self.choices.addButton(row)
                self.items[key] = row
                folder.toggled.connect(row.setVisible)
                layout.addWidget(row)
        self.choices.buttonClicked.connect(self._clicked)
        layout.addStretch()
        footer = QVBoxLayout()
        footer.setSpacing(T("space.2"))
        footer.setContentsMargins(pad, pad, pad, 0)
        footer.addWidget(divider(body))
        footer.addSpacing(pad)
        footer.addWidget(caption(body, "PySide6", weight="semibold"))
        version = __version__.replace("alpha-", "Alpha ")
        footer.addWidget(caption(body, version, "sm", "regular", "secondary"))
        layout.addLayout(footer)
        self.items["progress"].setChecked(True)
        ThemeManager.instance().theme_changed.connect(self._colors)
        self._colors()

    def _colors(self):
        self.setStyleSheet(f'QFrame[separator="true"] {{ background: {T("color.border")}; }}')

    def sizeHint(self):
        return QSize(186, self.widget().sizeHint().height())

    def _clicked(self, row):
        self.chosen.emit(row.objectName())


class CommandButton(QAbstractButton):
    """顶栏里的整块搜索区域均可打开命令面板。"""

    def __init__(self, parent, en):
        super().__init__(parent)
        self.setText("Find a command" if en else "查找命令")
        self._message = ""
        self._notice = QTimer(self, singleShot=True)
        self._notice.timeout.connect(self._clear)
        self.setAccessibleName(self.text())
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedHeight(T("layout.nav.row_h"))
        ThemeManager.instance().theme_changed.connect(self.update)

    def announce(self, text):
        self._message = text
        self._notice.start(1600)
        self.update()

    def _clear(self):
        self._message = ""
        self.update()

    def paintEvent(self, event):
        tokens = TokenState.instance()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor(T("color.bg.base")))
            border = "color.focus" if self.hasFocus() or self.underMouse() else "color.border"
            p.setPen(QColor(T(border)))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5),
                              T("radius.md"), T("radius.md"))
            color = T("color.text.secondary")
            side = T("font.lg")
            p.drawPixmap(T("space.3"), (self.height() - side) // 2,
                         get_pixmap("search", side, color))
            p.setPen(QColor(color))
            p.setFont(tokens.font("sm", "regular"))
            p.drawText(self.rect().adjusted(T("space.8") + T("space.1"), 0, -T("space.12"), 0),
                       Qt.AlignLeft | Qt.AlignVCenter, self._message or self.text())
            p.setFont(tokens.font("xs", "medium"))
            p.drawText(self.rect().adjusted(0, 0, -T("space.4"), 0),
                       Qt.AlignRight | Qt.AlignVCenter, "Ctrl  K")


class WorkbenchBar(QWidget):
    """用真实图标按钮控制工作区。窗口变窄时优先保留命令与面板操作。"""

    def __init__(self, parent, en):
        super().__init__(parent)
        self.en = en
        self.setFixedHeight(T("layout.topbar.h") - T("space.1"))
        self.command = CommandButton(self, en)
        self.tools = {}
        self.symbols = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, T("layout.nav.pad_x"), 0)
        row.setSpacing(T("layout.icon.gap"))
        row.addStretch()
        for key, symbol, title, english in (
            ("components", "layout-left", "组件列表", "Components"),
            ("code", "align-bottom-box", "Python 用法", "Python example"),
            ("inspector", "layout-right", "属性面板", "Properties"),
            ("theme", "moon-sat", "切换主题", "Switch theme"),
            ("settings", "settings", "工作区设置", "Workspace settings"),
        ):
            name = english if en else title
            button = IconButton(size="lg", parent=self, accessible_name=name)
            button.setObjectName("workspace-" + key)
            button.setToolTip(name)
            row.addWidget(button)
            self.tools[key] = button
            self.symbols[key] = symbol
        self.visible_panels = {"components", "code", "inspector"}
        ThemeManager.instance().theme_changed.connect(self.refresh_icons)
        self.refresh_icons()

    def refresh_icons(self):
        dark = ThemeManager.instance().effective_mode == "dark"
        self.symbols["theme"] = "sun-light" if dark else "moon-sat"
        for key, button in self.tools.items():
            tone = "primary" if key in self.visible_panels else "text.primary"
            button.setIcon(get_icon(self.symbols[key], T("space.4"), T("color." + tone)))
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = min(302, self.width() - 2 * (T("layout.sidebar.w") - T("space.6")))
        self.command.setGeometry((self.width() - width) // 2,
                                 (self.height() - self.command.height()) // 2,
                                 width, self.command.height())

    def paintEvent(self, event):
        tokens = TokenState.instance()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), QColor(T("color.bg.subtle")))
            p.setPen(QColor(T("color.border")))
            p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
            # 品牌标记按原始图形比例绘制，以便在两套主题和任意像素密度下着色。
            side = T("layout.control.h.sm")
            p.save()
            p.translate(T("space.4") - T("space.05"), (self.height() - side) / 2)
            p.scale(side / 360, side / 360)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T("color.primary")))
            for points in (((0, 0), (95, 0), (95, 360), (0, 360)),
                           ((115, 0), (360, 0), (260, 99), (115, 99)),
                           ((115, 117), (243, 117), (180, 180), (243, 243), (115, 243)),
                           ((115, 261), (260, 261), (360, 360), (115, 360))):
                p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
            p.restore()
            p.setPen(QColor(T("color.text.primary")))
            brand = tokens.font("title.md", "bold")
            brand.setLetterSpacing(brand.SpacingType.PercentageSpacing, 91)
            p.setFont(brand)
            left = T("space.12") - T("space.05")
            name = "InstructionX UIKit"
            p.drawText(self.rect().adjusted(left, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, name)
            x = left + p.fontMetrics().horizontalAdvance(name) + T("space.4")
            text = "Components" if self.en else "组件预览"
            p.setFont(tokens.font("md", "medium"))
            if x + p.fontMetrics().horizontalAdvance(text) + 2 * T("space.5") < self.command.x():
                p.setPen(QColor(T("color.border.strong")))
                p.drawLine(x, T("space.4"), x, self.height() - T("space.4"))
                p.setPen(QColor(T("color.text.secondary")))
                p.drawText(self.rect().adjusted(x + T("space.5"), 0, 0, 0),
                           Qt.AlignLeft | Qt.AlignVCenter, text)
