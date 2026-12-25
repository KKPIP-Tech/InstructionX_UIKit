# -*- coding: utf-8 -*-
"""输入与选择控件的独立示例。函数内部只使用公开 API。"""


def button():
    """用按钮提交一次操作，等待结果期间阻止重复点击。

    点击保存，观察按钮的加载动画与文字变化。完成后可以再次提交。

    使用 clicked 接收操作。耗时工作交给宿主调度，成功和失败路径都要调用 set_loading(False)。
    """
    from PySide6.QtCore import QTimer
    from InstructionX_UIKit.components import Button

    save = Button("保存", variant="primary")

    def finish():
        save.set_loading(False)
        save.setText("已保存")

    def submit():
        save.setText("保存中")
        save.set_loading(True)
        QTimer.singleShot(900, save, finish)

    save.clicked.connect(submit)
    return save


def icon_button():
    """在工具栏里提供带有可访问名称的图标动作。

    点击星标切换收藏状态，再用空格键取消收藏。

    图标不能替代读屏名称。改变动作时一起更新提示和 accessibleName。
    """
    from InstructionX_UIKit import get_icon
    from InstructionX_UIKit.components import IconButton

    star = IconButton(get_icon("star"), accessible_name="收藏")
    star.setToolTip("收藏")
    star.setCheckable(True)

    def toggle(checked):
        label = "取消收藏" if checked else "收藏"
        star.setToolTip(label)
        star.setAccessibleName(label)
        star.set_variant("primary" if checked else "default")

    star.toggled.connect(toggle)
    return star


def hold_to_button():
    """用持续按压确认重要动作，可替换用途、提示文字、图标与颜色。

    先按到一半松开，再完整按住 1.5 秒，比较取消和完成时的反馈。

    只在 confirmed 发出后执行业务。progress_changed 返回 0 到 1 的进度，用 reset() 为下一次操作复位。
    """
    from PySide6.QtCore import QTimer
    from InstructionX_UIKit.components import HoldToButton

    publish = HoldToButton(
        "按住发布", color="success", duration=1500,
        holding_text="准备发布 · {percent}%", done_text="已确认发布",
    )
    publish.confirmed.connect(
        lambda: QTimer.singleShot(1500, publish, publish.reset)
    )
    return publish


def checkbox():
    """用复选框表示可以独立开关的选项。

    点击文字或方框切换选中状态，观察标签同步变化。

    二态设置使用 toggled。汇总子项时，可启用 tristate 并用 check_state() 区分部分选中。
    """
    from InstructionX_UIKit.components import CheckBox

    option = CheckBox("自动保存已开启", checked=True)
    option.toggled.connect(
        lambda on: option.setText("自动保存已开启" if on else "自动保存已关闭")
    )
    return option


def radio():
    """把多个单选项组成一组，确保同一时刻只选中一项。

    切换交付方式，观察另一项自动取消。

    用稳定的整数 id 保存选择。这样翻译选项文字后，仍可通过 set_checked_id() 恢复原来的值。
    """
    from PySide6.QtWidgets import QHBoxLayout, QWidget
    from InstructionX_UIKit.components import RadioButton, RadioGroup

    view = QWidget()
    row = QHBoxLayout(view)
    group = RadioGroup(view)
    row.addWidget(group.add_button(RadioButton("快递"), id=1))
    row.addWidget(group.add_button("自取", id=2))
    group.set_checked_id(1)
    return view


def switch():
    """为立即生效的设置提供开关。

    点击开关，或在获得焦点后按空格键。右侧文字会显示当前状态。

    toggled 表示状态已经改变。载入设置时可用 setChecked()，只关心用户操作时监听 clicked。
    """
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget
    from InstructionX_UIKit.components import Switch

    view = QWidget()
    row = QHBoxLayout(view)
    switch = Switch(checked=True)
    switch.setAccessibleName("接收通知")
    label = QLabel("接收通知")
    switch.toggled.connect(lambda on: label.setText("接收通知" if on else "静音"))
    row.addWidget(switch)
    row.addWidget(label)
    return view


def line_edit():
    """接收单行文本，在输入过程中给出校验反馈。

    输入两个字符查看错误边框，补到三个字符后恢复。用末尾的清除按钮重新输入。

    用户键入会触发 textEdited。若程序调用 setText() 也要重新校验，改为连接 textChanged。
    """
    from InstructionX_UIKit.components import LineEdit

    name = LineEdit(placeholder="至少输入三个字符", clearable=True)
    name.textEdited.connect(lambda text: name.set_error(0 < len(text.strip()) < 3))
    return name


