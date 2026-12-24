# -*- coding: utf-8 -*-
"""Demo 演示页包：统一导航注册表。

``NAV`` 为有序结构：``[(分类键, 分类标题, [(页面键, 页面标题, 页面工厂), ...]), ...]``。
每个页面工厂遵循 ``create_page() -> QWidget`` 约定（返回一个完整演示页）。
MainWindow 依据 ``NAV`` 构建左侧导航树并懒加载右侧页面。

页面工厂保留原生控件。主窗口在首次访问时装配交互示例、可执行代码和接口参考。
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
from ..manual.examples import lessons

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

#: 同一份代码用于手册的核心片段和独立脚本，避免接口注释与实际示例分叉。
USAGE = {key: entry.source() for key, entry in lessons().items()}


#: 导航注册表（顺序即导航树顺序）
NAV = [
    ("tokens", "设计令牌", [
        ("tokens", "设计令牌总览", tokens.create_page),
        ("icon_library", "图标库", icon_library.create_page),
        ("i18n", "界面文案与国际化", tokens.create_i18n_page),
    ]),
    ("layouts", "布局预设", list(layouts.LAYOUT_PAGES)),
    ("inputs", "组件 · 输入", inputs.INPUT_PAGES),
    ("display", "组件 · 展示", display.DISPLAY_PAGES),
    ("data_views", "数据视图", [
        ("trace_waterfall", "TraceWaterfall 调用链瀑布图", trace_waterfall.create_page),
        ("data_grid", "DataGrid 数据表格", data_views.create_grid_page),
        ("tree_table", "TreeTable 层级表格", data_views.create_tree_page),
        ("filter_panel", "FilterPanel 筛选面板", data_views.create_filter_page),
        ("property_grid", "PropertyGrid 属性表", data_views.create_property_page),
        ("data_inspector", "DataInspector 属性检查器", data_views.create_inspector_page),
    ]),
    ("feedback", "组件 · 反馈", feedback.FEEDBACK_PAGES),
    ("activity", "日志与任务", [
        ("log_viewer", "LogViewer 日志查看器", activity.create_log_page),
        ("task_panel", "TaskPanel 任务面板", activity.create_task_page),
        ("dot_flow", "DotFlow 点阵任务流", dot_flow.create_page),
    ]),
    ("anim_property", "动画 · 属性", [
        ("anim_property", "属性动画（28）", anim_property.create_page),
    ]),
    ("anim_painted", "动画 · 自绘", [
        ("anim_painted", "自绘动画（24）", anim_painted.create_page),
    ]),
    ("basic_widgets", "基础控件", [
        ("basic_widgets", "基础控件全家福", basic_widgets.create_page),
    ]),
    ("charts", "图表", [
        ("charts", "图表（原生引擎）", charts.create_page),
        ("line_primitive", "LinePrimitiveView 折线原型", line_primitive.create_page),
    ]),
    ("blueprint", "蓝图", [
        ("blueprint", "蓝图（节点图）", blueprint.create_page),
    ]),
    ("code_editor", "代码编辑器", [
        ("code_editor", "代码编辑器（编辑器 / Diff / JSON / Markdown）", code_editor.create_page),
        ("json_editor", "JsonEditor 结构化编辑", code_editor.create_json_page),
        ("markdown_editor", "MarkdownEditor 文档编辑", code_editor.create_markdown_page),
        ("diff_editor", "DiffEditor 差异对比", code_editor.create_diff_page),
    ]),
    ("workspaces", "桌面工作区", [
        ("workspace_view", "WorkspaceView 工作区", workspaces.create_workspace_page),
        ("dock_manager", "DockManager 停靠管理", docking.create_dock_page),
        ("auto_hide_dock", "AutoHideDockWidget 自动隐藏", docking.create_auto_hide_page),
        ("missing_dock", "MissingDockPanel 缺失面板", docking.create_missing_page),
        ("tab_workspace", "TabWorkspace 标签工作区", workspaces.create_tabs_page),
        ("bottom_panel", "BottomPanel 底部面板", workspaces.create_bottom_page),
        ("floating_panel", "FloatingPanel 浮动面板", workspaces.create_floating_page),
        ("command_palette", "CommandPalette 命令面板", workspaces.create_command_page),
    ]),
    ("desktop", "桌面扩展", [
        ("desktop_contributions", "桌面 UI Contribution", desktop_contributions.create_page),
        ("showcase_workbench", "UIKit Showcase Workbench", showcase_workbench.create_page),
    ]),
]

__all__ = ["NAV"]
