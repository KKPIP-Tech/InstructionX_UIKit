# -*- coding: utf-8 -*-
"""从页面注册表派生手册目录。条目元数据不会创建 QWidget。"""

from dataclasses import dataclass
from functools import lru_cache

from ..pages import NAV, PAGE_CLASSES
from .examples import lessons


@dataclass(frozen=True)
class Topic:
    """侧栏、索引和页面路径共享的标识与标题。"""

    key: str
    group: str
    name: str
    title: str
    summary: str

    @property
    def label(self) -> str:
        if self.name and self.title and self.name != self.title:
            return f"{self.name}  {self.title}"
        return self.name or self.title


@dataclass(frozen=True)
class Group:
    """一组可以独立浏览和搜索的条目。"""

    key: str
    title: str
    icon: str
    summary: str
    topics: tuple[Topic, ...]

    @property
    def route(self) -> str:
        return "group/" + self.key


# 页面键保持原有深链接。这里仅规定手册中的阅读顺序和面向任务的简介。
_GROUPS = (
    ("tokens", "设计基础", "color-picker", "应用主题、选择图标，用语义令牌保持界面一致。"),
    ("basic_widgets", "Qt 原生控件", "component", "保留 Qt Widgets 的标准行为，为现有窗口换上 UIKit 主题。"),
    ("inputs", "输入与选择", "input-field", "触发操作、接收输入，组织选项与表单校验。"),
    ("display", "内容展示", "view-grid", "排版图文、组织列表、呈现统计与时间信息。"),
    ("feedback", "导航与反馈", "bell", "切换页面、呈现进度，通过提示和弹层反馈状态。"),
    ("data_views", "数据视图", "table-2-columns", "接入模型，筛选、编辑和检查结构化数据与调用记录。"),
    ("activity", "日志与任务", "list", "跟踪任务进度、展示运行日志和多步骤状态。"),
    ("layouts", "布局预设", "layout-left", "从导航到工作区，按内容结构和可用宽度选择响应式布局。"),
    ("anim_property", "属性动画", "transition-right", "给现有控件添加入场、强调、过渡和交互反馈。"),
    ("anim_painted", "自绘动画", "play", "组合加载指示、文字、滚动与卡片动效。"),
    ("charts", "图表与图元", "graph-up", "绘制系列、配置坐标轴与提示，按需写入实时数据。"),
    ("blueprint", "蓝图编辑器", "network", "连接输入和输出引脚，编辑、运行和保存节点图。"),
    ("code_editor", "代码与文档", "code-brackets", "编辑源代码、JSON、Markdown，比较两个版本之间的差异。"),
    ("workspaces", "桌面工作区", "computer", "组合标签、停靠面板、工具窗口与命令面板。"),
    ("desktop", "扩展与集成", "multiple-pages", "按需挂载宿主扩展，将多个编辑器和工具组织为完整应用。"),
)

_SPECIAL = {
    "tokens": ("ThemeManager", "设计令牌与主题"),
    "icon_library": ("get_icon", "图标库"),
    "basic_widgets": ("Qt Widgets", "基础控件"),
    "anim_property": ("", "属性动画预设"),
    "anim_painted": ("", "自绘动画预设"),
    "charts": ("ChartWidget", "图表"),
    "line_primitive": ("LinePrimitiveView", "折线图元"),
    "blueprint": ("BlueprintCanvas", "节点画布"),
    "code_editor": ("CodeEditor", "代码编辑"),
    "desktop_contributions": ("PageContribution", "桌面扩展"),
    "showcase_workbench": ("", "组合工作台"),
    "tooltip": ("set_tooltip", "工具提示"),
}


def _topic(group: str, key: str, text: str) -> Topic:
    if group == "layouts":
        name = "".join(word.title() for word in key.split("_"))
        title = text
    elif key in _SPECIAL:
        name, title = _SPECIAL[key]
    else:
        name = PAGE_CLASSES.get(key, text.split()[0])
        title = text.removeprefix(name).strip()
    entry = lessons().get(key)
    if entry:
        summary = entry.summary
    else:
        from ..pages.layouts import _LAYOUTS
        summary = next(desc for ident, _, desc, *_ in _LAYOUTS if ident == key)
    return Topic(key, group, name, title, summary)


@lru_cache(maxsize=1)
def groups() -> dict[str, Group]:
    """保留任务顺序。组件组较长时按类名字母排序。"""
    by_group = {key: pages for key, _, pages in NAV}
    result = {}
    for key, title, icon, summary in _GROUPS:
        items = [_topic(key, page, text) for page, text, _ in by_group[key]]
        if key in {"inputs", "display", "feedback", "data_views"}:
            items.sort(key=lambda item: item.name.casefold())
        result[key] = Group(key, title, icon, summary, tuple(items))
    return result


@lru_cache(maxsize=1)
def topics() -> dict[str, Topic]:
    return {item.key: item for group in groups().values() for item in group.topics}


def related(key: str) -> tuple[Topic, ...]:
    """优先给出实际配套组件，再补齐同一类别中相邻的条目。"""
    topic = topics()[key]
    nearby = groups()[topic.group].topics
    index = nearby.index(topic)
    ordered = [item.key for item in nearby[index + 1:] + nearby[:index]]
    result = dict.fromkeys((*_RELATED.get(key, ()), *ordered))
    return tuple(topics()[item] for item in result if item != key)[:3]


_RELATED = {
    "tokens": ("icon_library", "basic_widgets", "button"),
    "icon_library": ("icon_button", "avatar", "tokens"),
    "basic_widgets": ("tokens", "slider", "form"),
    "button": ("icon_button", "hold_to_button", "dialog"),
    "icon_button": ("icon_library", "button", "tooltip"),
    "hold_to_button": ("button", "popconfirm", "progress_bar"),
    "line_edit": ("text_area", "auto_complete", "form"),
    "form": ("line_edit", "checkbox", "button"),
    "attachment_composer": ("text_area", "upload", "chat_conversation"),
    "chat_conversation": ("attachment_composer", "markdown_view", "dot_flow"),
    "popover": ("tooltip", "popconfirm", "drawer"),
    "message": ("notification", "alert", "dialog"),
    "circle_progress": ("progress_bar", "spinner", "dot_flow"),
    "data_grid": ("filter_panel", "tree_table", "data_inspector"),
    "tree_table": ("tree", "data_grid", "filter_panel"),
    "filter_panel": ("data_grid", "tree_table", "line_edit"),
    "property_grid": ("data_inspector", "form", "blueprint"),
    "log_viewer": ("task_panel", "bottom_panel", "trace_waterfall"),
    "trace_waterfall": ("dot_flow", "log_viewer", "task_panel"),
    "dot_flow": ("steps", "task_panel", "trace_waterfall"),
    "anim_property": ("anim_painted", "button", "switch"),
    "anim_painted": ("anim_property", "spinner", "skeleton"),
    "charts": ("line_primitive", "dashboard_grid", "data_grid"),
    "line_primitive": ("charts", "slider", "dashboard_grid"),
    "blueprint": ("property_grid", "command_palette", "showcase_workbench"),
    "code_editor": ("json_editor", "diff_editor", "markdown_editor"),
    "markdown_editor": ("markdown_view", "code_editor", "diff_editor"),
    "workspace_view": ("tab_workspace", "bottom_panel", "dock_manager"),
    "showcase_workbench": ("workspace_view", "dock_manager", "desktop_contributions"),
}
