# -*- coding: utf-8 -*-
"""每个布局的最小可用程序。示例业务只在调用方处理。"""


def top_nav_bar():
    """在页面顶部放置常用入口，把菜单和主体内容连起来。

    切换项目和收藏，确认下方内容跟随选择。把窗口缩窄，使用折叠菜单访问相同操作。

    按输入顺序连接 menu_buttons，窄屏菜单共用这些按钮。search_field 和 user_button 只在设置了相应文案时创建。用 set_brand_widget() 放入品牌标记。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.layouts import create_top_nav_bar

    notes = QLabel()
    view = create_top_nav_bar(
        brand="工作区", menu_items=["项目", "收藏"], cards=[notes],
        search_placeholder="查找", user_text="林",
    )
    items = ["项目 · 本周发布", "收藏 · 交互规范", "个人空间"]

    def select(index):
        view.search_field.clear()
        notes.setText(items[index])

    def search(text):
        notes.setText("  /  ".join(s for s in items if text in s) or "未找到内容")

    view.search_field.textChanged.connect(search)
    for i, button in enumerate([*view.menu_buttons, view.user_button]):
        button.clicked.connect(lambda checked, index=i: select(index))
    select(0)
    view.resize(860, 420)
    return view


def holy_grail():
    """用页头、导航、主区、辅助区和页脚组织编辑任务。

    输入一段文字，点击统计后查看反馈。拖动分隔线，比较左右辅助栏占用的宽度。

    center 和 side 可以传入任意控件，运行中通过 set_center() 或 set_side() 替换。set_status() 更新页脚。窄屏通过菜单访问左栏导航。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.components import TextArea
    from InstructionX_UIKit.layouts import create_holy_grail

    editor = TextArea(placeholder="输入正文")
    info = QLabel("尚未统计")
    view = create_holy_grail(
        title="文稿", nav_items=["正文", "备注"], header_actions=["统计"],
        center=editor, side=info, footer_note="本地草稿",
    )

    def count():
        text = f"{len(editor.toPlainText())} 字"
        info.setText(text)
        view.set_status(text)

    view.action_buttons[0].clicked.connect(count)
    for button in view.nav_buttons:
        button.clicked.connect(lambda checked, b=button: editor.setPlaceholderText(b.text()))
    view.resize(960, 480)
    return view


def card_grid():
    """让一组同类内容随可用空间在一到四列之间重排。

    点击任意按钮改变选中状态。调整窗口宽度，观察原按钮带着状态移动到新位置。

    items 可以传控件，也可以传标题、描述和色块令牌名三元组。set_items() 会替换旧内容，请传入新控件。
    """
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.layouts import create_card_grid

    items = []
    for name in ["文章", "图像", "音频", "视频", "文档", "链接"]:
        button = Button(name)
        button.setCheckable(True)
        items.append(button)
    view = create_card_grid(items=items)
    view.resize(900, 360)
    return view


def single_column():
    """为长文和阅读页设置统一的最大行宽，按顺序展示正文、引用和操作。

    改变窗口宽度，留意宽屏下的留白。点击收藏切换按钮状态。

    cover_key 既可接收控件也可接收色彩令牌。paragraphs 按顺序显示文字或控件。通过 action_buttons 连接末尾按钮。
    """
    from InstructionX_UIKit.components import CheckBox
    from InstructionX_UIKit.layouts import create_single_column

    view = create_single_column(
        kicker="阅读笔记", title="控制一行文字的长度",
        paragraphs=["长文应给两侧适当留白。", CheckBox("已阅读排版说明")],
        quote="让阅读的节奏跟随内容变化。", actions=[("收藏", "primary")],
    )
    button = view.action_buttons[0]
    button.setCheckable(True)
    button.toggled.connect(lambda saved: button.setText("已收藏" if saved else "收藏"))
    view.resize(840, 500)
    return view


def sidebar_layout():
    """用常驻导航组织应用的不同页面，在窄窗口里保留图标入口。

    选择工作区或设置，右侧保留各自的控件。点击收起导航后再用图标切页。

    nav_items 使用图标名和标题。把 QStackedWidget 作为 content 传入，可保留各页输入。set_brand_widget() 提供的标记在折叠时仍然可见。
    """
    from PySide6.QtWidgets import QLabel, QStackedWidget
    from InstructionX_UIKit.components import Switch
    from InstructionX_UIKit.layouts import create_sidebar_layout

    pages = QStackedWidget()
    pages.addWidget(QLabel("我的项目"))
    pages.addWidget(Switch(checked=True))
    view = create_sidebar_layout(
        brand="项目中心", nav_items=[("home", "工作区"), ("settings", "设置")], content=pages,
    )
    for index, button in enumerate(view.nav_buttons):
        button.clicked.connect(lambda checked, i=index: pages.setCurrentIndex(i))
    view.resize(900, 520)
    return view


def master_detail():
    """从一组摘要中选择一项，在相邻区域阅读详情。

    选择另一份记录，观察标题和正文同步改变。缩窄后列表会移动到正文上方。

    items 的每一项按标题、摘要、正文排列。set_detail_widget() 可在正文后插入控件。currentChanged 发出索引，清空后为 -1。
    """
    from InstructionX_UIKit.layouts import create_master_detail

    records = [
        ("调整版心", "排版", "阅读区限制最大宽度，保持长文的可读性。"),
        ("检查键盘焦点", "交互", "用 Tab 逐项移动，检查每个按钮的焦点。"),
    ]
    view = create_master_detail(title="审阅记录", items=records, actions=[("下一条", "primary")])
    view.action_buttons[0].clicked.connect(
        lambda: view.set_current_index((view.current_index() + 1) % len(records))
    )
    view.resize(840, 480)
    return view


