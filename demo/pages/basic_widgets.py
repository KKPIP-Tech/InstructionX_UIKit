# -*- coding: utf-8 -*-
"""基础控件全家福：经全局 QSS 美化后的 Qt 原生控件总览。

覆盖按钮 / 输入 / 数字日期 / 下拉 / 滑块表盘 / 进度数码 / 文本显示 /
容器 / 数据视图 / 窗口部件，以及标准对话框（QMessageBox / QFileDialog /
QColorDialog / QFontDialog / QInputDialog）的触发按钮。亮 / 暗主题自动换肤。
"""

import math

from PySide6.QtCore import Qt, QDate, QTime, QDateTime, QEvent, QLocale, QPointF, QRectF
from PySide6.QtGui import QAction, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCalendarWidget,
    QColorDialog,
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDial,
    QDoubleSpinBox,
    QFileDialog,
    QFontComboBox,
    QFontDialog,
    QGroupBox,
    QHeaderView,
    QInputDialog,
    QKeySequenceEdit,
    QLCDNumber,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTextEdit,
    QTimeEdit,
    QToolBar,
    QToolBox,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from InstructionX_UIKit._draw import arc_points
from InstructionX_UIKit.theme import T, ThemeManager, set_property

from .common import Card, hint_label, make_page, row

__all__ = ["create_page"]


