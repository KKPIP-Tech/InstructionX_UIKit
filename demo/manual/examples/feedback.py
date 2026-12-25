# -*- coding: utf-8 -*-
"""导航、浮层、状态和进度反馈的独立示例。"""


def tabs():
    """把关联内容放进同一窗口的不同标签页。

    点击标签切换页面，试着将 variant 从 line 改为 card 或 segmented。

    沿用 QTabWidget 的参数顺序。addTab() 先传页面再传标题，用 currentChanged 监听索引变化。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.components import Tabs

    tabs = Tabs(variant="line")
    tabs.addTab(QLabel("近期交付"), "概览")
    tabs.addTab(QLabel("项目成员和权限"), "设置")
    tabs.resize(400, 180)
    return tabs


def anchor():
    """在长页面内按章节跳转，并随滚动更新当前章节。

    点击目录中的第二节，再手动滚回第一节，观察目录高亮。

    每个目标必须位于绑定的滚动内容中。稳定的键用于定位，标题可以独立翻译。
    """
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Anchor

    view = QWidget()
    row = QHBoxLayout(view)
    index = Anchor()
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    body = QWidget()
    column = QVBoxLayout(body)
    for key, title in [("intro", "概览"), ("use", "用法")]:
        section = QLabel(title)
        section.setMinimumHeight(300)
        column.addWidget(section)
        index.add_item(key, title, section)
    scroll.setWidget(body)
    index.bind_scroll_area(scroll)
    row.addWidget(index)
    row.addWidget(scroll, 1)
    view.resize(520, 240)
    return view


def breadcrumb():
    """呈现当前位置和层级路径，允许返回上级。

    点击项目或文档，查看路径如何截断到选中的层级。

    itemClicked 同时发出索引和文字。导航时按索引查找原始数据，避免同名目录产生歧义。
    """
    from InstructionX_UIKit.components import Breadcrumb

    path = ["项目", "文档", "排版指南"]
    trail = Breadcrumb(items=path)
    trail.itemClicked.connect(lambda i, text: trail.set_items(path[:i + 1]))
    return trail


def dropdown():
    """把同类次要操作集中在一个菜单中。

    展开格式菜单，选择不同的导出类型，观察按钮文字变化。

    使用 triggered 返回的 key 分派操作。菜单项的显示文字和快捷键可以单独调整。
    """
    from InstructionX_UIKit.components import DropdownButton

    export = DropdownButton("导出格式")
    export.add_item("csv", "表格 CSV")
    export.add_item("json", "结构化数据 JSON")
    export.triggered.connect(lambda key: export.setText(f"导出 {key.upper()}"))
    return export


def nav_menu():
    """按功能组织导航，使用稳定标识连接页面。

    选择不同条目，比较当前项和禁用项的状态。

    add_group() 创建分区，add_item() 通过 group 加入分区。用 currentChanged 得到页面键，再由宿主切换内容。
    """
    from InstructionX_UIKit.components import NavMenu

    menu = NavMenu()
    menu.add_group("项目")
    menu.add_item("overview", "概览", group="项目")
    menu.add_item("files", "文件", group="项目")
    menu.add_item("history", "归档", enabled=False)
    menu.set_current("overview")
    return menu


def page_header():
    """组合页面标题、辅助说明、返回入口和右侧操作。

    点击编辑进入编辑状态，用返回键回到只读状态。

    将操作控件传入 add_action()。backClicked 只表达返回意图，实际路由和未保存检查由宿主决定。
    """
    from InstructionX_UIKit.components import Button, PageHeader

    header = PageHeader("项目设置", subtitle="只读")
    edit = Button("编辑")
    header.add_action(edit)
    edit.clicked.connect(lambda: header.set_subtitle("编辑中"))
    header.backClicked.connect(lambda: header.set_subtitle("只读"))
    return header


def pagination():
    """按总条目数与每页条数生成分页导航。

    切换到下一页，再调整每页条数，查看总页数和当前页的变化。

    页码从 1 开始。收到 currentChanged 或 pageSizeChanged 后，宿主使用当前页和每页条数请求数据。
    """
    from InstructionX_UIKit.components import Pagination

    pager = Pagination(total=126, page_size=10, current=1)
    pager.set_show_size_changer(True, options=[10, 20, 50])
    pager.set_show_jumper(True)
    return pager


def steps():
    """展示分阶段过程中的已完成、当前和后续步骤。

    点击下一步，让当前标记依次推进，再从第一步开始。

    set_current() 使用从 0 开始的索引。是否可以前进、后退或跳过由宿主决定。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, Steps

    view = QWidget()
    column = QVBoxLayout(view)
    steps = Steps()
    for name in ["填写", "核对", "提交"]:
        steps.add_step(name)
    steps.set_current(0)
    advance = Button("下一步")
    advance.clicked.connect(lambda: steps.set_current((steps.current() + 1) % 3))
    column.addWidget(steps)
    column.addWidget(advance)
    view.resize(420, 140)
    return view


