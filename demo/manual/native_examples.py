# -*- coding: utf-8 -*-
"""Qt 基础控件手册。每条示例单独运行，同组控件可在页面里对照操作。"""

from textwrap import indent


_GROUPS = (
    ("按钮", (
        ("QPushButton", "按压按钮", "单击按钮，通过 clicked 触发操作。",
         'control = QPushButton("保存")\ncontrol.clicked.connect(lambda: control.setText("已保存"))'),
        ("QToolButton", "工具按钮", "为工具按钮添加菜单，通过 triggered 获取选项。",
         'control = QToolButton()\ncontrol.setText("视图")\nmenu = QMenu(control)\n'
         'menu.addAction("列表")\nmenu.addAction("网格")\n'
         'menu.triggered.connect(lambda action: control.setText(action.text()))\n'
         'control.setMenu(menu)\ncontrol.setPopupMode(QToolButton.InstantPopup)'),
    )),
    ("文本输入", (
        ("QLineEdit", "单行文本", "输入文本后按回车，用 returnPressed 读取当前内容。",
         'control = QLineEdit()\ncontrol.setPlaceholderText("搜索")\n'
         'control.returnPressed.connect(lambda: print(control.text()))'),
        ("QTextEdit", "富文本", "编辑带格式的段落，用 toHtml() 或 toPlainText() 取得内容。",
         'control = QTextEdit()\ncontrol.setHtml("<b>开头</b> 和正文")\n'
         'control.textChanged.connect(lambda: print(control.toPlainText()))'),
        ("QPlainTextEdit", "纯文本", "逐行添加日志，用文档块数限制保留行数。",
         'control = QPlainTextEdit()\ncontrol.setMaximumBlockCount(500)\n'
         'control.appendPlainText("连接就绪")\ncontrol.appendPlainText("开始采集")'),
    )),
    ("数值、日期和快捷键", (
        ("QSpinBox", "整数选择", "通过上下键或步进按钮改变数值，设置范围和步长。",
         'control = QSpinBox()\ncontrol.setRange(0, 120)\ncontrol.setSingleStep(5)\n'
         'control.setValue(30)\ncontrol.valueChanged.connect(print)'),
        ("QDoubleSpinBox", "小数选择", "设置小数位数和步进值，监听 valueChanged。",
         'control = QDoubleSpinBox()\ncontrol.setDecimals(2)\ncontrol.setSingleStep(0.05)\n'
         'control.setValue(0.75)\ncontrol.valueChanged.connect(print)'),
        ("QKeySequenceEdit", "快捷键录制", "按下一组快捷键，读取完成后的组合键。",
         'control = QKeySequenceEdit()\n'
         'control.editingFinished.connect(lambda: print(control.keySequence().toString()))'),
        ("QDateEdit", "日期输入", "选中年、月或日并用方向键调整，也可开启日历弹窗。",
         'control = QDateEdit(QDate.currentDate())\ncontrol.setDisplayFormat("yyyy-MM-dd")\n'
         'control.setCalendarPopup(True)\ncontrol.dateChanged.connect(print)'),
        ("QTimeEdit", "时间输入", "按小时和分钟编辑时间，通过 timeChanged 读取 QTime。",
         'control = QTimeEdit(QTime.currentTime())\ncontrol.setDisplayFormat("HH:mm")\n'
         'control.timeChanged.connect(print)'),
        ("QDateTimeEdit", "日期时间", "在一个输入框里编辑日期和时间。",
         'control = QDateTimeEdit(QDateTime.currentDateTime())\n'
         'control.setDisplayFormat("yyyy-MM-dd HH:mm")\ncontrol.dateTimeChanged.connect(print)'),
    )),
    ("下拉选择", (
        ("QComboBox", "选项列表", "分开展示文字和存储值，切换后读取 currentData()。",
         'control = QComboBox()\ncontrol.addItem("紧凑", "sm")\ncontrol.addItem("标准", "md")\n'
         'control.currentIndexChanged.connect(lambda _: print(control.currentData()))'),
        ("QFontComboBox", "字体选择", "从已注册的字体中选择一个系列，读取 QFont。",
         'control = QFontComboBox()\ncontrol.currentFontChanged.connect(lambda font: print(font.family()))'),
    )),
    ("滑块和数值反馈", (
        ("QSlider", "数值滑块", "通过 valueChanged 显示读数。回到总览可对照进度条与表盘。",
         'control = QSlider(Qt.Horizontal)\ncontrol.setRange(0, 100)\n'
         'progress = QLabel("0")\nlayout.addWidget(progress)\n'
         'control.valueChanged.connect(progress.setNum)\ncontrol.setValue(40)'),
        ("QDial", "旋钮表盘", "旋转表盘或用方向键调节。页内示例额外自绘了扁平轨道，独立脚本展示 Qt 原生外观。",
         'control = QDial()\ncontrol.setRange(0, 100)\ncontrol.setNotchesVisible(True)\n'
         'control.valueChanged.connect(print)\n'
         'control.setValue(40)'),
        ("QProgressBar", "进度展示", "给定完成量和总量，用 %p% 显示百分比。",
         'control = QProgressBar()\ncontrol.setRange(0, 100)\ncontrol.setFormat("%p%")\n'
         'value = QSpinBox()\nvalue.setRange(0, 100)\nlayout.addWidget(value)\n'
         'value.valueChanged.connect(control.setValue)\nvalue.setValue(40)'),
        ("QLCDNumber", "数码显示", "选择位数和段码风格，调用 display() 设置读数。",
         'control = QLCDNumber(3)\ncontrol.setSegmentStyle(QLCDNumber.Flat)\n'
         'value = QSpinBox()\nvalue.setRange(0, 100)\nlayout.addWidget(value)\n'
         'value.valueChanged.connect(control.display)\nvalue.setValue(40)'),
    )),
    ("文本与日期展示", (
        ("QTextBrowser", "只读文本", "展示只读富文本，在当前程序处理内部链接。",
         'control = QTextBrowser()\ncontrol.setOpenLinks(False)\n'
         'control.setHtml(\'<a href="#detail">查看详情</a>\')\ncontrol.anchorClicked.connect(print)'),
        ("QCalendarWidget", "日期选择", "选中日期时读取新的 QDate，双击可触发 activated。",
         'control = QCalendarWidget()\ncontrol.setSelectedDate(QDate.currentDate())\n'
         'control.selectionChanged.connect(lambda: print(control.selectedDate()))'),
    )),
    ("容器", (
        ("QGroupBox", "分组框", "用可勾选分组统一控制内部选项的可用性。",
         'control = QGroupBox("声音")\ncontrol.setCheckable(True)\n'
         'content = QVBoxLayout(control)\ncontent.addWidget(QCheckBox("操作提示音"))'),
        ("QTabWidget", "选项卡", "为各页传入独立控件，监听 currentChanged。",
         'control = QTabWidget()\ncontrol.addTab(QLabel("摘要"), "概览")\n'
         'control.addTab(QLabel("详细参数"), "配置")\ncontrol.currentChanged.connect(print)'),
        ("QToolBox", "折叠工具箱", "用 addItem() 添加页面，调用 setCurrentIndex() 切换。",
         'control = QToolBox()\ncontrol.addItem(QLabel("色彩"), "外观")\n'
         'control.addItem(QLabel("按键"), "交互")\ncontrol.setCurrentIndex(1)'),
    )),
    ("数据视图", (
        ("QListWidget", "列表视图", "选择列表项并读取当前显示文字。",
         'control = QListWidget()\ncontrol.addItems(["草稿", "已发布"])\n'
         'control.currentTextChanged.connect(print)\ncontrol.setCurrentRow(0)'),
        ("QTreeWidget", "层级视图", "建立父子节点并展开树，单击时同时取得项目和列号。",
         'control = QTreeWidget()\ncontrol.setHeaderLabels(["目录"])\n'
         'root = QTreeWidgetItem(control, ["工程"])\nQTreeWidgetItem(root, ["文档"])\n'
         'control.expandAll()\ncontrol.itemClicked.connect(lambda item, column: print(item.text(column)))'),
        ("QTableWidget", "单元格表格", "用行、列索引写入内容，编辑后监听 cellChanged。",
         'control = QTableWidget(2, 2)\ncontrol.setHorizontalHeaderLabels(["任务", "状态"])\n'
         'control.setItem(0, 0, QTableWidgetItem("审阅"))\ncontrol.cellChanged.connect(print)'),
    )),
    ("窗口部件", (
        ("QMenuBar", "菜单栏", "在主窗口创建菜单并处理触发的动作。",
         'control = QMainWindow()\nmenu = control.menuBar()\nmenu.setNativeMenuBar(False)\n'
         'menu.addMenu("文件").addAction("新建")\nmenu.triggered.connect(lambda action: print(action.text()))'),
        ("QToolBar", "工具栏", "添加动作并在状态栏里反馈触发结果。",
         'control = QMainWindow()\nbar = QToolBar("文件", control)\ncontrol.addToolBar(bar)\n'
         'bar.addAction("保存")\nbar.actionTriggered.connect(lambda a: control.statusBar().showMessage(a.text()))'),
        ("QStatusBar", "状态栏", "设置常驻状态文字，也可给 showMessage 传入显示毫秒数。",
         'control = QMainWindow()\nstatus = control.statusBar()\nstatus.setSizeGripEnabled(False)\n'
         'status.showMessage("已就绪")'),
    )),
    ("标准对话框", (
        ("QMessageBox", "消息框", "点击打开消息框。使用当前窗口作为父级。",
         'QMessageBox.information(view, "提示", "操作完成")'),
        ("QFileDialog", "文件选择", "调用方根据返回路径决定后续操作，取消时路径为空。",
         'path, selected = QFileDialog.getOpenFileName(view, "选择文件")\nif path:\n    print(path)'),
        ("QColorDialog", "颜色选择", "用 isValid() 检查用户是否确认选色。",
         'color = QColorDialog.getColor(view.palette().highlight().color(), view)\n'
         'if color.isValid():\n    print(color.name())'),
        ("QFontDialog", "字体选择框", "确认后取得 QFont，取消时忽略返回的字体。",
         'ok, font = QFontDialog.getFont(view.font(), view, "选择字体")\nif ok:\n    print(font.family())'),
        ("QInputDialog", "输入框对话框", "用返回的确认标志区分取消操作和空文本。",
         'text, ok = QInputDialog.getText(view, "输入", "名称")\nif ok:\n    print(text)'),
    )),
)


