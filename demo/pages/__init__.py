# -*- coding: utf-8 -*-
"""Demo 演示页包：统一导航注册表。

``NAV`` 为有序结构：``[(分类键, 分类标题, [(页面键, 页面标题, 页面工厂), ...]), ...]``。
每个页面工厂遵循 ``create_page() -> QWidget`` 约定（返回一个完整演示页）。
MainWindow 依据 ``NAV`` 构建左侧导航树并懒加载右侧页面。

除布局页（页面内已含「用法」分区）外，本模块在页面工厂外包一层
``_with_usage``：按页面键在页面顶部注入「用法」代码标签
（单行灰字等宽样式），展示该组件 / 动画的最小 Kit 调用示例，
开发者看 Demo 即可学会用法。
"""

from . import (
    activity,
    anim_painted,
    anim_property,
    basic_widgets,
    blueprint,
    charts,
    code_editor,
    data_views,
    desktop_contributions,
    display,
    docking,
    dot_flow,
    feedback,
    icon_library,
    inputs,
    layouts,
    line_primitive,
    showcase_workbench,
    tokens,
    trace_waterfall,
    workspaces,
)
from .common import usage_section

#: 相对 dev 新增的公开界面类。只标记独立示例，避免把组合工作台重复计数。
NEW_COMPONENTS = {
    "dot_flow": "DotFlow",
    "attachment_composer": "AttachmentComposer",
    "trace_waterfall": "TraceWaterfall",
    "hold_to_button": "HoldToButton",
    "data_grid": "DataGrid",
    "tree_table": "TreeTable",
    "property_grid": "PropertyGrid",
    "filter_panel": "FilterPanel",
    "data_inspector": "DataInspector",
    "log_viewer": "LogViewer",
    "task_panel": "TaskPanel",
    "workspace_view": "WorkspaceView",
    "dock_manager": "DockManager",
    "auto_hide_dock": "AutoHideDockWidget",
    "missing_dock": "MissingDockPanel",
    "tab_workspace": "TabWorkspace",
    "bottom_panel": "BottomPanel",
    "floating_panel": "FloatingPanel",
    "command_palette": "CommandPalette",
    "json_editor": "JsonEditor",
    "markdown_editor": "MarkdownEditor",
    "line_primitive": "LinePrimitiveView",
}

#: 保留原有中文导航标题，同时支持按公开类名查找。
PAGE_CLASSES = {
    **NEW_COMPONENTS,
    "charts": "ChartWidget",
    "blueprint": "BlueprintCanvas",
    "code_editor": "CodeEditor",
}