def alert():
    """在内容附近持续提示需要关注的状态。

    点击重试，观察警告转换为成功提示。

    通过 set_type() 与 set_title() 一起更新语义和说明。可关闭时启用 closable 并监听 closed。
    """
    from InstructionX_UIKit.components import Alert

    alert = Alert(type="warning", title="尚未同步", description="上次连接中断")

    def retry():
        alert.set_type("success")
        alert.set_title("同步完成")
        alert.set_description("内容已经更新")

    alert.add_action("重试", retry)
    return alert


def dialog():
    """请求一次明确的确认，并异步接收结果。

    点击应用设置，分别测试取消和确定。原窗口中的按钮会显示结果。

    Dialog.confirm() 返回对话框，无需自行启动事件循环。on_result 收到布尔值后再更新宿主状态。
    """
    from InstructionX_UIKit.components import Button, Dialog

    apply = Button("应用设置")

    def result(ok):
        apply.setText("已应用" if ok else "已取消")

    apply.clicked.connect(lambda: Dialog.confirm(
        apply.window(), "应用设置", "要保存这次更改吗？", on_result=result
    ))
    return apply


def drawer():
    """从窗口边缘打开上下文面板，保留主页面位置。

    打开筛选面板，拖动内侧边缘调整宽度，关闭后再次打开。

    将抽屉绑定到宿主窗口以覆盖正确的区域。复用同一实例，关闭后可以保留表单内容。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, CheckBox, Drawer

    view = QWidget()
    column = QVBoxLayout(view)
    trigger = Button("筛选")
    column.addWidget(trigger)
    column.addStretch()
    panel = Drawer(view, position="right", size=280, title="筛选")
    panel.set_content(CheckBox("只看未完成"))
    trigger.clicked.connect(panel.open)
    view.resize(640, 400)
    return view


def notification():
    """在窗口边缘显示带标题和详细说明的通知。

    连续点击生成预览，检查多条通知的堆叠和自动消失。

    第一个参数提供定位锚点。duration 以毫秒计，设为 0 时由用户或宿主显式关闭。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, Notification

    view = QWidget()
    column = QVBoxLayout(view)
    trigger = Button("生成预览")
    column.addWidget(trigger)
    column.addStretch()
    trigger.clicked.connect(lambda: Notification.success(
        view, "已就绪", "现在可以查看预览。", duration=3000
    ))
    view.resize(600, 360)
    return view


