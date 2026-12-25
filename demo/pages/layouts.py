# -*- coding: utf-8 -*-
"""布局预设演示页：13 个布局预设，每页以实尺寸嵌入对应布局。

布局本身（InstructionX_UIKit.layouts）为 API 驱动、不含假数据；
示例内容、交互和演示数据由 Demo 的 ``presets`` 与 ``layout_samples`` 提供。
每页均提供实尺寸预览，手册统一附上核心用法、独立脚本和接口说明。
"""

from PySide6.QtWidgets import QWidget

from .common import make_page
from ..manual.layout_preview import LayoutPreview


def _build_top_nav_bar() -> QWidget:
    from .presets.library import Library
    return Library()


def _build_holy_grail() -> QWidget:
    from .presets.drafts import Drafts
    return Drafts()


def _build_card_grid() -> QWidget:
    from .presets.templates import Templates
    return Templates()


def _build_single_column() -> QWidget:
    from .presets.journal import Journal
    return Journal()


def _build_sidebar_layout() -> QWidget:
    from .presets.study import Study
    return Study()


def _build_master_detail() -> QWidget:
    from .presets.review import Inbox
    return Inbox()


def _build_split_panel() -> QWidget:
    from .presets.reader import Reader
    return Reader()


def _build_dashboard_grid() -> QWidget:
    from .presets.metrics import ActivityDashboard
    return ActivityDashboard()


def _build_hero_section() -> QWidget:
    from .presets.layers import LayerIntro
    return LayerIntro()


def _build_centered_container() -> QWidget:
    from .presets.preferences import Preferences
    return Preferences()


def _build_waterfall() -> QWidget:
    from .presets.gallery import Gallery
    return Gallery()


def _build_media_left_right() -> QWidget:
    from .presets.studio import Studio
    return Studio()


def _build_chat_conversation() -> QWidget:
    from .presets.conversation import Conversation
    return Conversation()


# (导航键, 标题, 说明, 布局工厂, 预览高度)
_LAYOUTS = [
    ("top_nav_bar", "顶部导航栏", "按类别、标题或作者查找文档。点头像只看自己的内容，窄屏可从「菜单」进入收藏。",
     _build_top_nav_bar, 520),
    ("holy_grail", "圣杯布局", "在左栏切换草稿，中间编辑正文，右栏核对进度。拖动分隔线可调节各栏宽度。",
     _build_holy_grail, 560),
    ("card_grid", "卡片网格", "按缩略图查找布局。点击卡片预览或「打开」进入教程，返回后保留收藏和当前宽度。",
     _build_card_grid, 560),
    ("single_column", "单列堆叠", "阅读一篇有封面的手记，切换正文字号并收藏。宽屏下版心最大为 760 像素。",
     _build_single_column, 560),
    ("sidebar_layout", "侧边栏布局", "从侧栏切换学习清单，勾选已完成内容。选择「学习」打开对应教程，返回时保留进度。",
     _build_sidebar_layout, 560),
    ("master_detail", "列表-详情", "选择待审阅的条目、写下批注并标记完成。窄屏下列表在上，详情在下。",
     _build_master_detail, 560),
    ("split_panel", "分栏面板", "从目录和条目进入文章，标记阅读进度。拖动分隔线，或收窄到单栏继续阅读。",
     _build_split_panel, 456),
    ("dashboard_grid", "仪表盘网格", "切换本周和上周的数据，悬停折线查看每天的运动时长。拖动滑块调整每周目标。",
     _build_dashboard_grid, 640),
    ("hero_section", "英雄区", "试用首页的主次操作。合起或展开插图，再切换配色，观察文案与图形如何重排。",
     _build_hero_section, 480),
    ("centered_container", "居中容器", "调整偏好并查看待保存的项目数。页面居中限宽 960 像素，窄屏时操作区移到标题下方。",
     _build_centered_container, 560),
    ("waterfall", "瀑布流", "点击风景插图放大，或加入收藏。调整宽度，观察不同高度的作品如何补到较短的列。",
     _build_waterfall, 640),
    ("media_left_right", "图文左右", "按图文步骤挑选封面、调整进度、演练按住发布。窄屏下控件会移到说明上方。",
     _build_media_left_right, 640),
    ("chat_conversation", "流式对话", "发送消息观看本机模拟回复，或从「插入示例」选择公式、图表和综合流式演示。点击气泡下方的按钮试用编辑、续写和重新生成。",
     _build_chat_conversation, 560),
]


def _make(key: str) -> QWidget:
    for k, title, desc, factory, height in _LAYOUTS:
        if k == key:
            example = factory()
            page = make_page(title, desc, [LayoutPreview(example, height)])
            if hasattr(example, "navigate_requested"):
                page.navigate_requested = example.navigate_requested
            return page
    raise KeyError(f"未知布局: {key}")


# 逐个页面工厂（create_page() -> QWidget 契约：每布局一个演示页）--------------

def create_top_nav_bar_page() -> QWidget:
    return _make("top_nav_bar")


def create_holy_grail_page() -> QWidget:
    return _make("holy_grail")


def create_card_grid_page() -> QWidget:
    return _make("card_grid")


def create_single_column_page() -> QWidget:
    return _make("single_column")


def create_sidebar_layout_page() -> QWidget:
    return _make("sidebar_layout")


def create_master_detail_page() -> QWidget:
    return _make("master_detail")


def create_split_panel_page() -> QWidget:
    return _make("split_panel")


def create_dashboard_grid_page() -> QWidget:
    return _make("dashboard_grid")


def create_hero_section_page() -> QWidget:
    return _make("hero_section")


def create_centered_container_page() -> QWidget:
    return _make("centered_container")


def create_waterfall_page() -> QWidget:
    return _make("waterfall")


def create_media_left_right_page() -> QWidget:
    return _make("media_left_right")


def create_chat_conversation_page() -> QWidget:
    return _make("chat_conversation")


#: 布局页注册表：(导航键, 标题, 页面工厂)
LAYOUT_PAGES = [
    ("top_nav_bar", "顶部导航栏", create_top_nav_bar_page),
    ("holy_grail", "圣杯布局", create_holy_grail_page),
    ("card_grid", "卡片网格", create_card_grid_page),
    ("single_column", "单列堆叠", create_single_column_page),
    ("sidebar_layout", "侧边栏布局", create_sidebar_layout_page),
    ("master_detail", "列表-详情", create_master_detail_page),
    ("split_panel", "分栏面板", create_split_panel_page),
    ("dashboard_grid", "仪表盘网格", create_dashboard_grid_page),
    ("hero_section", "英雄区", create_hero_section_page),
    ("centered_container", "居中容器", create_centered_container_page),
    ("waterfall", "瀑布流", create_waterfall_page),
    ("media_left_right", "图文左右", create_media_left_right_page),
    ("chat_conversation", "流式对话", create_chat_conversation_page),
]
