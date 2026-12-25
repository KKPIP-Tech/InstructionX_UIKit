# -*- coding: utf-8 -*-
"""展示、阅读与信息组织示例。"""


def avatar():
    """用文字或图像标识个人和团队。

    运行后查看方形头像，试着把 shape 改为 circle，或者将显示文字改为姓名缩写。

    头像的尺寸由 size 控制。传入可用图片时用 set_image()，无图片时可用 set_text() 提供文字。
    """
    from InstructionX_UIKit.components import Avatar

    avatar = Avatar("林", size="lg", shape="square")
    avatar.setAccessibleName("林岚的头像")
    return avatar


def badge():
    """在已有操作控件旁标注未读数或提示点。

    点击收件箱逐次减少未读数。超过上限时会显示带加号的计数。

    让 Badge 持有原控件，并把 Badge 加入布局。只强调有无更新时可改用 set_dot(True)。
    """
    from InstructionX_UIKit.components import Badge, Button

    inbox = Button("收件箱")
    badge = Badge(widget=inbox, count=11, max_count=9)
    inbox.clicked.connect(lambda: badge.set_count(max(0, badge.count() - 1)))
    return badge


def card():
    """在同一块内容区域中组织标题、正文和操作。

    将鼠标移入卡片，再点击收藏，查看卡片标题变化。

    单个正文控件用 set_widget()，多个控件用 body_layout() 排列，附加操作可以放在 set_extra() 或 set_footer()。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.components import Button, Card

    card = Card("排版规范", hoverable=True)
    card.set_widget(QLabel("标题、正文与注释的字号约定"))
    star = Button("收藏", variant="text")
    star.setCheckable(True)
    star.toggled.connect(lambda on: card.set_title("已收藏 · 排版规范" if on else "排版规范"))
    card.set_extra(star)
    return card


def descriptions():
    """用标签和值展示一条记录的多个属性。

    放宽或缩窄示例窗口，比较默认列数与显式指定 column=2 的排布。

    set_items() 批量替换内容，add_item() 补充单项。自适应列数可使用 column=0。
    """
    from InstructionX_UIKit.components import Descriptions

    details = Descriptions(title="交付信息", column=0, bordered=True)
    details.set_items([("编号", "D-26"), ("负责人", "林岚"), ("状态", "复核中")])
    details.add_item("地区", "杭州")
    return details


def list_view():
    """按顺序展示可选择的文本条目。

    用方向键移动当前行，查看窗口提示中的选中项。

    add_items() 适合纯文本列表。currentTextChanged 直接提供当前文字，使用 currentRow() 可获得行号。
    """
    from InstructionX_UIKit.components import ListWidget

    folders = ListWidget()
    folders.add_items(["最近使用", "个人文档", "团队共享"])
    folders.currentTextChanged.connect(folders.setToolTip)
    folders.setCurrentRow(0)
    return folders


def table():
    """把二维记录展示为带标题的表格。

    点击表头排序，再次点击反转排序方向。打开其他页时可用 set_data() 换入新数据。

    表头和每行数据的列顺序要一致。只显示常规单元格时可直接用 Table，大数据或复杂筛选可选 DataGrid。
    """
    from InstructionX_UIKit.components import Table

    table = Table(sortable=True)
    table.set_data(["条目", "状态"], [
        ["A-02", "进行中"], ["A-01", "已完成"], ["B-03", "待处理"],
    ])
    table.set_empty_text("没有符合条件的记录")
    return table


def tree():
    """按父子层级展示可展开、可选中的条目。

    收起文档目录，再展开并勾选其中一个文件。

    add_item() 返回节点对象，可以把它传给下一次调用的 parent。首次填充后按需调用 expand_all()。
    """
    from InstructionX_UIKit.components import Tree

    tree = Tree(checkable=True)
    docs = tree.add_item("文档")
    tree.add_item("安装指南", parent=docs)
    tree.add_item("快捷键", parent=docs)
    tree.expand_all()
    return tree


def timeline():
    """沿一条时间轴展示按顺序发生的事件。

    运行示例查看已完成节点和待处理尾项。再添加一个节点，比较事件顺序。

    时间文字由调用方格式化，控件保留添加顺序。用 set_pending() 更新末尾状态，避免把等待项当作已完成事件。
    """
    from InstructionX_UIKit.components import Timeline

    events = Timeline(pending="等待验收")
    events.add_item("提交设计", time="09:20")
    events.add_item("评审通过", time="10:45", color="success")
    return events


def statistic():
    """突出一个关键数字，同时标出单位和变化趋势。

    对照数字和趋势，尝试将趋势改为负数，观察方向与语义色。

    传入数值后用 precision 控制小数位。set_trend() 的单位是百分比，没有对比数据时用 clear_trend()。
    """
    from InstructionX_UIKit.components import Statistic

    hours = Statistic(title="本周专注", value=26.5, precision=1)
    hours.set_suffix("小时")
    hours.set_trend(8.2)
    return hours


def calendar():
    """在界面内持续展示月历，支持浏览和选择日期。

    切换月份，按方向键移动选中日期，再点击另一天。

    监听 selectionChanged 后调用 selectedDate() 获取 QDate。只需要紧凑输入时可使用 DatePicker。
    """
    from InstructionX_UIKit.components import Calendar

    calendar = Calendar(framed=True)
    calendar.selectionChanged.connect(
        lambda: calendar.setToolTip(calendar.selectedDate().toString("yyyy-MM-dd"))
    )
    return calendar


def carousel():
    """让同一块区域可以在多个页面之间切换。

    用左右箭头切页，再把指针移入轮播区，观察自动播放暂停。

    add_page() 接受任意 QWidget。autoplay 的单位是毫秒，设置为 0 可以关闭自动播放。
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.components import Carousel

    slides = Carousel(autoplay=3000)
    for title in ["选择项目", "设置参数", "导出文件"]:
        page = QLabel(title)
        page.setAlignment(Qt.AlignCenter)
        slides.add_page(page)
    slides.resize(420, 180)
    return slides