def message():
    """用短消息确认操作已经完成，避免打断接下来的输入。

    点击保存草稿，等待两秒，观察消息自动消失。

    Message.success() 等便捷方法以窗口作为定位参考。需要较长说明时使用 Notification。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, Message

    view = QWidget()
    column = QVBoxLayout(view)
    save = Button("保存草稿")
    column.addWidget(save)
    save.clicked.connect(lambda: Message.success(view, "草稿已保存", duration=2000))
    view.resize(400, 220)
    return view


def popconfirm():
    """在操作入口附近完成一次轻量确认。

    点击归档，分别选择取消和确认，观察触发按钮的文字变化。

    将按钮作为锚点传给 confirm()。on_result 的参数为布尔值，只在确认分支中修改业务数据。
    """
    from InstructionX_UIKit.components import Button, Popconfirm

    archive = Button("归档")

    def result(ok):
        archive.setText("已归档" if ok else "归档")

    archive.clicked.connect(lambda: Popconfirm.confirm(
        archive, "将此项目移入归档？", on_result=result
    ))
    return archive


def result():
    """在一个操作结束时给出明确结果和后续入口。

    点击查看详情，观察副标题如何补充结果信息。

    用 status 表达成功或异常状态，用文字说明原因。add_action() 返回按钮，可继续设置可用状态。
    """
    from InstructionX_UIKit.components import ResultView

    result = ResultView(status="success", title="导入成功", subtitle="已更新清单")
    result.add_action("查看详情", lambda: result.set_subtitle("新增 12 行，更新 3 行"))
    return result


def skeleton():
    """在内容到达前预留接近最终排版的占位区域。

    观察头像、标题和正文的占位动画，一秒后切换到正文。

    加载结束后停止动画并切换内容。实际应用中用数据到达信号代替示例定时器。
    """
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QLabel, QStackedWidget
    from InstructionX_UIKit.components import Skeleton

    view = QStackedWidget()
    loading = Skeleton(avatar=True, rows=3, active=True)
    view.addWidget(loading)
    view.addWidget(QLabel("林岚 · 项目进展已更新"))

    def ready():
        loading.stop()
        view.setCurrentIndex(1)

    QTimer.singleShot(1200, view, ready)
    view.resize(360, 140)
    return view


def spinner():
    """为尚不能估计完成比例的工作提供等待反馈。

    运行后等待短暂转动，观察加载状态和提示一起结束。

    已知准确进度时优先用 ProgressBar。使用 Spinner 时应在成功、出错、取消三条路径上结束等待。
    """
    from PySide6.QtCore import QTimer
    from InstructionX_UIKit.components import Spinner

    loading = Spinner(size="md", tip="正在读取")

    def finish():
        loading.set_tip("读取完成")
        loading.stop()

    QTimer.singleShot(1600, loading, finish)
    return loading


def progress_bar():
    """用水平进度条呈现可测量的完成比例。

    拖动下方滑块，观察条形长度和百分比文字同步变化。

    setValue() 更新进度。使用 setFormat() 自定义读数，resetFormat() 恢复默认显示。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import ProgressBar, Slider

    view = QWidget()
    column = QVBoxLayout(view)
    progress = ProgressBar(value=40)
    progress.setFormat("完成 %p%")
    scale = Slider(value=40)
    scale.valueChanged.connect(progress.setValue)
    column.addWidget(progress)
    column.addWidget(scale)
    return view


def circle_progress():
    """在有限的横向空间内显示环形完成比例。

    把滑块拖到最右端，再向左拖动，观察成功状态如何恢复。

    set_value() 负责数值，set_status() 控制语义状态。width 是环的整体尺寸，stroke 控制线宽。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import CircleProgress, Slider

    view = QWidget()
    column = QVBoxLayout(view)
    ring = CircleProgress(value=65, width=100, stroke=8)
    scale = Slider(value=65)

    def update(value):
        ring.set_value(value)
        ring.set_status("success" if value == 100 else "normal")

    scale.valueChanged.connect(update)
    column.addWidget(ring)
    column.addWidget(scale)
    return view


def tour():
    """引导用户逐步认识窗口中的关键入口。

    点击开始引导，使用下一步查看第二个目标，再试一次中途跳过。

    在窗口显示并完成布局后启动引导。finished 和 skipped 可分别记录完成和跳过，记录由宿主保存。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button, LineEdit, Tour

    view = QWidget()
    column = QVBoxLayout(view)
    name = LineEdit(placeholder="项目名称")
    start = Button("开始引导")
    column.addWidget(name)
    column.addStretch()
    column.addWidget(start)
    guide = Tour(view)
    guide.add_step(name, "填写名称", "在这里输入项目名称。")
    guide.add_step(start, "重新查看", "之后可以再次打开引导。")
    start.clicked.connect(lambda: guide.start())
    view.resize(640, 420)
    return view