#: 页面键 -> 最小调用示例（注入到页面顶部「用法」分区；布局页自带用法，不在此列）
USAGE = {
    "dot_flow": 'from InstructionX_UIKit.components import DotFlow\nflow = DotFlow(steps)  # 步骤、进度和日志由调用方提供\nflow.set_step(0, message="准备中")\nflow.set_progress(0.6, elapsed=1.2)  # 当前步骤实时进度\n# flow.set_history_expanded(True)  # 超过 3 条完成记录时可展开\nflow.set_presentation("timeline")  # 切换为横向时间线',
    "attachment_composer": 'from InstructionX_UIKit.components import Attachment, AttachmentComposer, Button\neditor = AttachmentComposer(presentation="cards", placeholder="请输入说明")\neditor.set_tool_widget("add", Button("添加附件"))\neditor.add_attachments([Attachment("a", "说明.pdf", tag="PDF")])\neditor.submitted.connect(handle_draft)',
    "trace_waterfall": 'from InstructionX_UIKit.components import TraceSpan, TraceWaterfall\nview = TraceWaterfall(spans, title="调用记录")  # spans 由调用方提供\n# view.append_spans(next_batch)  # 宿主收到新记录时追加\nview.replay()\n# view.reveal_span(span_id, highlight=True)  # 关闭详情时解除高亮',
    "hold_to_button": 'from InstructionX_UIKit.components import HoldToButton\nconfirm = HoldToButton("按住发布", color="success",\n                       holding_text="准备发布 · {percent}%", done_text="已确认发布")\nconfirm.confirmed.connect(on_confirm)',
    # -- 设计令牌 / 基础 --------------------------------------------------
    "tokens": 'from InstructionX_UIKit.theme import T, ThemeManager\nfocus_color = T("color.focus")  # 焦点色可独立于主色设置',
    "icon_library": 'from InstructionX_UIKit import get_icon, search_icons  # get_icon("home", size=24, stroke_width=1.5)',
    "basic_widgets": 'from InstructionX_UIKit.components import Button, LineEdit, CheckBox  # 标准控件换肤',
    "charts": 'from InstructionX_UIKit.charts import ChartWidget\nchart = ChartWidget()\nchart.set_option({"calendar": {"year": year, "cellSize": 18, "wrap": True},\n                  "series": [{"type": "heatmap", "coordinateSystem": "calendar",\n                              "data": daily_values}]})\n\n# 调用方按系列名写入最新窗口，目标不存在时返回 False\n# latest_values 由调用方提供，缺测处可用 None 表示断点\nlive = ChartWidget()\nlive.set_option({"series": [{"type": "line", "name": "信号", "data": []}]})\nupdated = live.set_stream_data(latest_values, series="信号")',
    "blueprint": 'from InstructionX_UIKit.blueprint import BlueprintGraph, BlueprintCanvas\ngraph = BlueprintGraph()\ncanvas = BlueprintCanvas(graph)\ncanvas.selection_changed.connect(lambda ids: update_selection(ids, canvas.selected_edges()))\ncanvas.selection_settled.connect(update_form)  # 拖动选中时优先等落点提交后更新属性\ncanvas.node_rename_requested.connect(edit_title)\ncanvas.node_properties_requested.connect(show_properties)\ncanvas.snap_nodes(canvas.visible_grid_size())\n# 大图可在适应视图后按批准备，宿主在 GUI 线程分次调用 next(batches, None)\nbatches = canvas.iter_prepare_view(batch_size=32)\n# 批量删除可由 graph.remove_items(node_ids=ids, edge_ids=edges) 一次提交\n# 宿主添加节点后，调用 graph.reconnect_edge(edge.id, to_node=target.id, to_pin="in")',
    "line_primitive": 'from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView\nview = LinePrimitiveView()\nview.set_data(values)\nview.set_visible_range(0, len(values))\nview.update_data(start, replacement)  # 等长替换，不改变可见区间',
    # -- 组件 · 输入 ------------------------------------------------------
    "button": 'button = Button("确定", variant="primary", size="md")\nbutton.set_loading(True)  # 等待期间阻止重复触发\nbutton.set_loading(False)  # 宿主收到结果后恢复\nadd = Button("+", shape="circle", variant="primary")\nadd.setAccessibleName("添加")',
    "icon_button": 'IconButton(text="+", variant="default", shape="circle")',
    "checkbox": 'CheckBox("记住我", checked=True)',
    "radio": 'RadioButton("选项 A")  # 配合 RadioGroup 互斥',
    "switch": 'Switch(checked=True, size="md")',
    "line_edit": 'LineEdit(placeholder="请输入", size="md")',
    "text_area": 'TextArea(placeholder="请输入", auto_height=True, max_length=200)',
    "spin_box": 'SpinBox(minimum=0, maximum=99, value=1)',
    "double_spin_box": 'from InstructionX_UIKit.components import DoubleSpinBox\nrate = DoubleSpinBox(minimum=0.25, maximum=4, value=1.25,\n                     step=0.25, decimals=2, suffix=" 倍")\nrate.valueChanged.connect(on_rate_changed)',
    "combo_box": 'ComboBox(items=["选项一", "选项二"], searchable=True)',
    "slider": 'Slider(minimum=0, maximum=100, value=30)',
    "budget_slider": 'from InstructionX_UIKit.components.budget_slider import BudgetSliderGroup, BudgetSpec  # BudgetSliderGroup(specs=[BudgetSpec("甲", maximum=40, value=22)], cap=120)',
    "date_picker": 'DatePicker()  # 弹出自定义中文日历',
    "time_picker": 'TimePicker()  # 时 / 分 / 秒调节',
    "rating": 'rating = Rating(count=5, value=3.5, allow_half=True)\nrating.setAccessibleName("满意度")',
    "color_picker": 'ColorPicker(color="#3F5E8C")  # colorChanged 信号',
    "auto_complete": 'AutoComplete(items=["apple", "banana"], placeholder="输入过滤")',
    "cascader": 'Cascader(options=[{"value": "zj", "label": "浙江", "children": [...]}])',
    "transfer": 'Transfer(items=[("条目 1", False), ("条目 2", True)])',
    "upload": 'UploadWidget(hint="拖拽文件到此处，或点击选择文件")',
    "segmented": 'seg = SegmentedControl(items=["日", "周", "月"], current=0)\nseg.setAccessibleName("时间范围")',
    "form": 'FormLayout()  # add_row("用户名", LineEdit(), required=True)',
    # -- 组件 · 展示 ------------------------------------------------------
    "avatar": 'Avatar("张三", size="lg")',
    "badge": 'Badge(widget=btn, count=5)  # 或独立点 badge=Badge(...)',
    "card": 'Card(title="卡片标题")  # layout() 内加内容',
    "descriptions": 'Descriptions(title="用户信息", column=3)  # set_items([...]) / add_item(label, value)',
    "list_view": 'ListWidget()  # add_items([...]) 由调用方传数据',
    "table": 'Table(rows=0, columns=3)  # set_data(headers, rows) 由调用方传数据',
    "data_grid": 'proxy = DataFilterProxyModel()\nproxy.setSourceModel(model)\nfilters = FilterPanel(proxy)\ngrid = DataGrid(model=proxy)\ngrid.set_frozen_columns([0])\ngrid.set_loading(False)',
    "tree_table": 'tree = TreeTable(model)\npaths = tree.expansion_state(role=Qt.UserRole)\ntree.restore_expansion_state(paths, role=Qt.UserRole)',
    "filter_panel": 'from InstructionX_UIKit import DataFilterProxyModel\nfrom InstructionX_UIKit.components import FilterPanel\nproxy = DataFilterProxyModel()\nproxy.setSourceModel(model)\nfilters = FilterPanel(proxy)\nfilters.set_filter_columns([1])  # 传入 None 匹配所有列\nfilters.filter_changed.connect(on_search)',
    "data_inspector": 'inspector = DataInspector(entries, title="当前属性")\ninspector.property_changed.connect(on_edit)\ntext = inspector.export_entries(",")\ninspector.copy_selection()',
    "property_grid": 'from InstructionX_UIKit.components import PropertyEntry, PropertyGrid\nproperties = PropertyGrid([PropertyEntry("text", "按钮文字", title),\n                           PropertyEntry("enabled", "启用", True)])\nproperties.property_changed.connect(update_preview)\nproperties.set_value("enabled", False)',
    "tree": 'Tree()  # set_data([...]) / add_item(text, parent) 由调用方传数据',
    "timeline": 'Timeline(pending="等待中")  # add_item(text, time=..., color=..., icon=...)',
    "statistic": 'Statistic(title="活跃用户", value=24317)  # set_suffix("人") / set_trend(8.2)',
    "calendar": 'Calendar()  # 中文月历卡片',
    "carousel": 'Carousel(autoplay=3000)  # add_page(widget)',
    "image_view": 'ImageView(source=QPixmap("a.png"), radius=8)',
    "qrcode_view": 'QRCodeView(text="https://example.com", size=128)',
    "comment": 'CommentView(author="张三", content="写得很好", time="2 小时前")',
    "collapse": 'Collapse(accordion=False)  # add_panel(title, content)',
    "empty": 'Empty(description="暂无数据")',
    "tooltip": 'set_tooltip(btn, "提示文本")',
    "popover": ('pop = Popover(title="标题", content=widget, parent=anchor)\n'
                'pop.set_shadow("md")  # sm、md、lg，或用 None 关闭投影\n'
                'pop.show_for(anchor, placement="bottom")'),
    "markdown_view": 'MarkdownView("# 标题\\n正文")  # append_markdown(chunk) 流式追加',
    # -- 组件 · 反馈 ------------------------------------------------------
    "tabs": 'Tabs(variant="line")  # addTab("标签一", widget)',
    "anchor": 'Anchor()  # set_items([(key, title, target_widget), ...])',
    "breadcrumb": 'Breadcrumb(items=["首页", "列表", "详情"])',
    "dropdown": 'DropdownButton("更多操作")  # set_items([...]) 或 add_item(...)',
    "nav_menu": 'NavMenu()  # add_group("组") / add_item(key, text, icon)',
    "page_header": 'PageHeader(title="标题", subtitle="副标题")',
    "pagination": 'Pagination(total=128, page_size=10)',
    "steps": 'steps = Steps(Qt.Horizontal)\nsteps.add_step("填写信息")\nsteps.add_step("确认订单")\nsteps.set_current(1)',
    "alert": 'Alert(type="info", title="提示", description="说明文本")',
    "dialog": 'Dialog.confirm(parent, "标题", "内容", on_result=fn)  # 或 Dialog.info(...)',
    "drawer": 'Drawer(parent, position="right", size=300, title="标题")',
    "notification": 'Notification.success(parent, "标题", "内容", duration=4000)  # 0 表示手动关闭',
    "message": 'Message.success(parent, "已保存", duration=2000)  # 0 表示手动关闭',
    "popconfirm": 'Popconfirm.confirm(anchor, "确认删除？", on_result=fn)',
    "result": 'ResultView(status="success", title="操作成功", subtitle="...")',
    "skeleton": 'Skeleton(avatar=True, title=True, rows=3)',
    "spinner": 'Spinner(size="md", tip="加载中...")',
    "progress_bar": 'ProgressBar(value=40)',
    "circle_progress": 'from InstructionX_UIKit.components import CircleProgress\nprogress = CircleProgress(value=65, width=100, stroke=8)\nprogress.set_value(100)\nprogress.set_status("success")',
    "tour": 'Tour(window)  # add_step(target, title, content) 后 start()',
    # -- 动画 --------------------------------------------------------------
    "anim_property": 'from InstructionX_UIKit.anim import fade_in  # fade_in(widget, duration=...)',
    "anim_painted": ('from InstructionX_UIKit.anim import SpinnerArc, CardTilt\n'
                     'tilt = CardTilt(content=card)\n'
                     'tilt.set_shadow("md")  # sm、md、lg、None 或 classic'),
    # -- 代码编辑器 --------------------------------------------------------
    "json_editor": 'from InstructionX_UIKit.code_editor import JsonEditor\neditor = JsonEditor(value, indent=2)\neditor.validation_changed.connect(on_validation)\nif editor.validate():\n    editor.set_json(editor.json_value())',
    "diff_editor": 'from InstructionX_UIKit.code_editor import DiffEditor\ndiff = DiffEditor()\ndiff.set_documents(old_text, new_text, language="python")\ndiff.set_view_mode("auto")\ndiff.next_hunk()\n# 大文本可改用分批对比，完成后读取行号和差异\n# diff.load_finished.connect(on_loaded)\n# diff.set_documents_async(old_text, new_text, language="plain")\n# diff.cancel_load()',
    "markdown_editor": 'from InstructionX_UIKit.code_editor import MarkdownEditor\neditor = MarkdownEditor(markdown, mode="source")\neditor.markdown_changed.connect(on_edit)\neditor.set_mode("split")  # 显示时按需创建预览',
    "log_viewer": 'from InstructionX_UIKit.components import LogViewer\nviewer = LogViewer(max_lines=48)\nviewer.append_lines(lines)\nviewer.set_auto_scroll(True)\nviewer.set_filter_text(keyword)',
    "task_panel": 'from InstructionX_UIKit.components import TaskItem, TaskPanel\ntasks = TaskPanel(max_tasks=20)\ntasks.set_status_labels(status_labels)\ntasks.upsert_task(TaskItem(task_id, title, "running", 25))\ntasks.update_task(task_id, status="success", progress=100)',
    "code_editor": 'from InstructionX_UIKit.code_editor import (CodeEditor, LanguageProvider,\n    register_language_provider, unregister_language_provider)\nservices = LanguageProvider("rules", ("rule",), highlight, complete, hover)\nregister_language_provider(services)\neditor = CodeEditor()\neditor.set_language("rules")\neditor.set_text(text)\neditor.set_cursors(positions)  # Qt 文档的 UTF-16 偏移\n# 大文本也可以分批载入，完成前仍保留旧文档\n# editor.load_finished.connect(on_loaded)\n# editor.set_text_async(text)\n# editor.cancel_load()\n# 宿主卸载扩展时调用 unregister_language_provider("rules")',
    "desktop_contributions": 'PageContributionHost / PanelContributionHost / CommandContributionHost  # 宿主组合扩展契约',
    "dock_manager": 'from InstructionX_UIKit.desktop import DockManager, DockPanelSpec\ndocks = DockManager(window)  # window 为 QMainWindow\ndocks.add_panel(DockPanelSpec("outline", "目录"), outline)\ndocks.add_panel(DockPanelSpec("tools", "工具", area="right"), tools)\ndocks.tabify_panels(["outline", "tools"])\ndocks.split_panel("tools", "outline", "vertical")',
    "auto_hide_dock": 'from PySide6.QtCore import Qt\nfrom InstructionX_UIKit.desktop import AutoHideDockWidget\ndock = AutoHideDockWidget(title, parent=window)\ndock.setWidget(content)\nwindow.addDockWidget(Qt.BottomDockWidgetArea, dock)\ndock.set_auto_hide_enabled(True)\ndock.collapse_auto_hide()',
    "missing_dock": 'from InstructionX_UIKit.desktop import DockPanelSpec, MissingDockPanel\ndiagnostics = docks.restore_layout(layout, show_missing=True)\ndock = docks.panel(panel_id)\nif dock is not None and isinstance(dock.widget(), MissingDockPanel):\n    docks.add_panel(DockPanelSpec(panel_id, title, area="right"), content)',
    "tab_workspace": 'from InstructionX_UIKit.desktop import TabWorkspace\ntabs = TabWorkspace()\ntabs.add_tab(tab_id, content, title)\ntabs.tab_close_requested.connect(on_close)  # 标题上的 Delete 或关闭按钮发出请求，宿主决定是否移除\ntabs.set_current_tab(tab_id)',
    "workspace_view": 'from InstructionX_UIKit.desktop import WorkspaceView\nworkspace = WorkspaceView()\nworkspace.tab_workspace.add_tab(tab_id, editor, title)\nworkspace.set_bottom_panel(output, "操作记录")\nsizes = workspace.splitter_sizes()\nworkspace.restore_splitter_sizes(sizes)',
    "bottom_panel": 'from InstructionX_UIKit.desktop import BottomPanel\npanel = BottomPanel("输出", output)\npanel.set_panel_visible(True)\nprevious = panel.set_content(note)  # 宿主复用或销毁原内容',
    "floating_panel": 'from InstructionX_UIKit.desktop import FloatingPanel\npanel = FloatingPanel(title, content, parent=window)\npanel.show_panel()\nsaved = panel.geometry_state()\npanel.restore_geometry(saved)',
    "command_palette": 'from InstructionX_UIKit.desktop import CommandPalette, CommandRegistry, CommandSpec\ncommands = CommandRegistry(window)\ncommands.register(CommandSpec(command_id, title), callback)\npalette = CommandPalette(commands, parent=window)\npalette.open_palette()',
    "showcase_workbench": 'from InstructionX_UIKit import set_screen_adaptation\nset_screen_adaptation(window)  # 让工作台适应屏幕可用区和缩放变化\nsnapshot = docks.save_layout(include_toolbars=True)\ndocks.restore_layout(snapshot, show_missing=True, include_toolbars=True)\ntasks.set_status_labels(status_labels)  # TaskPanel 展示宿主提供的状态文案',
}


