# -*- coding: utf-8 -*-
"""从页面注册表派生手册目录。条目元数据不会创建 QWidget。"""

from dataclasses import dataclass
from functools import lru_cache

from ..pages import ADVANCED_SECTIONS, NAV, PAGE_CLASSES
from ..pages.media import SECTIONS as MEDIA_SECTIONS
from ..instruments.catalog import INSTRUMENT_SECTIONS, related_keys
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
    def wide(self) -> bool:
        """画布、编辑器和布局需要完整的可用宽度，独立于所属分类。"""
        return (self.group in {"advanced_media", "medical", "flight_instruments", "desktop", "layouts", "anim_property", "anim_painted"}
                or self.key in {"blueprint", "charts", "spatial_view", "line_primitive", "code_editor",
                                "diff_editor", "json_editor", "markdown_editor"})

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


# 名称与顺序来自 NAV，图标和说明用于手册的分类入口。
_GROUPS = {
    "tokens": ("color-picker", "应用主题、选择图标，按需定制组件的界面文案。"),
    "basic_widgets": ("component", "为已有 Qt 控件应用主题，保留原生交互。"),
    "actions": ("cursor-pointer", "触发操作、展开命令菜单，或让用户长按确认。"),
    "inputs": ("input-field", "接收文本、数值、日期和文件，组织选项与表单校验。"),
    "navigation": ("compass", "组织导航菜单、标签页、分页、路径与操作步骤。"),
    "display": ("view-grid", "展示图文、指标、时间信息和空状态。"),
    "feedback": ("bell", "展示进度和加载状态，提示操作结果。"),
    "overlays": ("select-window", "使用对话框、抽屉、气泡提示与分步引导。"),
    "data_views": ("table-2-columns", "从列表到层级表格，筛选、编辑和检查结构化数据。"),
    "advanced": ("cube", "绘制图表、节点图与三维空间，编辑文档、组合输入，跟踪任务与调用链。"),
    "advanced_media": ("video-camera", "查看视频帧、定位源像素，组合画面、时间和声音控件。"),
    "flight_instruments": ("airplane", "实验性仪表。切换实时模拟，观察仪表联动、数据失效与离线回放。"),
    "medical": ("healthcare", "实验性分类。查看公开心电数据的来源，用本地文件预览不同导联的波形。仅供开发验证。"),
    "layouts": ("layout-left", "按内容结构和可用宽度选择响应式布局。"),
    "anim_property": ("transition-right", "给现有控件添加入场、强调、过渡与交互反馈。"),
    "anim_painted": ("play", "组合加载指示、文字、滚动与卡片动效。"),
    "workspaces": ("computer", "组合标签、停靠面板、工具窗口与命令面板。"),
    "desktop": ("multiple-pages", "挂载宿主扩展，组合编辑器与工具面板。"),
}

# 旧的分类链接仍可到达相应分区。组件页和示例保留原键。
GROUP_ALIASES = {
    "group/charts": "examples/charts",
    "group/blueprint": "graphics",
    "group/code_editor": "editors",
    "group/activity": "activity",
}

_SPECIAL = {
    "tokens": ("ThemeManager", "设计令牌与主题"),
    "i18n": ("i18n", "界面文案与国际化"),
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
    "media_workbench": ("", "媒体组合工作台"),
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
    summary = lessons()[key].summary
    return Topic(key, group, name, title, summary)


@lru_cache(maxsize=1)
def groups() -> dict[str, Group]:
    """复用导航顺序，保证分类页、上一项和下一项顺序一致。"""
    result = {}
    for key, title, pages in NAV:
        icon, summary = _GROUPS[key]
        items = tuple(_topic(key, page, text) for page, text, _ in pages)
        result[key] = Group(key, title, icon, summary, items)
    return result


@lru_cache(maxsize=1)
def topics() -> dict[str, Topic]:
    return {item.key: item for group in groups().values() for item in group.topics}


def sections(group: Group):
    """为分类页和搜索提供相同的分区。普通分类直接按条目展示。"""
    organized = {"advanced": ADVANCED_SECTIONS, "advanced_media": MEDIA_SECTIONS,
                 "flight_instruments": INSTRUMENT_SECTIONS}
    if group.key in organized:
        sections = organized[group.key]
        for key, title, pages in sections:
            yield key, title, tuple(topics()[page] for page, _, _ in pages)
    else:
        yield "topics", "条目", group.topics


def related(key: str) -> tuple[Topic, ...]:
    """优先给出实际配套组件，再补齐同一类别中相邻的条目。"""
    topic = topics()[key]
    nearby = next(items for _, _, items in sections(groups()[topic.group]) if topic in items)
    index = nearby.index(topic)
    ordered = [item.key for item in nearby[index + 1:] + nearby[:index]]
    if topic.group == "flight_instruments":
        ordered = [*related_keys(key), *ordered, "i18n", "tokens"]
    result = dict.fromkeys((*_RELATED.get(key, ()), *ordered))
    return tuple(topics()[item] for item in result if item != key)[:3]


_RELATED = {
    "medical_sources": ("medical_ecg", "medical_waveform"),
    "medical_waveform": ("medical_sources", "i18n"),
    "tokens": ("icon_library", "i18n", "basic_widgets"),
    "i18n": ("empty", "text_area", "dialog"),
    "icon_library": ("icon_button", "avatar", "tokens"),
    "basic_widgets": ("tokens", "slider", "form"),
    "button": ("icon_button", "hold_to_button", "dialog"),
    "icon_button": ("icon_library", "button", "tooltip"),
    "hold_to_button": ("button", "popconfirm", "progress_bar"),
    "line_edit": ("text_area", "auto_complete", "form"),
    "form": ("line_edit", "checkbox", "button"),
    "attachment_composer": ("text_area", "upload", "chat_conversation"),
    "budget_slider": ("slider", "double_spin_box", "form"),
    "markdown_view": ("markdown_editor", "chat_conversation", "code_editor"),
    "task_panel": ("dot_flow", "log_viewer", "progress_bar"),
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
    "spatial_view": ("blueprint", "line_primitive", "property_grid"),
    "blueprint": ("property_grid", "command_palette", "showcase_workbench"),
    "code_editor": ("json_editor", "diff_editor", "markdown_editor"),
    "markdown_editor": ("markdown_view", "code_editor", "diff_editor"),
    "workspace_view": ("tab_workspace", "bottom_panel", "dock_manager"),
    "showcase_workbench": ("workspace_view", "dock_manager", "desktop_contributions"),
    "media_workbench": ("video_viewer", "media_timeline", "caption_editor"),
    "video_viewer": ("media_workbench", "video_scopes", "color_inspector"),
    "media_bin": ("media_workbench", "filmstrip", "media_timeline"),
    "media_timeline": ("media_workbench", "audio_waveform", "keyframe_editor"),
    "clip_inspector": ("media_workbench", "keyframe_editor", "effect_browser"),
    "media_transport": ("media_workbench", "video_viewer", "media_timeline"),
    "caption_editor": ("media_workbench", "media_timeline", "export_panel"),
    "export_panel": ("media_workbench", "caption_editor", "channel_matrix"),
}