def text_area():
    """编辑多行内容，按输入量增高并显示剩余容量。

    连续换行超过四行，查看输入区何时停止增长并开始滚动。

    用 min_rows 和 max_rows 保护周围布局。读取原文使用 toPlainText()，设置内容使用 setPlainText()。
    """
    from InstructionX_UIKit.components import TextArea

    notes = TextArea(
        placeholder="补充说明", auto_height=True, min_rows=2,
        max_rows=4, max_length=120, show_count=True,
    )
    notes.setPlainText("请在此补充项目的交付要求。")
    return notes


def attachment_composer():
    """在同一编辑区组织附件、正文与可替换的工具栏。

    点击添加，切换模式或模型，输入说明后提交。提交只会在本地显示发送反馈。

    add_requested 交给宿主选择文件。submitted 给出草稿快照。用 set_tool_widget() 替换工具，传 None 恢复默认控件。
    """
    from InstructionX_UIKit.components import Attachment, AttachmentComposer, Button

    editor = AttachmentComposer(
        presentation="cards", placeholder="输入问题",
        modes=["问答", "编辑"], models=["通用模型", "轻量模型"],
    )
    editor.set_tool_widget("add", Button("添加"))

    def attach():
        if not editor.attachments():
            editor.add_attachment(Attachment("doc", "说明.pdf", tag="PDF"))

    editor.add_requested.connect(attach)
    editor.submitted.connect(lambda draft: editor.show_sent())
    return editor


def spin_box():
    """限制整数的上下界，并按固定步长调整。

    点击箭头逐次增加两件，或直接键入数量，移开焦点检查上下界。

    step 控制箭头和键盘步进。通过 value() 取得整数，界面上的后缀不会混入值中。
    """
    from InstructionX_UIKit.components import SpinBox

    count = SpinBox(minimum=1, maximum=99, value=3, step=2)
    count.setSuffix(" 件")
    return count


def double_spin_box():
    """以明确的小数精度编辑倍率等连续数值。

    使用箭头在 0.25 至 4 倍之间调节，观察显示的小数位。

    decimals 决定可表达的精度。step 应在此精度下可表示，valueChanged 提供数值而非带后缀的字符串。
    """
    from InstructionX_UIKit.components import DoubleSpinBox

    rate = DoubleSpinBox(
        minimum=0.25, maximum=4, value=1.25,
        step=0.25, decimals=2, suffix=" 倍",
    )
    rate.setAccessibleName("播放倍速")
    return rate


def combo_box():
    """从固定候选中选择一项，也可以输入关键字缩小范围。

    展开列表，输入一个城市的首字，再按回车确认选项。

    更新候选用 set_items()。监听 currentIndexChanged 获取索引，读取 currentText() 取得显示文字。
    """
    from InstructionX_UIKit.components import ComboBox

    city = ComboBox(["北京", "上海", "成都", "杭州"], searchable=True)
    city.setCurrentIndex(1)
    return city


def slider():
    """用滑块快速调节范围内的数值。

    拖动滑柄观察提示，使用方向键微调，比较连续变化和松手后的时机。

    轻量预览可连接 valueChanged。昂贵的提交操作可在 sliderReleased 后读取 value()，也要处理键盘调整。
    """
    from InstructionX_UIKit.components import Slider

    slider = Slider(minimum=0, maximum=100, value=40)
    slider.setAccessibleName("音量")
    slider.set_ticks(20)
    slider.set_tip_enabled(True)
    return slider


def budget_slider():
    """把多行滑块放进同一个总量约束下。

    调高设计预算直到触及总额，减少研发预算后再试一次。

    cap 约束全组，BudgetSpec.maximum 约束单行。一次修改多行时用 set_values()，用 remaining() 获取余额。
    """
    from InstructionX_UIKit.components import BudgetSliderGroup, BudgetSpec

    budget = BudgetSliderGroup("工时分配", specs=[
        BudgetSpec("设计", value=20, suffix=" h"),
        BudgetSpec("研发", value=50, suffix=" h"),
        BudgetSpec("验证", value=10, suffix=" h"),
    ], cap=100)
    return budget


def date_picker():
    """用日历和键盘选择日期，并限制允许的区间。

    展开日历选择未来一周的某一天，尝试选择昨天。

    使用 QDate 计算区间，避免在界面里解析本地化日期文字。dateChanged 会发出新的 QDate。
    """
    from PySide6.QtCore import QDate
    from InstructionX_UIKit.components import DatePicker

    today = QDate.currentDate()
    day = DatePicker(date=today.addDays(1))
    day.setDateRange(today, today.addDays(7))
    return day


