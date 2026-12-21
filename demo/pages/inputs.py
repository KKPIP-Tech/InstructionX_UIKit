# -*- coding: utf-8 -*-
"""输入与按钮组件的独立演示页，覆盖主要变体。

页面 = 标题 + 说明 + 分区演示（变体 / 尺寸 / 状态），紧凑排布。
所有组件基于全局 QSS 与令牌，亮 / 暗主题切换自动换肤。
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from InstructionX_UIKit.components.auto_complete import AutoComplete
from InstructionX_UIKit.components.budget_slider import (
    BudgetSliderGroup, BudgetSpec)
from InstructionX_UIKit.components.button import Button
from InstructionX_UIKit.components.cascader import Cascader
from InstructionX_UIKit.components.checkbox import CheckBox
from InstructionX_UIKit.components.color_picker import ColorPicker
from InstructionX_UIKit.components.combo_box import ComboBox
from InstructionX_UIKit.components.date_picker import DatePicker
from InstructionX_UIKit.components.form import FormLayout
from InstructionX_UIKit.components.hold_to_button import HoldToButton
from InstructionX_UIKit.components.icon_button import IconButton
from InstructionX_UIKit.components.line_edit import LineEdit
from InstructionX_UIKit.components.radio import RadioButton, RadioGroup
from InstructionX_UIKit.components.rating import Rating
from InstructionX_UIKit.components.segmented import SegmentedControl
from InstructionX_UIKit.components.slider import Slider
from InstructionX_UIKit.components.spin_box import DoubleSpinBox, SpinBox
from InstructionX_UIKit.components.switch import Switch
from InstructionX_UIKit.components.text_area import TextArea
from InstructionX_UIKit.components.time_picker import TimePicker
from InstructionX_UIKit.components.transfer import Transfer
from InstructionX_UIKit.components.upload import UploadWidget

from InstructionX_UIKit.theme import T

from .attachment_composer import create_page as create_composer_page
from .common import ExamplePair, Section, flow_row, hint_label, make_page, row
from .playground import PlaygroundPanel, swap_widget, with_playground


def _disabled(widget) -> QWidget:
    widget.setEnabled(False)
    return widget


# ---------------------------------------------------------------------------
# 各组件页面
# ---------------------------------------------------------------------------

def create_button_page() -> QWidget:
    variants = Section("变体 variant")
    variants.layout().addWidget(row(*[
        Button(t, variant=v) for t, v in
        (("主要", "primary"), ("默认", "default"), ("虚线", "dashed"),
         ("文字", "text"), ("链接", "link"), ("危险", "danger"))]))
    sizes = Section("尺寸 / 状态")
    sizes.layout().addWidget(row(
        Button("小号", size="sm"), Button("中号", size="md"),
        Button("大号", size="lg"), Button("加载中", variant="primary", loading=True),
        _disabled(Button("禁用", variant="primary"))))
    sizes.layout().addWidget(Button("块级按钮 block", variant="primary", block=True))
    shapes = Section("形状 shape")
    circles = [Button("+", shape="circle", variant="primary", size=size)
               for size in ("sm", "md", "lg")]
    loading = Button("+", shape="circle", variant="primary", loading=True)
    loading.setAccessibleName("正在添加")
    shapes.layout().addWidget(row(
        Button("圆角", shape="round"), *circles, loading,
        Button("胶囊", shape="round", variant="primary")))
    return make_page("Button 按钮", "六种变体、三种尺寸，支持加载态、块级与圆角 / 圆形。",
                     [variants, sizes, shapes])


def create_icon_button_page() -> QWidget:
    s1 = Section("图标与形状")
    s1.layout().addWidget(row(
        IconButton(text="+", variant="primary", shape="circle"),
        IconButton(text="×", variant="danger", shape="circle"),
        IconButton(text="?", shape="circle"),
        IconButton(text="★", variant="default"),
        IconButton(text="⚙", shape="round", variant="primary")))
    s2 = Section("尺寸 / 禁用")
    s2.layout().addWidget(row(
        IconButton(text="+", size="sm"), IconButton(text="+", size="md"),
        IconButton(text="+", size="lg"),
        _disabled(IconButton(text="+", variant="primary", shape="circle"))))
    return make_page("IconButton 图标按钮", "QToolButton 封装，支持文本符号 / QIcon，变体、尺寸与形状。",
                     [s1, s2])


def create_checkbox_page() -> QWidget:
    s = Section("状态")
    tri = CheckBox("部分选中（三态）", tristate=True)
    tri.set_check_state(Qt.PartiallyChecked)
    s.layout().addWidget(row(
        CheckBox("未选中"), CheckBox("已选中", checked=True), tri,
        _disabled(CheckBox("禁用", checked=True))))
    return make_page("CheckBox 复选框", "QSS 自绘指示框，支持三态与禁用态。", [s])


def create_hold_to_button_page() -> QWidget:
    publish = HoldToButton(
        "按住发布预览", title="发布预览", icon="send", color="success",
        description="生成只读预览，组内成员可查看最新改动。",
        name="海岸设计组", detail="3 个页面 · 2 条改动", badge="海",
        holding_text="准备发布 · {percent}%", done_text="已确认发布",
    )
    remove = HoldToButton(
        "按住删除工作区", title="删除工作区", icon="trash", color="danger",
        description="删除后，工作区中的文件和历史版本将无法恢复。",
        name="海岸设计组", detail="12 个文件 · 3 个版本", badge="海",
        holding_text="再按住 {seconds} 秒删除", done_text="已确认删除",
    )
    settings = Section("自定义长按按钮", description=(
        "下方按钮可独立选色和改文案。{seconds} 表示剩余秒数，{percent} 表示当前百分比。"))
    compact = HoldToButton("按住同步", holding_text="同步准备中 · {percent}%", done_text="已确认同步",
                           size="md", parent=settings)
    roles = ("primary", "success", "warning", "danger")
    colors = SegmentedControl(["主色", "成功", "警告", "危险", "自定义"], parent=settings)
    colors.setAccessibleName("进度颜色")
    picker = ColorPicker(T("color.primary"), parent=settings)
    picker.setAccessibleName("自定义进度色")
    fields = []
    for label, text in (("待机", compact.text()), ("长按中", compact.holding_text()),
                        ("完成", compact.done_text())):
        edit = LineEdit(text, placeholder=label, parent=settings)
        edit.setAccessibleName(label + "文案")
        if label == "长按中":
            edit.setMinimumWidth(T("space.16") * 4)
        fields.append(edit)
    settings.layout().addWidget(flow_row(QLabel("进度颜色"), colors, picker))
    settings.layout().addWidget(flow_row(*(row(QLabel(e.placeholderText()), e) for e in fields)))
    settings.layout().addWidget(compact)
    times = (800, 1500, 3000)
    duration = SegmentedControl(["0.8 秒", "1.5 秒", "3 秒"], current=1, parent=settings)
    duration.setAccessibleName("长按时长")
    reduced = CheckBox("减少动效", parent=settings)
    clear = Button("重新体验", parent=settings)
    status = hint_label("尚未确认，所有操作仅作演示。")
    status.setAccessibleName("模拟操作结果")
    settings.layout().addWidget(flow_row(QLabel("统一时长"), duration, reduced, clear))
    settings.layout().addWidget(status)
    examples = (publish, remove, compact)

    def set_duration(index):
        for item in examples:
            item.set_duration(times[index])

    def change_text():
        compact.set_text(fields[0].text(), fields[2].text(), holding_text=fields[1].text())

    def change_color(index):
        compact.set_color(roles[index] if index < len(roles) else picker.color())

    def pick_color(value):
        colors.set_current(len(roles))
        compact.set_color(value)

    def reset():
        for item in examples:
            item.reset()
        status.setText("尚未确认，所有操作仅作演示。")

    for item in examples:
        reduced.toggled.connect(item.set_reduced_motion)
        item.canceled.connect(lambda: status.setText("已取消，本次操作未执行。"))
    for edit in fields:
        edit.textChanged.connect(change_text)
    picker.colorChanged.connect(pick_color)
    colors.currentChanged.connect(change_color)
    duration.currentChanged.connect(set_duration)
    publish.confirmed.connect(lambda: status.setText("已收到发布预览的确认，未实际发布。"))
    remove.confirmed.connect(lambda: status.setText("已收到删除「海岸设计组」的确认，未实际删除。"))
    compact.confirmed.connect(lambda: status.setText("自定义按钮已发出确认信号。"))
    clear.clicked.connect(reset)
    return make_page(
        "HoldToButton 长按操作按钮",
        "按住鼠标左键、空格或回车直至填满。提前松开会回退，按 Esc 立即取消。业务由调用方处理。",
        [ExamplePair(publish, remove), settings],
    )


def create_radio_page() -> QWidget:
    s = Section("单选组")
    group = RadioGroup()
    radios = [group.add_button(t, id=i + 1) for i, t in
              enumerate(("方案一", "方案二", "方案三"))]
    group.set_checked_id(2)
    s.layout().addWidget(row(*(radios + [_disabled(RadioButton("禁用"))])))
    return make_page("RadioButton 单选框", "RadioGroup 按 id 管理互斥选择，支持按文案选中。", [s])


def create_switch_page() -> QWidget:
    s = Section("开关")
    s.layout().addWidget(row(
        Switch(checked=True), Switch(checked=False),
        Switch(checked=True, size="sm"),
        _disabled(Switch(checked=True))))
    return make_page("Switch 开关", "自绘滑块开关，带过渡动画，sm / md 两种尺寸。", [s])


def create_line_edit_page() -> QWidget:
    s1 = Section("基础与前后缀")
    le1 = LineEdit(placeholder="请输入用户名", clearable=True)
    le2 = LineEdit("user", clearable=True)
    le2.set_prefix_icon("@")
    le2.set_suffix_icon(".com")
    for w in (le1, le2):
        w.setMinimumWidth(200)
    s1.layout().addWidget(row(le1, le2))
    s2 = Section("密码 / 错误 / 禁用 / 尺寸")
    pwd = LineEdit("secret")
    pwd.set_password_mode(True)
    err = LineEdit("错误内容")
    err.set_error(True)
    pwd.setMinimumWidth(180)
    err.setMinimumWidth(180)
    s2.layout().addWidget(row(pwd, err, _disabled(LineEdit("禁用"))))
    s2.layout().addWidget(row(LineEdit(placeholder="小号", size="sm"),
                              LineEdit(placeholder="大号", size="lg")))
    return make_page("LineEdit 输入框", "前后缀图标、清除按钮、密码切换、error 红色边框。",
                     [s1, s2])


def create_text_area_page() -> QWidget:
    s = Section("自适应高度 + 字数统计")
    ta = TextArea(placeholder="介绍一下自己（自适应高度 + 字数统计）",
                  auto_height=True, min_rows=2, max_rows=5,
                  max_length=120, show_count=True)
    ta.setPlainText("这是一段示例文本，演示自适应高度与右下角的字数统计。")
    ta.setMinimumWidth(360)
    s.layout().addWidget(row(ta, _disabled(TextArea(placeholder="禁用"))))
    return make_page("TextArea 文本域", "自适应高度、最大长度与字数统计。", [s])


def create_spin_box_page() -> QWidget:
    s = Section("数字调节框")
    s.layout().addWidget(row(
        SpinBox(minimum=0, maximum=99, value=5, size="sm"),
        SpinBox(minimum=0, maximum=99, value=42),
        SpinBox(minimum=0, maximum=99, value=8, size="lg"),
        DoubleSpinBox(minimum=0, maximum=99, value=19.9, suffix=" 元"),
        _disabled(SpinBox(value=7))))
    return make_page("SpinBox 数字框", "整数与小数调节框，统一高度与按钮样式。", [s])


def create_double_spin_box_page() -> QWidget:
    s = Section("小数精度与单位", description="用方向键调节数值，或直接输入小数。")
    rate = DoubleSpinBox(minimum=0.25, maximum=4, value=1.25, step=0.25,
                         decimals=2, suffix=" 倍", parent=s)
    rate.setAccessibleName("播放倍速")
    result = hint_label("")

    def show_rate(value: float) -> None:
        result.setText(f"播放 1 分钟内容需 {60 / value:.1f} 秒")

    rate.valueChanged.connect(show_rate)
    show_rate(rate.value())
    s.layout().addWidget(flow_row(rate, result))
    sizes = Section("不同尺寸与步长")
    sizes.layout().addWidget(flow_row(
        DoubleSpinBox(value=3.125, step=0.125, decimals=3, suffix=" mm",
                      size="sm", parent=sizes),
        DoubleSpinBox(minimum=-20, value=-1.5, step=0.5, decimals=1,
                      suffix=" °C", parent=sizes),
        DoubleSpinBox(maximum=100, value=62.5, step=2.5, decimals=1,
                      suffix=" %", size="lg", parent=sizes),
        _disabled(DoubleSpinBox(value=19.9, suffix=" 元", parent=sizes))))
    return make_page("DoubleSpinBox 小数框", "可分别指定取值范围、步长、小数位和单位。",
                     [s, sizes])


def create_combo_box_page() -> QWidget:
    s = Section("下拉框")
    s.layout().addWidget(row(
        ComboBox(["北京", "上海", "广州"], size="sm"),
        ComboBox(["北京", "上海", "广州"]),
        ComboBox(["苹果", "香蕉", "橙子"], searchable=True,
                 placeholder="搜索水果", size="lg"),
        _disabled(ComboBox(["不可用"]))))
    return make_page("ComboBox 下拉框", "下拉样式、搜索过滤选项与非法输入回退。", [s])


def create_slider_page() -> QWidget:
    s = Section("滑块")
    sl = Slider(minimum=0, maximum=100, value=45)
    sl.set_ticks(10)
    sl.setMinimumWidth(320)
    dis = Slider(value=30)
    dis.setMinimumWidth(220)
    dis.setEnabled(False)
    s.layout().addWidget(row(sl, dis))
    return make_page("Slider 滑块", "刻度与数值提示，QSS 精致滑轨。", [s])


def create_budget_slider_page() -> QWidget:
    # -- 基础：收紧预算后各行共享 120 的上限 --------------------------------
    s1 = Section("基础 · 预算收紧")
    group1 = BudgetSliderGroup(specs=[
        BudgetSpec("甲", maximum=40, value=22, suffix=" 万"),
        BudgetSpec("乙", maximum=40, value=18, suffix=" 万"),
        BudgetSpec("丙", maximum=50, value=30, suffix=" 万"),
        BudgetSpec("丁", maximum=50, value=20, suffix=" 万"),
    ], cap=120)  # Σmax=180，收紧到 120 后预算墙才生效
    info1 = hint_label("", role="secondary")

    def _update_info1(total, cap, remaining):
        info1.setText(f"合计 {total:.0f} / 上限 {cap:.0f} · 剩余 {remaining:.0f}"
                      "（拖过绿色预算块右缘即被预算墙拦下并闪白光）")

    group1.budgetChanged.connect(_update_info1)
    _update_info1(group1.total, group1.cap, group1.remaining)
    s1.layout().addWidget(group1)
    s1.layout().addWidget(info1)

    # -- 百分比：五段比例合计 100% ------------------------------------------
    s2 = Section("百分比 · 合计 100%")
    group2 = BudgetSliderGroup(title="相位比例", specs=[
        BudgetSpec("等待", maximum=100, value=10, suffix="%"),
        BudgetSpec("上升", maximum=100, value=30, suffix="%"),
        BudgetSpec("平台", maximum=100, value=30, suffix="%"),
        BudgetSpec("下降", maximum=100, value=20, suffix="%"),
        BudgetSpec("结束", maximum=100, value=10, suffix="%"),
    ], cap=100)
    s2.layout().addWidget(group2)
    s2.layout().addWidget(hint_label(
        "五段比例共享 100% 上限：增大某一段，其余段的可加空间随之收缩。",
        role="tertiary"))

    # -- 小数量程：decimals=1 ------------------------------------------------
    s3 = Section("小数量程")
    group3 = BudgetSliderGroup(title="时长分配", specs=[
        BudgetSpec("加速", minimum=0.5, maximum=8, value=2.0,
                   suffix=" s", decimals=1, step=0.5, page_step=1),
        BudgetSpec("匀速", minimum=0.5, maximum=8, value=3.5,
                   suffix=" s", decimals=1, step=0.5, page_step=1),
        BudgetSpec("减速", minimum=0.5, maximum=8, value=1.5,
                   suffix=" s", decimals=1, step=0.5, page_step=1),
    ], cap=12)
    s3.layout().addWidget(group3)

    # -- Playground：重建式参数应用 ------------------------------------------
    s4 = Section("Playground")
    host = QWidget()
    host.setMinimumHeight(260)
    state = {"cap": 120, "count": 4, "framed": True, "title": "预算分配"}

    def build():
        """cap / 行数 / framed / title 变化时重建实例。"""
        specs = [BudgetSpec(f"项 {i + 1}", maximum=40 + (i % 2) * 10,
                            value=20, suffix=" 万")
                 for i in range(state["count"])]
        widget = BudgetSliderGroup(title=state["title"], specs=specs,
                                   cap=state["cap"], framed=state["framed"])
        swap_widget(host, widget, alignment=Qt.AlignmentFlag.AlignTop)

    panel = PlaygroundPanel("预算滑块组参数")
    panel.add_int("合计上限 cap", 120, 20, 200,
                  lambda v: (state.__setitem__("cap", v), build()), key="cap")
    panel.add_int("行数", 4, 1, 6,
                  lambda v: (state.__setitem__("count", v), build()),
                  key="count")
    panel.add_bool("卡片边框 framed", True,
                   lambda v: (state.__setitem__("framed", v), build()),
                   key="framed")
    panel.add_text("标题 title", "预算分配",
                   lambda v: (state.__setitem__("title", v), build()),
                   key="title")
    build()
    s4.layout().addWidget(with_playground(host, panel))

    return make_page(
        "BudgetSliderGroup 预算滑块组",
        "N 条滑块共享一个合计上限：反向色块实时显示组剩余预算，"
        "预算墙夹取越界拖拽，超额写入按可削空间比例再分配；"
        "头卡含合计大数、剩余徽标与堆叠分配条。",
        [s1, s2, s3, s4])


def create_date_picker_page() -> QWidget:
    s = Section("日期选择")
    dp = DatePicker()
    dp.set_date_str("2025-06-15")
    s.layout().addWidget(row(dp, DatePicker(size="sm"), _disabled(DatePicker())))
    return make_page("DatePicker 日期选择", "弹出自定义样式的中文日历。", [s])


def create_time_picker_page() -> QWidget:
    s = Section("时间选择")
    tp = TimePicker()
    tp.set_time_str("09:30:00")
    s.layout().addWidget(row(tp, TimePicker(size="sm"), _disabled(TimePicker())))
    return make_page("TimePicker 时间选择", "时 / 分 / 秒时间调节框。", [s])


def create_rating_page() -> QWidget:
    s = Section("评分")
    rating = Rating(value=3.5, allow_half=True)
    rating.setAccessibleName("满意度")
    rating.setAccessibleDescription("评分范围为零到五星。每次调整半星。")
    example = Rating(value=4, read_only=True)
    example.setAccessibleName("只读评分")
    example.setAccessibleDescription("评分范围为零到五星。只读。")
    disabled = _disabled(Rating(value=3, read_only=True))
    disabled.setAccessibleName("不可用评分")
    disabled.setAccessibleDescription("评分范围为零到五星。此项不可用。")
    s.layout().addWidget(row(
        rating, example, disabled))
    s.layout().addWidget(hint_label(
        "按 Tab 聚焦评分。用方向键调整半星，Home 清零，End 选择满分。", role="tertiary"))
    return make_page("Rating 评分", "星级评分支持整星、半星和只读展示。", [s])


def create_color_picker_page() -> QWidget:
    s = Section("颜色选择")
    s.layout().addWidget(row(
        ColorPicker("#3F5E8C"), ColorPicker("#3E7E5F", size="sm"),
        _disabled(ColorPicker("#98A0AC"))))
    return make_page("ColorPicker 颜色选择", "色块按钮 + QColorDialog，colorChanged 信号。", [s])


def create_auto_complete_page() -> QWidget:
    s = Section("自动完成")
    ac = AutoComplete(["苹果", "香蕉", "橙子", "苹果派", "葡萄"],
                      placeholder="输入以搜索水果")
    ac.setMinimumWidth(240)
    s.layout().addWidget(row(ac, _disabled(AutoComplete(["x"], placeholder="禁用"))))
    s.layout().addWidget(hint_label("输入关键字后延迟过滤候选，回车选中。", role="tertiary"))
    return make_page("AutoComplete 自动完成", "QCompleter 封装，延迟过滤。", [s])


def create_cascader_page() -> QWidget:
    s = Section("级联选择")
    cas = Cascader([
        {"value": "zj", "label": "浙江", "children": [
            {"value": "hz", "label": "杭州"},
            {"value": "nb", "label": "宁波"}]},
        {"value": "gd", "label": "广东", "children": [
            {"value": "gz", "label": "广州"},
            {"value": "sz", "label": "深圳"}]},
    ])
    cas.set_path(["zj", "hz"])
    s.layout().addWidget(row(cas, _disabled(Cascader([{"value": "x", "label": "无"}]))))
    return make_page("Cascader 级联选择", "按钮 + 多级菜单，pathChanged 信号。", [s])


def create_transfer_page() -> QWidget:
    s = Section("穿梭框")
    tr = Transfer(["苹果", "香蕉", "橙子", "葡萄", "西瓜"])
    tr.set_target_items(["香蕉", "葡萄"])
    s.layout().addWidget(tr)
    return make_page("Transfer 穿梭框", "双列表左右移动，changed 信号。", [s])


def create_upload_page() -> QWidget:
    s = Section("上传")
    up = UploadWidget()
    up.add_files(["季度报告.docx", "数据汇总.csv", "设计稿.png"])
    up.setMinimumWidth(400)
    s.layout().addWidget(row(up))
    s.layout().addWidget(hint_label("拖拽文件到此处，或点击选择文件；列表可移除。", role="tertiary"))
    return make_page("UploadWidget 上传", "拖拽区 + 文件选择，filesChanged 信号。", [s])


def create_segmented_page() -> QWidget:
    s = Section("分段控制器")
    period = SegmentedControl(["日", "周", "月", "年"], current=1)
    period.setAccessibleName("时间范围")
    seg2 = SegmentedControl(["列表", "卡片", "禁用项"], current=0, size="sm")
    seg2.setAccessibleName("展示方式")
    seg2.set_item_enabled(2, False)
    disabled = _disabled(SegmentedControl(["甲", "乙"], current=0))
    disabled.setAccessibleName("不可用分组")
    s.layout().addWidget(row(period, seg2, disabled))
    s.layout().addWidget(hint_label(
        "按 Tab 聚焦分组。方向键跳过禁用项，Home 和 End 选择首个或末个可用项。", role="tertiary"))
    return make_page("SegmentedControl 分段控制", "在一组选项中选择一项，指示块随选择滑动。", [s])


def create_form_page() -> QWidget:
    s = Section("表单校验")
    holder = QWidget()
    form = FormLayout(holder)
    user = LineEdit("abc")
    form.add_row("用户名", user, required=True,
                 validator=lambda v: len(v) >= 3 or "至少 3 个字符")
    mail = LineEdit("bad")
    form.add_row("邮箱", mail, required=True,
                 validator=lambda v: "@" in v or "邮箱格式不正确")
    form.add_row("备注", TextArea(auto_height=True, min_rows=2, max_rows=3))
    form.validate_all()  # 触发错误提示行
    holder.setMinimumWidth(420)
    s.layout().addWidget(holder)
    s.layout().addWidget(hint_label("必填星号 + 校验错误提示行；上方邮箱故意填写非法值以展示错误态。",
                                    role="tertiary"))
    return make_page("FormLayout 表单", "必填星号、错误提示行与整表校验。", [s])


#: 输入组件页注册表：(导航键, 标题, 页面工厂)
INPUT_PAGES = [
    ("button", "Button 按钮", create_button_page),
    ("icon_button", "IconButton 图标按钮", create_icon_button_page),
    ("hold_to_button", "HoldToButton 长按操作按钮", create_hold_to_button_page),
    ("checkbox", "CheckBox 复选框", create_checkbox_page),
    ("radio", "RadioButton 单选框", create_radio_page),
    ("switch", "Switch 开关", create_switch_page),
    ("line_edit", "LineEdit 输入框", create_line_edit_page),
    ("text_area", "TextArea 文本域", create_text_area_page),
    ("attachment_composer", "AttachmentComposer 附件编辑器", create_composer_page),
    ("spin_box", "SpinBox 数字框", create_spin_box_page),
    ("double_spin_box", "DoubleSpinBox 小数框", create_double_spin_box_page),
    ("combo_box", "ComboBox 下拉框", create_combo_box_page),
    ("slider", "Slider 滑块", create_slider_page),
    ("budget_slider", "BudgetSliderGroup 预算滑块组", create_budget_slider_page),
    ("date_picker", "DatePicker 日期", create_date_picker_page),
    ("time_picker", "TimePicker 时间", create_time_picker_page),
    ("rating", "Rating 评分", create_rating_page),
    ("color_picker", "ColorPicker 颜色", create_color_picker_page),
    ("auto_complete", "AutoComplete 自动完成", create_auto_complete_page),
    ("cascader", "Cascader 级联选择", create_cascader_page),
    ("transfer", "Transfer 穿梭框", create_transfer_page),
    ("upload", "UploadWidget 上传", create_upload_page),
    ("segmented", "SegmentedControl 分段", create_segmented_page),
    ("form", "FormLayout 表单", create_form_page),
]
