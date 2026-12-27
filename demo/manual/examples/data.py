# -*- coding: utf-8 -*-
"""模型、日志、进度和时间区间。数据由各个示例的宿主维护。"""


def trace_waterfall():
    """按时间区间对比调用的父子关系、并行度和失败位置。

    先定位失败步骤，再取消定位。点击追加记录，查看末尾的新区间和统计变化。

    在 GUI 线程用 append_spans() 追加已有开始和结束时间的记录。保持 span_id 唯一，后续批次可以引用已有父项。
    """
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, TraceSpan, TraceWaterfall

    window = QWidget()
    layout = QVBoxLayout(window)
    tools = QHBoxLayout()
    layout.addLayout(tools)
    trace = TraceWaterfall([
        TraceSpan("load", "载入", 0, 2),
        TraceSpan("check", "校验", 0.4, 1.8, parent_id="load", status="failed"),
    ])
    layout.addWidget(trace)
    locate = Button("定位失败步骤")
    cancel = Button("取消定位")
    append = Button("追加记录")
    for action in (locate, cancel, append):
        tools.addWidget(action)

    def received():
        index = len(trace.spans())
        start = trace.duration()
        trace.append_span(TraceSpan(str(index), "重试", start, start + 1), follow=True)

    locate.clicked.connect(lambda: trace.reveal_span("check", highlight=True))
    cancel.clicked.connect(trace.clear_highlights)
    append.clicked.connect(received)
    window.resize(820, 420)
    return window


def data_grid():
    """把可编辑的表格视图连接到独立的数据模型。

    双击负责人单元格修改名称，再试着修改只读的任务列。选中多个单元格后复制。

    DataColumn 决定编辑权限。把模型挂在视图或宿主下保持其生命周期，列宽和冻结列由视图管理。
    """
    from InstructionX_UIKit import DataColumn, DataModel
    from InstructionX_UIKit.components import DataGrid

    grid = DataGrid()
    model = DataModel([
        DataColumn("item", "任务"), DataColumn("owner", "负责人", editable=True),
    ], [{"item": "设计", "owner": "林岚"}, {"item": "验证", "owner": "陈舟"}], parent=grid)
    grid.set_model(model)
    grid.set_frozen_columns([0])
    grid.resize(440, 240)
    return grid


def tree_table():
    """用多列表格显示可以逐级展开的树结构。

    收起和展开项目，查看每个节点右侧的状态列。

    需要恢复展开位置时，在稳定的用户角色中保存节点标识，再用同一角色读取和恢复 expansion_state()。
    """
    from PySide6.QtGui import QStandardItem, QStandardItemModel
    from InstructionX_UIKit.components import TreeTable

    tree = TreeTable()
    model = QStandardItemModel(tree)
    model.setHorizontalHeaderLabels(["项目", "状态"])
    root = QStandardItem("客户端")
    model.appendRow([root, QStandardItem("进行中")])
    root.appendRow([QStandardItem("界面"), QStandardItem("已完成")])
    tree.set_model(model)
    tree.expandAll()
    tree.resize(480, 240)
    return tree