def split_panel():
    """将目录、条目和内容划分成可拖动的工作区。

    拖动分隔线后选择条目，观察右栏同步变化。缩窄后用下拉框切换条目，再还原窗口，检查分栏比例。

    nav_buttons 提供目录入口，list_widget 提供列表。通过 currentRowChanged 将选择绑定到自己的数据。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.layouts import create_split_panel

    names = ["使用指南", "更新日志"]
    content = QLabel(names[0])
    view = create_split_panel(nav_items=["文档"], list_items=names, content=content)
    view.list_widget.currentTextChanged.connect(content.setText)
    view.nav_buttons[0].clicked.connect(lambda: view.list_widget.setCurrentRow(0))
    view.resize(960, 480)
    return view


def dashboard_grid():
    """把概览数据、趋势和任务分配到十二列网格，突出最重要的读数。

    改变窗口宽度，对照四张指标卡与下面两个区域的跨度变化。

    cards 按顺序占用最多九个位置。宽屏先放四张等宽卡，再放八列和四列、两张半宽、最后一个通栏。使用 set_cards() 传入新的控件组。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.components import Statistic
    from InstructionX_UIKit.layouts import create_dashboard_grid

    metrics = [("总量", 126), ("完成", 98), ("进行中", 21), ("待确认", 7)]
    cards = [Statistic(title=name, value=value) for name, value in metrics]
    cards.extend([QLabel("本周处理趋势"), QLabel("最近更新")])
    view = create_dashboard_grid(cards=cards)
    view.resize(1080, 460)
    return view


def hero_section():
    """为产品入口安排标题、短说明、主次操作和一块可交互的展示区域。

    点击两个操作切换展示内容。缩小宽度后，文案与展示区域自动上下排列。

    illustration 接收宿主创建的 QWidget。仅提供对应的按钮文字时，primary_button 或 secondary_button 才会创建。
    """
    from InstructionX_UIKit.components import Statistic
    from InstructionX_UIKit.layouts import create_hero_section

    total = Statistic(title="已完成", value=36)
    view = create_hero_section(
        kicker="工作周报", title="这一周的进展", subtitle="从不同时间范围了解处理情况。",
        primary_text="本周", secondary_text="上周", illustration=total,
    )
    view.primary_button.clicked.connect(lambda: total.set_value(36))
    view.secondary_button.clicked.connect(lambda: total.set_value(29))
    view.resize(860, 460)
    return view


def centered_container():
    """将操作入口和并列内容限制在居中的阅读区域内。

    单击恢复默认后，三个开关回到初始状态。收窄窗口观察操作区移到标题下方，卡片依次换行。

    cards 可以接收自定义控件。actions 生成的按钮在 action_buttons 中按原顺序排列，具体操作由宿主连接。
    """
    from InstructionX_UIKit.components import CheckBox
    from InstructionX_UIKit.layouts import create_centered_container

    choices = [CheckBox(title) for title in ["自动保存", "同步通知", "完成提醒"]]
    view = create_centered_container(
        title="偏好设置", actions=[("恢复默认", "default")], cards=choices,
    )

    def reset():
        for index, box in enumerate(choices):
            box.setChecked(index == 0)

    view.action_buttons[0].clicked.connect(reset)
    reset()
    view.resize(960, 360)
    return view


def waterfall():
    """按列的累计高度排布不同尺寸的作品，缩短列尾的空白。

    调整窗口宽度，观察原来的项目如何重新分配到不同列。

    传入自定义控件时默认使用尺寸提示，也可设置 card_height 指定排布高度。也可以传入标题、色彩令牌和高度档位。
    """
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.layouts import create_waterfall
    from InstructionX_UIKit.theme import T

    items = []
    for i, units in enumerate([4, 6, 3, 5, 4, 3, 6, 5]):
        item = Button(f"作品 {i + 1}")
        height = units * T("space.8")
        item.setFixedHeight(height)
        item.setProperty("card_height", height)
        items.append(item)
    view = create_waterfall(items=items)
    view.resize(820, 500)
    return view


def media_left_right():
    """在一组图文段落之间切换媒体位置，引导读者按顺序浏览。

    从宽窗口缩到窄窗口，查看每一组媒体如何排到对应的正文上方。

    sections 第三项可传入媒体控件或颜色令牌。指定 link_text 后可通过 link_buttons 按顺序连接每段操作。
    """
    from InstructionX_UIKit.components import CheckBox
    from InstructionX_UIKit.layouts import create_media_left_right

    steps = [CheckBox("已整理"), CheckBox("已核对")]
    view = create_media_left_right(sections=[
        ("整理素材", "按项目给素材分组。", steps[0]),
        ("交付成果", "核对选中的文件后共享。", steps[1]),
    ], link_text="切换状态")
    for button, step in zip(view.link_buttons, steps):
        button.clicked.connect(step.toggle)
    view.resize(840, 480)
    return view


def chat_conversation():
    """用消息列表和输入区组合会话，由宿主接收提交事件并提供回复。

    输入文字后发送。示例在本机统计字符数并追加消息，可继续尝试复制、编辑或删除。

    流式输出先用 add_message() 取得索引，再调用 append_to_message() 追加文本，结束时调用 finish_message()。
    """
    from InstructionX_UIKit.layouts import create_chat_conversation

    view = create_chat_conversation()

    def reply(text):
        user = view.add_message("user", text)
        view.finish_message(user)
        answer = view.add_message("assistant", "", info="本机统计")
        view.append_to_message(answer, f"本次输入共 {len(text)} 个字符。")
        view.finish_message(answer)

    view.messageSubmitted.connect(reply)
    view.resize(780, 520)
    return view
