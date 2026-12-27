# -*- coding: utf-8 -*-
"""令牌、图标、原生控件和两类动画的入门示例。"""


def tokens():
    """用语义令牌统一颜色和尺寸，让界面自然适应亮暗主题。

    点击切换主题，观察背景、按钮和布局。再次点击返回原主题。

    先调用 ThemeManager.apply()，再读取 T()。动态绘制时每次从当前主题取色，已经生成的位图在 theme_changed 时更新。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.theme import T, ThemeManager

    view = QWidget()
    column = QVBoxLayout(view)
    pad = T("layout.page.pad")
    column.setContentsMargins(pad, pad, pad, pad)
    toggle = Button("切换主题", variant="primary")
    toggle.clicked.connect(ThemeManager.instance().toggle)
    column.addWidget(toggle)
    return view


def i18n():
    """为单个组件替换默认文字，使用命名占位符显示动态字数。

    编辑文字，观察下方的空态说明和字数提示。点「恢复默认」清除这两个组件的覆盖设置。

    set_translations 只替换 root 范围内的文案表。输入框里的内容由应用管理，清除覆盖会保留已输入的文字。
    """
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
    from InstructionX_UIKit import set_translations
    from InstructionX_UIKit.components import Button, Empty, TextArea
    from InstructionX_UIKit.theme import T

    view = QWidget()
    column = QVBoxLayout(view)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(T("layout.gutter"))
    editor = TextArea(placeholder="输入自定义空态说明", show_count=True, parent=view)
    editor.setPlainText("没有符合条件的文件")
    empty = Empty(parent=view)
    apply = Button("应用文案", variant="primary", parent=view)
    reset = Button("恢复默认", parent=view)
    actions = QHBoxLayout()
    actions.setSpacing(T("layout.inline.gap"))
    actions.addWidget(apply)
    actions.addWidget(reset)
    actions.addStretch()
    column.addWidget(editor)
    column.addLayout(actions)
    column.addWidget(empty)

    def preview():
        set_translations({
            "empty.description": editor.toPlainText(),
            "text_area.count": "已输入 {count} 个字符",
        }, root=view)

    editor.textChanged.connect(preview)
    apply.clicked.connect(preview)
    reset.clicked.connect(lambda: set_translations(None, root=view))
    preview()
    return view


def icon_library():
    """按名称检索矢量图标，并在按钮中提供可读的操作名称。

    查看搜索图标的轮廓。替换名称或描边宽度，比较不同尺寸下的视觉重量。

    search_icons() 按名称子串查找候选。get_icon() 返回 QIcon，传入语义颜色能让图标与界面协调。
    """
    from InstructionX_UIKit import get_icon, search_icons
    from InstructionX_UIKit.components import IconButton
    from InstructionX_UIKit.theme import T

    names = search_icons("search")
    icon = get_icon("search", size=20, color=T("color.primary"), stroke_width=1.5)
    button = IconButton(icon, accessible_name="搜索")
    button.setToolTip(f"共有 {len(names)} 个相关图标")
    return button


def basic_widgets():
    """将 UIKit 主题应用到现有的 Qt Widgets 界面。

    转动表盘，尝试用方向键精调，检查下方数值是否实时更新。

    Qt 原生类继续使用标准属性和信号。界面可以混合 QWidget、UIKit 组件与自定义布局。
    """
    from PySide6.QtWidgets import QDial, QVBoxLayout, QWidget
    from InstructionX_UIKit.components import ProgressBar

    view = QWidget()
    column = QVBoxLayout(view)
    dial = QDial()
    dial.setRange(0, 100)
    dial.setNotchesVisible(True)
    progress = ProgressBar()
    dial.valueChanged.connect(progress.setValue)
    dial.setValue(35)
    column.addWidget(dial)
    column.addWidget(progress)
    view.resize(300, 220)
    return view


def anim_property():
    """为已经存在的控件增加一次强调、入场或转场效果。

    点击按钮触发脉冲，调整 duration 后重新运行，观察节奏变化。

    控件显示并布局完成后再运行动画。需要提前停止时保留返回的动画对象，离开页面时停止循环。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.anim import pulse
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.theme import T

    view = QWidget()
    column = QVBoxLayout(view)
    pad = T("space.8")
    column.setContentsMargins(pad, pad, pad, pad)
    button = Button("播放脉冲", variant="primary")
    button.clicked.connect(lambda: pulse(button, duration=650))
    column.addWidget(button)
    return view


def anim_painted():
    """把自绘动画作为独立控件嵌入现有布局。

    点击停止和播放，观察圆点运动。调整 period 可以改变一轮动画所需的时间。

    自绘动画的触发方式随类型而异。循环类在隐藏或切页时应暂停，恢复页面时只启动确实需要的动画。
    """
    from PySide6.QtWidgets import QHBoxLayout, QWidget
    from InstructionX_UIKit.anim import BouncingDots
    from InstructionX_UIKit.components import Button

    view = QWidget()
    row = QHBoxLayout(view)
    dots = BouncingDots(count=3, period=720)
    play = Button("播放")
    stop = Button("停止")
    play.clicked.connect(lambda: dots.start())
    stop.clicked.connect(lambda: dots.stop())
    for part in [dots, play, stop]:
        row.addWidget(part)
    dots.start()
    return view