def _with_usage(key, factory):
    """在页面顶部注入「用法」代码标签（页面需由 make_page 构建）。"""
    def make():
        page = factory()
        code = USAGE.get(key)
        if code:
            try:
                content = page.widget()
                content.layout().insertWidget(2, usage_section(code))
            except (AttributeError, TypeError):
                pass  # 非 make_page 结构的页面不注入
        return page
    return make


def _register(pages):
    """为 (键, 标题, 工厂) 列表中的每个工厂包上用法注入。"""
    return [(key, title, _with_usage(key, factory)) for key, title, factory in pages]


#: 导航注册表（顺序即导航树顺序）
NAV = [
    ("tokens", "设计令牌", _register([
        ("tokens", "设计令牌总览", tokens.create_page),
        ("icon_library", "图标库", icon_library.create_page),
    ])),
    ("layouts", "布局预设", list(layouts.LAYOUT_PAGES)),  # 布局页自带「用法」分区
    ("inputs", "组件 · 输入", _register(inputs.INPUT_PAGES)),
    ("display", "组件 · 展示", _register(display.DISPLAY_PAGES)),
    ("data_views", "数据视图", _register([
        ("trace_waterfall", "TraceWaterfall 调用链瀑布图", trace_waterfall.create_page),
        ("data_grid", "DataGrid 数据表格", data_views.create_grid_page),
        ("tree_table", "TreeTable 层级表格", data_views.create_tree_page),
        ("filter_panel", "FilterPanel 筛选面板", data_views.create_filter_page),
        ("property_grid", "PropertyGrid 属性表", data_views.create_property_page),
        ("data_inspector", "DataInspector 属性检查器", data_views.create_inspector_page),
    ])),
    ("feedback", "组件 · 反馈", _register(feedback.FEEDBACK_PAGES)),
    ("activity", "日志与任务", _register([
        ("log_viewer", "LogViewer 日志查看器", activity.create_log_page),
        ("task_panel", "TaskPanel 任务面板", activity.create_task_page),
        ("dot_flow", "DotFlow 点阵任务流", dot_flow.create_page),
    ])),
    ("anim_property", "动画 · 属性", _register([
        ("anim_property", "属性动画（28）", anim_property.create_page),
    ])),
    ("anim_painted", "动画 · 自绘", _register([
        ("anim_painted", "自绘动画（24）", anim_painted.create_page),
    ])),
    ("basic_widgets", "基础控件", _register([
        ("basic_widgets", "基础控件全家福", basic_widgets.create_page),
    ])),
    ("charts", "图表", _register([
        ("charts", "图表（原生引擎）", charts.create_page),
        ("line_primitive", "LinePrimitiveView 折线原型", line_primitive.create_page),
    ])),
    ("blueprint", "蓝图", _register([
        ("blueprint", "蓝图（节点图）", blueprint.create_page),
    ])),
    ("code_editor", "代码编辑器", _register([
        ("code_editor", "代码编辑器（编辑器 / Diff / JSON / Markdown）", code_editor.create_page),
        ("json_editor", "JsonEditor 结构化编辑", code_editor.create_json_page),
        ("markdown_editor", "MarkdownEditor 文档编辑", code_editor.create_markdown_page),
        ("diff_editor", "DiffEditor 差异对比", code_editor.create_diff_page),
    ])),
    ("workspaces", "桌面工作区", _register([
        ("workspace_view", "WorkspaceView 工作区", workspaces.create_workspace_page),
        ("dock_manager", "DockManager 停靠管理", docking.create_dock_page),
        ("auto_hide_dock", "AutoHideDockWidget 自动隐藏", docking.create_auto_hide_page),
        ("missing_dock", "MissingDockPanel 缺失面板", docking.create_missing_page),
        ("tab_workspace", "TabWorkspace 标签工作区", workspaces.create_tabs_page),
        ("bottom_panel", "BottomPanel 底部面板", workspaces.create_bottom_page),
        ("floating_panel", "FloatingPanel 浮动面板", workspaces.create_floating_page),
        ("command_palette", "CommandPalette 命令面板", workspaces.create_command_page),
    ])),
    ("desktop", "桌面扩展", _register([
        ("desktop_contributions", "桌面 UI Contribution", desktop_contributions.create_page),
        ("showcase_workbench", "UIKit Showcase Workbench", showcase_workbench.create_page),
    ])),
]

__all__ = ["NAV"]