class _FlatDial(QDial):
    """扁平表盘。

    QSS 够不着 QDial：Qt 没有给它暴露任何可样式的子控件（无 ``::indicator``
    之类），裸 QDial 会退回 Fusion 原生绘制 —— 3D 径向渐变、硬黑描边、
    底部投影、纯灰指示点，和整套扁平令牌体系完全无关。

    这里自绘，把语言对齐到 Slider：中性凹面 + 灰色轨道 + 主色进度弧 +
    主色环指示点 + 居中数值。

    原生 QDial 的鼠标角度映射与这里的 270° 轨道不同。按同一圆心换算输入，
    直接取进度折线末点画手柄。按下、拖动预览和松手提交交给原生滑块状态。
    """

    #: 弧带宽度，与 Slider 的 lg 槽宽一致
    _TRACK = 6
    #: 指示点直径
    _KNOB = 10
    #: 指示点描边宽度
    _KNOB_RING = 2
    #: 弧带起点。Qt 角度自 3 点钟起、逆时针为正（Y 轴向下由 Qt 换算，
    #: 因此屏幕上角度递增看起来是逆时针）。225° 落在屏幕 7:30（左下），
    #: 正是常规表盘的最小值位；向顺时针扫 270°（Qt 跨度为负）后落在
    #: 4:30（右下），缺口自然留在正下方。
    _START = 225.0
    #: 弧带跨度（Qt 负值 = 屏幕上顺时针），底部留 90° 缺口
    _SPAN = -270.0
    #: 凹面到控件边缘的留白
    _INSET = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self._gap_end = None
        # 本组件的弧带有缺口，不做首尾相接，交给自己的角度换算
        self.setWrapping(False)
        self.setNotchesVisible(False)
        self.setRange(0, 100)
        ThemeManager.instance().theme_changed.connect(self.update)

    def _move_to(self, pos: QPointF) -> None:
        """点在缺口时吸附到最近端，连续拖过正下方时保持已到达的一端。"""
        delta = pos - QRectF(self.rect()).center()
        if math.hypot(delta.x(), delta.y()) < self._KNOB / 2:
            return  # 圆心没有方向，经过数值中心时不让微小抖动变成大幅跳转
        angle = math.degrees(math.atan2(-delta.y(), delta.x()))
        off = (self._START - angle) % 360.0
        span = abs(self._SPAN)
        if off > span:
            if self._gap_end is None:
                self._gap_end = 1.0 if off - span <= 360.0 - off else 0.0
            frac = self._gap_end
        else:
            self._gap_end = None
            frac = off / span
        if self.invertedAppearance():
            frac = 1.0 - frac
        extent = self.maximum() - self.minimum()
        step = self.singleStep() or 1
        raw = frac * extent
        offset = round(raw / step) * step
        # 最后一格可能短于步长，最大值仍需可达。
        if extent - raw < abs(offset - raw):
            offset = extent
        self.setSliderPosition(self.minimum() + offset)

    # -- 接管鼠标：与 paintEvent 共用 _START / _SPAN ------------------------

    def mousePressEvent(self, event):  # noqa: N802 - Qt 回调
        if event.button() == Qt.LeftButton:
            self._gap_end = None
            self.setSliderDown(True)
            self._move_to(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt 回调
        if self.isSliderDown() and event.buttons() & Qt.LeftButton:
            self._move_to(event.position())
            event.accept()
            return
        event.ignore()

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt 回调
        if event.button() == Qt.LeftButton:
            if self.isSliderDown():
                self._move_to(event.position())
                self.setSliderDown(False)
            event.accept()
            return
        event.ignore()

    def event(self, event):
        if event.type() in (QEvent.Hide, QEvent.UngrabMouse, QEvent.WindowDeactivate,
                            QEvent.EnabledChange) and self.isSliderDown():
            if not self.hasTracking():
                self.setSliderPosition(self.value())
            self.setSliderDown(False)
        return super().event(event)

    def paintEvent(self, event):  # noqa: N802 - Qt 回调
        side = min(self.width(), self.height())
        m = self._INSET
        if side <= 2 * m + self._TRACK:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        box = QRectF(0, 0, side - 2 * m, side - 2 * m)
        box.moveCenter(QRectF(self.rect()).center())
        # 描边以路径为中心向两侧各扩 _TRACK/2，所以弧带的中心线
        # 落在 inner 上，而不是 box 上 —— 指示点必须用这个半径。
        inner = box.adjusted(self._TRACK / 2, self._TRACK / 2,
                             -self._TRACK / 2, -self._TRACK / 2)
        active = QColor(T("color.primary" if self.isEnabled() else "color.text.disabled"))
        if self.hasFocus() and self.isEnabled():
            p.setPen(QColor(T("color.focus")))
            gap = T("space.1")
            p.drawEllipse(box.adjusted(-gap, -gap, gap, gap))

        # 凹面
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T("color.bg.muted")))
        p.drawEllipse(box)

        # 未填充轨道。这里不能用 bg.elevated：亮色下它与卡片底色 bg.base
        # 同为 #FFFFFF，暗色下又比凹面 bg.muted 更暗，两个主题方向相反，
        # 回拨时轨道既不与凹面区分也不与背景区分。border.strong 在两个
        # 主题里都是中灰，与凹面、卡片底色都拉得开。
        # 整条折线一次描边，避免每段的平笔帽在转角处露出底色。
        p.setPen(QPen(QColor(T("color.border.strong")), self._TRACK,
                      Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(x, y) for x, y in arc_points(inner, self._START, self._SPAN)])

        value = self.sliderPosition()
        rng = max(1, self.maximum() - self.minimum())
        frac = (value - self.minimum()) / rng
        if self.invertedAppearance():
            frac = 1.0 - frac
        progress = arc_points(inner, self._START, self._SPAN * frac)
        if frac > 0:
            p.setPen(QPen(active, self._TRACK, Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(x, y) for x, y in progress])

        # 居中数值
        p.setPen(QColor(T("color.text.primary" if self.isEnabled() else "color.text.disabled")))
        p.drawText(box, Qt.AlignCenter, str(value))

        kx, ky = progress[-1]
        # 圆环填主色、描边用凹面色：圆环坐在**亮蓝弧**末端，不是滑块那种灰槽上。
        # 试过「白/近黑填充 + 主色描边」——亮色好看，但暗色下 on.primary 近黑、
        # bg.elevated 深灰，压在亮蓝弧上读起来像弧被挖了个洞。
        # 反过来「主色填充 + 凹面描边」在两个主题下都读作弧上的一个节点。
        p.setPen(QPen(QColor(T("color.bg.muted")), self._KNOB_RING))
        p.setBrush(active)
        p.drawEllipse(QRectF(kx - self._KNOB / 2, ky - self._KNOB / 2,
                             self._KNOB, self._KNOB))
        p.end()