def entries():
    for title, items in _GROUPS:
        for name, caption, summary, snippet in items:
            yield title, name, caption, summary, snippet


def section_index(group):
    return next(i for i, (label, _) in enumerate(_GROUPS) if label == group)


def source(entry, *, runnable=False):
    """推导示例用到的 Qt 类型，复制时只引入需要的名称。"""
    import ast
    from PySide6 import QtCore, QtWidgets
    code = entry.signature
    if entry.group == "标准对话框":
        code = ('def open_dialog():\n' + indent(code, "    ") +
                f'\n\n\ncontrol = QPushButton("{entry.title}")\ncontrol.clicked.connect(open_dialog)')
    code = "view = QWidget()\nlayout = QVBoxLayout(view)\n" + code + "\nlayout.addWidget(control)"
    names = {n.id for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Name) and n.id.startswith("Q")}
    if runnable:
        names.add("QApplication")
    imports = ""
    for module in (QtCore, QtWidgets):
        used = sorted(name for name in names if hasattr(module, name))
        if used:
            imports += f"from {module.__name__} import " + ", ".join(used) + "\n"
    if not runnable:
        return imports + "\n" + code
    return (imports + "from InstructionX_UIKit.theme import ThemeManager\n\n"
            "app = QApplication([])\nThemeManager.instance().apply(app)\n"
            + code + "\nview.resize(400, 280)\nview.show()\napp.exec()")