def filter_panel():
    """让筛选输入框与表格共享一个过滤代理模型。

    输入“同步”缩小结果，再清空输入，检查源数据是否完整恢复。

    将代理设为表格模型，源模型交给代理。通过 set_filter_columns() 指定参与匹配的列，避免修改源数据。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit import DataFilterProxyModel, DataModel
    from InstructionX_UIKit.components import DataGrid, FilterPanel

    view = QWidget()
    column = QVBoxLayout(view)
    source = DataModel(["任务"], [{"任务": "同步"}, {"任务": "归档"}], parent=view)
    proxy = DataFilterProxyModel(view)
    proxy.setSourceModel(source)
    filters = FilterPanel(proxy, placeholder="按任务筛选")
    filters.set_filter_columns([0])
    column.addWidget(filters)
    column.addWidget(DataGrid(model=proxy))
    view.resize(400, 300)
    return view


def property_grid():
    """在属性表中为不同类型的值提供合适的编辑器。

    编辑标题并切换启用状态，再尝试编辑只读的编号。

    使用 property_id 将 property_changed 的变化写回对象。需要自定义输入方式时向 PropertyEntry 提供 PropertyEditorSpec。
    """
    from InstructionX_UIKit.components import PropertyEntry, PropertyGrid

    grid = PropertyGrid([
        PropertyEntry("id", "编号", "P-03", editable=False),
        PropertyEntry("title", "标题", "概览", group="内容"),
        PropertyEntry("enabled", "启用", True, group="交互"),
    ])
    grid.resize(420, 260)
    return grid


def data_inspector():
    """把选中记录的元数据放入带标题的检查器。

    修改负责人后点击查看当前值，检查修改是否已反映到导出文本中。

    主视图切换记录时调用 set_entries()。export_entries() 提供文本，保存位置和数据脱敏由应用决定。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, DataInspector, PropertyEntry, TextArea

    view = QWidget()
    column = QVBoxLayout(view)
    inspector = DataInspector([PropertyEntry("owner", "负责人", "林岚")], title="交付信息")
    preview = Button("查看当前值")
    text = TextArea()
    text.setReadOnly(True)
    preview.clicked.connect(lambda: text.setPlainText(inspector.export_entries(",")))
    for part in [inspector, preview, text]:
        column.addWidget(part)
    view.resize(420, 320)
    return view


def log_viewer():
    """按批次接收日志，限制保留行数并允许随时过滤。

    输入“警告”查看筛选结果。清空筛选，再追加日志，观察滚动位置。

    通过 max_lines 设置内存边界。高频输入先在应用层分批，再在 GUI 线程调用 append_lines()。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, LineEdit, LogViewer

    view = QWidget()
    column = QVBoxLayout(view)
    search = LineEdit(placeholder="筛选日志", clearable=True)
    log = LogViewer(max_lines=100)
    log.append_lines(["信息  开始检查", "警告  待补充标题"])
    log.set_auto_scroll(True)
    search.textChanged.connect(log.set_filter_text)
    append = Button("追加日志")
    append.clicked.connect(lambda: log.append_line("信息  检查完成"))
    for part in [search, log, append]:
        column.addWidget(part)
    view.resize(520, 280)
    return view


def task_panel():
    """用稳定的任务标识增量更新状态、进度和说明。

    点击完成导出，检查进度和状态文字同时更新，同一任务只显示一次。

    upsert_task() 可新增或替换。update_task() 只更新已存在的任务，进度采用 0 到 100 的整数。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, TaskItem, TaskPanel

    view = QWidget()
    column = QVBoxLayout(view)
    tasks = TaskPanel(max_tasks=20)
    tasks.set_status_labels({"running": "进行中", "success": "已完成"})
    tasks.upsert_task(TaskItem("export", "导出文件", status="running", progress=42))
    done = Button("完成导出")
    done.clicked.connect(lambda: tasks.update_task("export", status="success", progress=100))
    column.addWidget(tasks)
    column.addWidget(done)
    view.resize(460, 220)
    return view


def dot_flow():
    """把多步骤流程显示为折叠历史或横向时间线，并实时更新当前进度。

    拖动进度滑块，展开上方的历史，再切换到横向时间线。观察两种展示是否保留相同步骤。

    set_progress() 只改变当前步骤的 0 到 1 进度。宿主确认本步完成后调用 advance()，全部结束后调用 finish()。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import DotFlow, SegmentedControl, Slider

    view = QWidget()
    column = QVBoxLayout(view)
    mode = SegmentedControl(["堆叠", "时间线"])
    flow = DotFlow(["准备", "下载", "解压", "校验", "写入", "结束"])
    flow.set_step(4, progress=0.35, message="正在写入")
    slider = Slider(value=35)
    slider.valueChanged.connect(lambda value: flow.set_progress(value / 100))
    mode.currentChanged.connect(
        lambda index: flow.set_presentation("timeline" if index else "stack")
    )
    for part in [mode, flow, slider]:
        column.addWidget(part)
    view.resize(680, 460)
    return view