def image_view():
    """显示本地图像，并响应点击动作。

    点击图像，从星形切换到心形。替换成你的图片路径也可以。

    set_source() 支持路径或位图。加载失败时可检查 is_failed()，再次传入有效图像即可更新。
    """
    from InstructionX_UIKit import get_icon
    from InstructionX_UIKit.components import ImageView
    from InstructionX_UIKit.theme import T, ThemeManager

    class Picture(ImageView):
        def __init__(self):
            super().__init__()
            self.symbol = "star"
            self.clicked.connect(self.choose)
            ThemeManager.instance().theme_changed.connect(self.refresh)
            self.refresh()

        def choose(self):
            self.symbol = "heart"
            self.refresh()

        def refresh(self):
            icon = get_icon(self.symbol, size=96, color=T("color.primary"))
            self.set_source(icon.pixmap(96, 96))

    view = Picture()
    view.resize(160, 160)
    return view


def qrcode_view():
    """把短文本编码为本地生成的二维码。

    运行示例，用扫码工具读取内容。修改文本后再次运行，图案会随之改变。

    文本更新用 set_text()。要在打印、复制或保存时获取位图，使用 to_pixmap()，导出位置由宿主决定。
    """
    from InstructionX_UIKit.components import QRCodeView

    code = QRCodeView("InstructionX UIKit", size=180, error_correction="M")
    return code


def comment():
    """展示带有作者、时间、操作和回复的评论。

    点击回复，查看缩进的子评论。再次点击不会插入重复回复。

    action_triggered 提供操作文字。示例在本地创建回复，应用可以在保存成功后再调用 add_reply()。
    """
    from InstructionX_UIKit.components import CommentView

    thread = CommentView("林岚", "这条建议已采纳。", time="10:30", actions=["回复"])

    def reply(action):
        if action == "回复" and not thread.reply_count():
            thread.add_reply(CommentView("陈舟", "收到，谢谢。"))

    thread.action_triggered.connect(reply)
    return thread


def collapse():
    """让用户按需展开内容，节省页面空间。

    先展开第二项，再返回第一项，观察手风琴模式的互斥关系。

    add_panel() 返回面板索引。保留索引以便调用 set_expanded()，需要多个面板同时展开时关闭 accordion。
    """
    from InstructionX_UIKit.components import Collapse

    faq = Collapse(accordion=True)
    faq.add_panel("准备工作", "检查输入文件。", expanded=True)
    faq.add_panel("导出结果", "选择目标目录后保存。")
    return faq


def empty():
    """说明当前为何没有内容，并给出可以立即执行的下一步。

    点击重新检查，查看状态描述更新。

    set_action() 接收文字和回调。需要两个以上操作时，可以用 set_action_widget() 提供自定义控件。
    """
    from InstructionX_UIKit.components import Empty

    empty = Empty(title="收件箱", description="暂时没有邮件")
    empty.set_action("重新检查", lambda: empty.set_description("已检查，没有新邮件"))
    return empty


def tooltip():
    """为已有控件补充短暂显示的文字提示。

    把指针停留在导出按钮上，再移出，观察提示的出现和消失。

    set_tooltip() 接受普通文本。关键信息应直接显示在界面上，确保键盘和触屏用户也能看到。
    """
    from InstructionX_UIKit.components import Button, set_tooltip

    export = Button("导出")
    set_tooltip(export, "保存为 UTF-8 编码的 CSV 文件", title="导出表格")
    return export


def popover():
    """相对触发控件显示可容纳自定义内容的气泡。

    点击详情，在窗口靠近屏幕边缘时再次打开，查看可用空间如何影响位置。

    将锚点作为父控件保留弹层。show_for() 接收期望方位，set_shadow() 可设置阴影层级或传 None 关闭。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.components import Button, Popover

    anchor = Button("查看详情")
    popover = Popover("同步状态", QLabel("所有更改已保存。"), parent=anchor)
    popover.set_shadow("md")
    anchor.clicked.connect(lambda: popover.show_for(anchor, placement="bottom"))
    return anchor


def markdown_view():
    """以 Markdown 排版标题、列表、代码和链接。

    运行后选择一段文字，再查看后续追加的列表项。

    set_markdown() 替换完整内容。接收分块数据时按顺序调用 append_markdown()，由宿主决定链接打开方式。
    """
    from InstructionX_UIKit.components import MarkdownView

    article = MarkdownView("## 快速开始\n\n- 安装依赖\n")
    article.append_markdown("- 调用 `ThemeManager.instance().apply(app)`\n")
    article.resize(480, 240)
    return article