def time_picker():
    """编辑一天中的时刻并控制显示精度。

    点选分钟，用方向键上下调整，再直接输入小时。

    setDisplayFormat() 只控制展示。读取 time() 得到 QTime，如需保留秒数，在格式中加入 ss。
    """
    from PySide6.QtCore import QTime
    from InstructionX_UIKit.components import TimePicker

    start = TimePicker(time=QTime(9, 30), stepper=True)
    start.setDisplayFormat("HH:mm")
    return start


def rating():
    """从星级控件中获取整数或半星评分。

    从星星的左半边移动到右半边并点击，观察分数粒度。

    用 set_read_only(True) 展示已有评分。可编辑状态连接 valueChanged，并提供清晰的读屏名称。
    """
    from InstructionX_UIKit.components import Rating

    score = Rating(count=5, allow_half=True, value=3.5)
    score.setAccessibleName("满意度")
    return score


def color_picker():
    """从主题色开始选择自定义颜色。

    打开选色面板，更换颜色并确认，检查色块和文字是否一致。

    colorChanged 给出 QColor。需要持久化时再用 name() 转成字符串，保留透明度时指定 HexArgb。
    """
    from InstructionX_UIKit.components import ColorPicker
    from InstructionX_UIKit.theme import T

    picker = ColorPicker(color=T("color.primary"), show_text=True)
    return picker


def auto_complete():
    """为可以自由输入的文本提供即时建议。

    键入“海”查看候选，按方向键选中一项，再按回车填入。

    用户输入会经过 delay 毫秒的防抖。代码调用 setText() 后若要立即刷新候选，再调用 refresh()。
    """
    from InstructionX_UIKit.components import AutoComplete

    city = AutoComplete(
        ["上海", "珠海", "海口", "成都"],
        placeholder="输入城市", delay=180,
    )
    return city


def cascader():
    """在层级数据中沿路径选择一个末级选项。

    打开地区菜单，切换城市。观察上层选择与下层选项的关系。

    用稳定的 value 链调用 set_path()。读取 path() 保存标识，读取 labels() 显示当前路径。
    """
    from InstructionX_UIKit.components import Cascader

    area = Cascader([{
        "value": "zj", "label": "浙江",
        "children": [
            {"value": "hz", "label": "杭州"},
            {"value": "nb", "label": "宁波"},
        ],
    }])
    area.set_path(["zj", "hz"])
    return area


def transfer():
    """在可选和已选列表之间转移多项内容。

    选中左侧条目并移到右边，再把已有条目移回左边。

    用 set_target_items() 回填已有选择。监听 changed，或在提交时读取 target_items()。
    """
    from InstructionX_UIKit.components import Transfer

    fields = Transfer(
        ["名称", "负责人", "状态", "日期"],
        source_title="隐藏字段", target_title="显示字段",
    )
    fields.set_target_items(["名称", "状态"])
    return fields


def upload():
    """通过文件对话框或拖放收集本地路径。

    将本地文件拖到选择区，移除其中一项，观察列表变化。

    filesChanged 返回当前路径。文件校验、网络上传及错误重试由宿主负责，本例只显示本地选择。
    """
    from InstructionX_UIKit.components import UploadWidget

    files = UploadWidget(hint="选择本地文档或拖到这里")
    files.filesChanged.connect(lambda paths: files.setToolTip(f"共 {len(paths)} 个文件"))
    return files


def segmented():
    """在少量互斥选项之间快速切换。

    点击日或周，检查禁用的月选项能否被选中。

    currentChanged 发出从 0 开始的索引。current_text() 返回显示文字，更新选项后应重新确认当前项。
    """
    from InstructionX_UIKit.components import SegmentedControl

    period = SegmentedControl(["日", "周", "月"], current=1)
    period.setAccessibleName("统计周期")
    period.set_item_enabled(2, False)
    return period


def form():
    """把字段、必填标记和校验错误放在同一表单内。

    先留空并点击检查，再补填姓名重新检查。

    给 add_row() 返回的 FormItem.label_text 赋值可即时改名。用 form.required_marker 单独指定必填标记。
    """
    from PySide6.QtWidgets import QWidget
    from InstructionX_UIKit.components import Button, FormLayout, LineEdit

    view = QWidget()
    fields = FormLayout(view)
    name = fields.add_row("姓名", LineEdit(placeholder="必填"), required=True)
    name.label_text = "用户姓名"
    check = Button("检查", variant="primary")
    check.clicked.connect(lambda: check.setText(
        "已通过" if fields.validate_all() else "重新检查"
    ))
    fields.addRow(check)
    return view