class _NativeSection(Card):
    """单项和总览复用原控件，只切换它们所在的行与可见范围。"""

    def __init__(self, title):
        super().__init__(title)
        self.controls = {}
        self.feedback = None
        self._lines = []
        self._value_input = None
        self._readout = None

    def add_row(self, *widgets, dialogs=False):
        line = row(*widgets)
        self.layout().addWidget(line)
        self._lines.append((line, widgets))
        for widget in widgets:
            name = widget.text() if dialogs else type(widget).__name__
            if isinstance(widget, QDial):
                name = "QDial"
            self.controls.setdefault(name, []).append(widget)

    def bind_value(self, dial):
        # 进度和数码显示没有交互输入。单独查看时给它们配一个宿主侧的数值输入。
        self._value_input = QSpinBox(self)
        self._value_input.setAccessibleName("设置演示数值")
        self._value_input.setRange(dial.minimum(), dial.maximum())
        self._value_input.setValue(dial.value())
        self._value_input.valueChanged.connect(dial.setValue)
        dial.valueChanged.connect(self._value_input.setValue)
        dial.rangeChanged.connect(self._value_input.setRange)
        self._readout = hint_label(str(dial.value()))
        dial.valueChanged.connect(self._readout.setNum)
        self.layout().addWidget(self._value_input, 0, Qt.AlignLeft)
        self.layout().addWidget(self._readout)
        self._value_input.hide()
        self._readout.hide()

    def focus_example(self, entry=None):
        self.section_heading.setText(entry.label if entry else self.section_title)
        if self.feedback:
            self.feedback.clear()
        name = entry.name if entry else ""
        selected = self.controls.get(name, ())
        for line, children in self._lines:
            shown = not entry or any(widget in selected for widget in children)
            line.setVisible(shown)
            for widget in children:
                widget.setVisible(not entry or widget in selected)
        if not self._lines:
            # 菜单栏、工具栏和状态栏需要可用的窗口宿主。
            for key, widgets in self.controls.items():
                for widget in widgets:
                    widget.setVisible(not entry or key == name)
        if self._value_input:
            self._value_input.setVisible(name in ("QProgressBar", "QLCDNumber"))
            self._readout.setVisible(name == "QSlider")


def _buttons_section():
    box = _NativeSection("按钮（QPushButton / QToolButton）")
    box.feedback = feedback = hint_label("", role="secondary")
    buttons = (
        QPushButton("默认按钮"),
        _v("主要按钮", "primary"),
        _v("危险按钮", "danger"),
        _v("禁用按钮", None, False))
    box.add_row(*buttons)
    tb1 = QToolButton()
    tb1.setText("工具按钮")
    tb2 = QToolButton()
    tb2.setText("带菜单")
    tb2.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
    menu = QMenu(tb2)
    menu.addAction("菜单项一")
    menu.addAction("菜单项二")
    tb2.setMenu(menu)
    for button in (*buttons, tb1, tb2):
        button.clicked.connect(
            lambda checked=False, text=button.text(): feedback.setText(f"已点击「{text}」"))
    menu.triggered.connect(lambda action: feedback.setText(f"已选择「{action.text()}」"))
    # 默认 QToolButton 是无边框工具型（仅 hover 显形）；演示页给 default 变体，
    # 让它与上方 QPushButton 行形成可比的按钮外观。
    set_property(tb1, "variant", "default")
    set_property(tb2, "variant", "default")
    # 显式挂 md 档：QToolButton 走内容自适应高度（实测 32px），
    # 与同区块 QPushButton 的 28px 不齐；统一档位后两行按钮同高。
    set_property(tb1, "size", "md")
    set_property(tb2, "size", "md")
    # 菜单按钮占 20px，按钮太窄时文字会被压到下拉箭头下面
    tb2.setMinimumWidth(112)
    box.add_row(tb1, tb2)
    box.layout().addWidget(feedback)
    return box


def _v(text, variant, enabled=True):
    b = QPushButton(text)
    if variant:
        set_property(b, "variant", variant)
    b.setEnabled(enabled)
    return b


def _text_inputs_section():
    box = _NativeSection("文本输入（QLineEdit / QTextEdit / QPlainTextEdit）")
    le = QLineEdit("单行输入框")
    le.setMinimumWidth(200)
    placeholder = QLineEdit()
    placeholder.setPlaceholderText("placeholder 占位")
    box.add_row(le, placeholder)
    te = QTextEdit("QTextEdit 富文本编辑：支持 <b>加粗</b> 与 <i>斜体</i>。")
    te.setFixedHeight(90)
    pe = QPlainTextEdit("QPlainTextEdit 纯文本编辑：\n第二行内容。")
    pe.setFixedHeight(90)
    box.add_row(te, pe)
    return box


def _number_date_section():
    box = _NativeSection("数字 / 日期时间（QSpinBox / QDoubleSpinBox / QDate* / QKeySequenceEdit）")
    kse = QKeySequenceEdit()
    # QKeySequenceEdit 既没有 setPlaceholderText() 也没有 lineEdit()，
    # 占位符只能落到它内部的 QLineEdit 上（对象名 qt_keysequenceedit_lineedit）。
    # 不这么设的话 Qt 会画自己的英文 "Press shortcut"，和整页中文排版不一致。
    _kse_edit = kse.findChild(QLineEdit)
    if _kse_edit is not None:
        _kse_edit.setPlaceholderText("按快捷键…")
    box.add_row(QSpinBox(value=42), QDoubleSpinBox(value=3.14), kse)
    # 原生控件默认走 Qt 的 M/d/yy 格式，中文界面里显示成 "6 10 2026"，
    # 与页面上其它日期文案完全不是一个语言，显式指定为 ISO 顺序。
    d_e = QDateEdit(QDate.currentDate())
    d_e.setDisplayFormat("yyyy-MM-dd")
    d_e.setCalendarPopup(True)
    t_e = QTimeEdit(QTime.currentTime())
    t_e.setDisplayFormat("HH:mm")
    dt_e = QDateTimeEdit(QDateTime.currentDateTime())
    dt_e.setDisplayFormat("yyyy-MM-dd HH:mm")
    box.add_row(d_e, t_e, dt_e)
    return box


