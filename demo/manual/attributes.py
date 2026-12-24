# -*- coding: utf-8 -*-
"""按需提供实例属性说明，无须为了检索而提前构造组件或图形后端。"""

_ACTIONS = ("action_buttons: list[Button]", "按 actions 的顺序取得操作按钮。把 clicked 接到宿主的操作函数。")
_NAV = ("nav_buttons: list[QToolButton]", "按导航顺序取得互斥按钮。可监听 clicked 切换内容，或读取 isChecked()。")

ATTRIBUTES = {
    "FormItem": (
        ("label_text: str", "直接赋值即可刷新字段标签和当前的内置校验提示，不会重复调用校验器。"),
        ("widget: QWidget", "交给表单的原始控件。用 value() 读取表单识别出的值。"),
        ("required: bool", "当前是否必填。通过 FormLayout.set_required() 修改以同步更新标记。"),
        ("validator: Callable | None", "非空值的校验函数。返回 False 或错误文字表示失败。"),
    ),
    "BudgetSliderGroup": (
        ("summary: QFrame", "显示汇总的区域。读取实际数值请用 total()、cap() 和 remaining()。"),
    ),
    "TopNavBar": (
        ("menu_buttons: list[Button]", "按 menu_items 顺序连接各按钮的 clicked。收起后从菜单选择也会触发原按钮。"),
        ("user_button: Button | None", "右侧的圆形按钮。传入 user_text 后可以绑定个人菜单或账户操作。"),
    ),
    "HolyGrail": (_NAV, _ACTIONS),
    "SidebarLayout": (_NAV,),
    "SplitPanel": (
        _NAV,
        ("list_widget: QListWidget", "中栏列表。监听 currentRowChanged 更新内容，窄屏的下拉选择与它共享模型。"),
    ),
    "MasterDetail": (_ACTIONS,),
    "SingleColumn": (_ACTIONS,),
    "CenteredContainer": (_ACTIONS,),
    "MediaSection": (
        ("link_button: Button | None", "本段的操作链接。未设置 link_text 时为 None。"),
    ),
    "HeroSection": (
        ("primary_button: Button | None", "主要操作按钮。未提供 primary_text 时为 None。"),
        ("secondary_button: Button | None", "次要操作按钮。未提供 secondary_text 时为 None。"),
    ),
    "ChatConversation": (
        ("input_edit: TextArea | None", "多行输入区。用 setPlaceholderText() 设置提示，show_input=False 时为 None。"),
        ("send_button: Button | None", "提交按钮。通过 messageSubmitted 接收非空文字，show_input=False 时为 None。"),
    ),
    "ChartWidget": (
        ("anim: ChartAnimation", "图表的入场动画。用 is_running() 查询状态，stop() 停止播放。"),
        ("title: Title", "标题组件。通过 set_option() 或 update_option() 的 title 配置更新。"),
        ("legend: Legend", "图例组件。宿主可通过图表的 set_series_visible() 控制系列显隐。"),
        ("tooltip: Tooltip", "悬停提示组件。配置 tooltip 指定触发方式。"),
    ),
    "BlueprintCanvas": (
        ("graph: BlueprintGraph", "画布绑定的图模型。用它维护节点和连接，画布负责显示与交互。"),
    ),
    "BlueprintNode": (
        ("id: str", "图内唯一的节点标识。加入图后应保持稳定。"),
        ("type_name: str", "节点注册表中的类型名称。"),
        ("title: str", "节点标题。用 set_title() 更新并通知画布。"),
        ("pos: QPointF", "节点在场景中的位置，独立于画布的平移和缩放。"),
        ("size: QSizeF", "节点在场景中的逻辑尺寸。"),
        ("inputs: list[Pin]", "按添加顺序排列的输入引脚。用 add_input() 添加。"),
        ("outputs: list[Pin]", "按添加顺序排列的输出引脚。用 add_output() 添加。"),
        ("properties: dict", "宿主定义的参数。用 set_properties() 更新并发出 changed 信号。"),
        ("accent: str | None", "节点标题栏的强调色，可使用主题令牌名。"),
        ("error_message: str", "与执行错误关联的说明文字。"),
    ),
    "WorkspaceLayout": (
        ("workspace_id: str", "工作区标识。保存时可用它区分不同的布局。"),
        ("layout_version: int", "序列化布局的数据格式版本。"),
    ),
}