def _combo_section():
    box = _NativeSection("下拉选择（QComboBox / QFontComboBox）")
    cb = QComboBox()
    cb.addItems(["选项一", "选项二", "选项三"])
    fcb = QFontComboBox()
    fcb.setMinimumWidth(200)
    box.add_row(cb, fcb)
    return box


def _slider_dial_section():
    box = _NativeSection("滑块 / 表盘 / 进度 / 数码（QSlider / QDial / QProgressBar / QLCDNumber）")
    sl = QSlider(Qt.Horizontal)
    sl.setAccessibleName("演示数值滑块")
    sl.setMinimumWidth(240)
    dial = _FlatDial()
    dial.setAccessibleName("演示数值表盘")
    box.add_row(sl, dial)
    pb = QProgressBar()
    # 为百分比列多留出空间，使实际填充轨道和上面的滑块对齐。
    pb.setMinimumWidth(sl.minimumWidth() + T("space.12"))
    pb.setFormat("%p%")
    set_property(pb, "uikProgressInfo", "outside")
    lcd = QLCDNumber(3)
    lcd.setSegmentStyle(QLCDNumber.Flat)
    lcd.setFixedSize(T("space.16") + T("space.4"), T("space.12"))
    box.add_row(pb, lcd)
    # 演示页共用一个取值，拖动任一输入都能对照手柄、弧线、进度与读数。
    sl.setRange(dial.minimum(), dial.maximum())
    dial.rangeChanged.connect(sl.setRange)
    dial.rangeChanged.connect(pb.setRange)
    sl.valueChanged.connect(dial.setValue)
    dial.valueChanged.connect(sl.setValue)
    dial.valueChanged.connect(pb.setValue)
    dial.valueChanged.connect(lcd.display)
    dial.setValue(40)
    box.bind_value(dial)
    return box


def _display_section():
    box = _NativeSection("文本显示 / 日历（QTextBrowser / QCalendarWidget）")
    tb = QTextBrowser()
    tb.setHtml("<h4>QTextBrowser</h4><p>只读富文本浏览器，支持链接与锚点。</p>"
               "<ul><li>项目一</li><li>项目二</li></ul>")
    tb.setFixedHeight(180)
    tb.setMinimumWidth(300)
    cal = QCalendarWidget()
    # 日历默认走 Qt 的系统区域设置，月份与星期会渲染成 "October" / "Mon"。
    # 整页是中文排版，这里显式指定中文区域，避免语言混杂。
    cal.setLocale(QLocale(QLocale.Language.Chinese, QLocale.Country.China))
    cal.setFixedSize(360, 260)
    box.add_row(tb, cal)
    return box


def _container_section():
    box = _NativeSection("容器（QGroupBox / QTabWidget / QToolBox）")
    gb = QGroupBox("分组框")
    gb.setCheckable(True)
    gl = QVBoxLayout(gb)
    gl.addWidget(QLabel("QGroupBox 内的内容"))
    gl.addWidget(QPushButton("按钮"))
    tabs = QTabWidget()
    for name in ("标签一", "标签二", "标签三"):
        tabs.addTab(QLabel(f"{name} 内容", alignment=Qt.AlignCenter), name)
    tabs.setFixedHeight(150)
    toolbox = QToolBox()
    toolbox.addItem(QLabel("抽屉一内容", alignment=Qt.AlignCenter), "抽屉一")
    toolbox.addItem(QLabel("抽屉二内容", alignment=Qt.AlignCenter), "抽屉二")
    toolbox.setFixedHeight(150)
    # 竖排 QToolBox 的工具按钮列右缘是 Qt 原生斜切（QSS 改不掉）。
    # 给足宽度让斜边落在边框位置，看起来像刻意的收口而不是渲染破口。
    toolbox.setFixedWidth(208)
    box.add_row(gb, tabs, toolbox)
    return box


def _views_section():
    box = _NativeSection("数据视图（QListWidget / QTreeWidget / QTableWidget）")
    lw = QListWidget()
    lw.addItems(["列表项 一", "列表项 二", "列表项 三", "列表项 四"])
    lw.setCurrentRow(1)
    tree = QTreeWidget()
    tree.setHeaderLabels(["名称", "值"])
    for i in range(3):
        it = QTreeWidgetItem([f"节点 {i + 1}", str(i)])
        it.addChild(QTreeWidgetItem([f"子节点 {i + 1}.1", "x"]))
        tree.addTopLevelItem(it)
    tree.expandAll()
    # 首列默认按内容均分，"子节点 1.1" 被挤成 "子…"。给首列明确宽度。
    tree.setColumnWidth(0, 132)
    table = QTableWidget(3, 3)
    table.setHorizontalHeaderLabels(["列一", "列二", "列三"])
    for r in range(3):
        for c in range(3):
            table.setItem(r, c, QTableWidgetItem(f"{r + 1},{c + 1}"))
    # 行号表头会挤走一列宽度，3 列内容放不下时还会冒出横竖滚动条
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    # 树的首列必须用显式宽度：Stretch 会把它均分给两列，
    # "子节点 1.1" 仍会被挤成 "子节…"
    tree.header().setSectionResizeMode(QHeaderView.Interactive)
    tree.setColumnWidth(0, 132)
    for w in (lw, tree, table):
        w.setFixedSize(240, 190)
    # 树有 3 组父子共 6 行 + 表头，190px 装不下，最后一行会被切掉并冒出滚动条
    tree.setFixedHeight(232)
    box.add_row(lw, tree, table)
    return box


def _window_parts_section():
    box = _NativeSection("窗口部件（QMenuBar / QToolBar / QStatusBar）")
    win = QMainWindow()
    mb = win.menuBar()
    mb.setNativeMenuBar(False)
    m_file = mb.addMenu("文件")
    m_file.addAction("新建")
    m_file.addAction("打开")
    m_edit = mb.addMenu("编辑")
    m_edit.addAction("撤销")
    tb = QToolBar("主工具栏")
    tb.addAction(QAction("新建", win))
    tb.addAction(QAction("保存", win))
    tb.addSeparator()
    tb.addAction(QAction("帮助", win))
    win.addToolBar(tb)
    win.setCentralWidget(QLabel("中央内容区", alignment=Qt.AlignCenter))
    # 复用主窗口的状态栏，避免替换后旧实例在延迟销毁前仍留在子控件树中。
    sb = win.statusBar()
    # 右下角点状抓手由 QStatusBar 自己绘制，QSS 压不住，直接用 API 关掉
    sb.setSizeGripEnabled(False)
    sb.showMessage("就绪")

    def show_action(action):
        text = f"已触发「{action.text()}」"
        sb.showMessage(text)
        win.centralWidget().setText(text)

    mb.triggered.connect(show_action)
    tb.actionTriggered.connect(show_action)
    box.controls = {"QMenuBar": [mb], "QToolBar": [tb], "QStatusBar": [sb]}
    win.setFixedHeight(240)
    box.layout().addWidget(win)
    return box


def _dialogs_section(page):
    box = _NativeSection("标准对话框（点击触发）")

    def _msg():
        QMessageBox.information(page, "QMessageBox", "这是 QMessageBox 信息对话框。")

    def _file():
        QFileDialog.getOpenFileName(page, "QFileDialog 选择文件")

    def _color():
        QColorDialog.getColor(QColor(T("color.primary")), page, "QColorDialog 选择颜色")

    def _font():
        QFontDialog.getFont(page.font(), page, "QFontDialog 选择字体")

    def _input():
        QInputDialog.getText(page, "QInputDialog", "请输入文本：")

    btns = []
    for text, fn in (("QMessageBox", _msg), ("QFileDialog", _file),
                     ("QColorDialog", _color), ("QFontDialog", _font),
                     ("QInputDialog", _input)):
        b = QPushButton(text)
        b.clicked.connect(fn)
        btns.append(b)
    box.add_row(*btns, dialogs=True)
    box.layout().addWidget(hint_label("点击按钮弹出对应的标准对话框。", role="tertiary"))
    return box


def create_page() -> QWidget:
    sections = [
        _buttons_section(),
        _text_inputs_section(),
        _number_date_section(),
        _combo_section(),
        _slider_dial_section(),
        _display_section(),
        _container_section(),
        _views_section(),
        _window_parts_section(),
    ]
    page = make_page(
        "基础控件",
        "查看 UIKit 主题在 Qt 原生控件上的效果。选择一个控件试用，或返回总览对照同组控件。",
        sections)
    # 对话框 section 需要页面作为 parent，最后追加
    content = page.widget()
    content.layout().insertWidget(
        content.layout().count() - 1, _dialogs_section(content))
    return page
