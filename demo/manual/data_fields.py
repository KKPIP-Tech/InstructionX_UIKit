# -*- coding: utf-8 -*-
"""数据模型的阅读提示。类型、默认值和字段顺序来自实际的公开声明。"""

_COMMON = {
    "title": "向用户展示的标题。更新或定位同一对象时使用它的标识。",
    "label": "显示在控件旁的文字标签。",
    "icon": "用于标识该项的图标。图标名可在「图标库」中检索。",
    "owner": "所属模块的命名空间，用来隔离注册内容和按来源卸载。",
    "version": "扩展声明的版本标记，由注册方提供。",
    "category": "将相关命令或节点类型归入同一个分类。",
    "shortcut": "触发命令的快捷键组合，未配置时可留空。",
    "command_id": "注册和调用命令时共用的稳定标识。",
    "visible_when": "接收当前上下文，返回是否应显示这一项。",
    "enabled_when": "接收当前上下文，返回这一项是否可以交互。",
    "destroy": "卸载实例时调用的清理函数，接收工厂创建的对象。",
    "factory": "接收上下文和父控件，按需创建并返回内容控件。",
    "menu_id": "注册、挂载和移除菜单时使用同一个标识。",
    "closable": "是否允许用户关闭这个面板或标签。",
    "movable": "是否允许拖动面板来更改停靠位置。",
    "floatable": "是否允许面板脱离停靠区域成为浮动窗口。",
    "panel_id": "标识同一个面板，保存和恢复布局时应保持稳定。",
    "panel_type": "面板的类型名称，便于宿主匹配相应的内容。",
    "area": "面板停靠区域，可选 left、right、top、bottom 或 float。",
    "auto_hide": "是否启用面板自动隐藏。",
    "state_reference": "由宿主解析的状态引用，可将内容状态与几何布局分开保存。",
    "visible": "还原布局时是否显示。",
    "editable": "是否允许在界面上修改这一项的值。",
    "color": "主题颜色角色。可选 primary、success、warning、danger 或 text.secondary。",
}


_TIMING = {
    "source": "提供读数的设备或服务标识。",
    "channel": "同一来源下的独立通道，单字段默认按字段名分路。",
    "session": "活动会话标识，重连时通过 activate_session 显式切换。",
    "sequence": "从零开始的单调序号。同一通道不接受重复包或旧包。",
    "sampled_at": "带时区的源端采集时刻，用于显示与对照。",
    "received_at": "单调时钟上的本地接收秒数。有有效期的输入可由控件补齐。",
    "ttl_s": "有效时长，单位为秒。达到截止时刻即过期。",
    "quality": "读数质量，可用 valid、missing、suspect、stale 或 invalid。",
    "reason": "宿主给出的异常说明，保留原文。",
}

_FIELDS = {
    "ProjectedScene": {
        "size": "图源收到的视景绘图区逻辑宽度和高度，按正整数元组传入。",
        "dpr": "请求中的设备像素比，顶点保持逻辑坐标。",
        "background": "图面未覆盖区域的底色。使用当前主题中不透明的颜色字符串。",
        "polygons": "按画序传入 (顶点, 填充, 不透明度)。填充为颜色字符串或 (起点, 终点, 起始色, 结束色)。",
    },
    "MapTransform": {
        "revision": "海图视口版本，须与请求载荷中的 revision 一致。与图源服务请求编号分开校验。",
        "surface_id": "外部图源或图面的标识，须与本次请求一致。",
        "center": "图面中心的 WGS84 纬度和经度，按此顺序传入。",
        "size": "绘图区的逻辑像素宽度与高度，排除外围状态栏。",
        "meters_per_pixel": "图面中心一个逻辑像素代表的米数。",
        "bearing": "图面正上方的真方位角，按顺时针取正。",
        "projection": "图源实际使用的球面墨卡托或等距圆柱投影。",
        "datum": "地理坐标基准，仅接受 WGS84。",
        "status": "图源报告的覆盖、授权或资料时效状态。",
        "cycle": "当前图面实际采用的资料周期或版本。",
        "sampled_at": "图源的带时区采样时刻，供多源配准检查。",
        "features": "图源提供的可拾取对象及其稳定标识和地理坐标。",
        "coverage": "可用图面覆盖的地理多边形。部分覆盖时须传，未覆盖部分不绘制叠层。",
    },
    "FrameMeta": _TIMING,
    "Reading": {**_TIMING, "value": "原始显示值，None 表示缺测。",
                "unit": "物理单位，裸数值按字段约定解释。", "reference": "方向、高度等物理量的基准。"},
    "Attachment": {
        "attachment_id": "附件的非空唯一标识。用它将点击和移除事件关联到应用中的资源。",
        "name": "非空附件名称，用于紧凑显示和缺少自定义标题时的回退。",
        "title": "附件卡片标题。留空时使用 name。",
        "detail": "由应用生成的补充说明，例如大小和来源。",
        "tag": "在紧凑预览中显示的短标签，留空时使用附件名称。",
        "thumbnail": "由应用准备的 QImage 缩略图。传入时保留独立快照，省略时使用图标。",
    },
    "ComposerDraft": {
        "text": "本次提交的编辑区文本。",
        "attachments": "提交时按界面顺序保存的附件元组，可用 attachment_id 查找原始资源。",
        "mode": "提交时所选的交互模式，由应用定义含义。",
        "model": "提交时的模型选项。实际调用由应用处理。",
        "assist": "提交时辅助选项是否选中。",
    },
    "DotFlowStep": {
        "title": "步骤的非空显示名称，进度通过 DotFlow.set_progress 单独更新。",
        "icon": "步骤图标名称，默认使用 circle。",
    },
    "TraceSpan": {
        "span_id": "非空调用标识。同一条轨迹中的新旧批次都不能重复。",
        "name": "时间轴中显示的调用名称，不能为空。",
        "start": "相对起点的秒数，从零开始，可传入小数。",
        "end": "相对终点的秒数，不能早于 start。相等时表示瞬时事件。",
        "parent_id": "父调用的 span_id。留空表示根节点。父项可在同批或此前批次中，时间范围必须覆盖子项。",
        "group": "用来区分调用组的文本标签，可留空。",
        "kind": "调用类型。agent 表示代理，model 表示模型，tool 表示工具，step 表示一般步骤。",
        "subtitle": "在调用名称之外提供的次要说明。",
        "status": "完成状态。done 表示成功，failed 可被失败定位选中，retry 表示重试。",
        "cost": "调用费用的非负数值，单位由应用约定。汇总时只累计叶子调用。",
        "tokens_in": "本次调用消耗的输入词元数，使用非负整数。",
        "tokens_out": "本次调用产生的输出词元数，使用非负整数。",
        "input_text": "在调用详情中展示的输入文本。",
        "output_text": "在调用详情中展示的输出文本。",
        "note": "附加到详情的说明，可记录失败原因或重试背景。",
    },
    "TraceStats": {
        "duration": "从轨迹起点到当前回放位置的秒数。并行调用的耗时不会重复相加。",
        "cost": "按回放进度累计的叶子调用费用，单位与 TraceSpan.cost 相同。",
        "tokens": "按回放进度累计的输入与输出词元总数，汇总后取整。",
        "model_calls": "已开始的 model 类型叶子调用次数。",
        "tool_calls": "已开始的 tool 类型叶子调用次数。",
        "errors": "已结束且状态为 failed 的叶子调用数。",
        "slowest_id": "已结束的叶子调用中耗时最长的一项。尚无结果时为空字符串。",
    },
    "TaskItem": {
        "task_id": "更新、移除和定位任务时共用的非空标识。",
        "status": "可选 pending、running、success、error 或 canceled，对应等待、运行、成功、失败和取消。",
        "progress": "应用提供的整数百分比，范围 0 到 100。进度未知时传入 None。",
        "detail": "用于补充任务当前阶段、结果或错误原因的说明。",
    },
    "BudgetSpec": {
        "minimum": "这一行允许的最小值。",
        "maximum": "这一行允许的最大值，不能小于 minimum。总量还受组上限约束。",
        "value": "创建这一行时的初始分配量。",
        "suffix": "数值后显示的单位或短文本。",
        "decimals": "保留的小数位数，必须非负。内部按十的对应次方缩放计数。",
        "step": "方向键每次调整的步长，必须大于零。",
        "page_step": "翻页键每次调整的步长，必须大于零。",
        "color": "区分这一行的颜色。传入 None 时由组按主题自动分配。",
        "tooltip": "鼠标停留时显示的提示。",
    },
    "DensitySpec": {
        "name": "密度档位名。内置 compact、standard 和 touch。",
        "size": "应用到支持尺寸档位的组件，分别为 sm、md 或 lg。",
        "control_height": "该密度下的控件高度，单位为逻辑像素。",
        "row_height": "列表和菜单等行项目的目标高度，单位为逻辑像素。",
        "hit_target": "交互目标的参考尺寸，触控档会扩大适用控件的点击区域。",
    },
    "BlueprintGroup": {
        "id": "用于选中、重命名或解散分组的稳定标识。",
        "node_ids": "分组内各节点的标识列表，节点本身仍由图模型管理。",
    },
    "Edge": {
        "id": "用于查询或删除这条连线的标识。",
        "from_node": "连线起点的节点标识。",
        "from_pin": "起点节点上的输出引脚标识。",
        "to_node": "连线终点的节点标识。",
        "to_pin": "终点节点上的输入引脚标识。",
    },
    "Pin": {
        "id": "引脚在节点内的标识。同一方向不能重名。",
        "name": "显示在引脚旁边的名称。",
        "direction": "PinDirection.Input 接收连线，PinDirection.Output 发出连线。",
        "data_type": "连线兼容性检查使用的类型名。any 表示通配。",
        "multi": "允许同一输入引脚接收多条边。关闭时新连接替换原有边。",
    },
    "NodeSpec": {
        "type_name": "在注册表中创建和查找该节点类型的唯一键。",
        "inputs": "输入引脚的字典列表，提供 id，可附加 name、data_type 和 multi。",
        "outputs": "输出引脚的字典列表，提供 id，可附加 name 和 data_type。",
        "accent": "标题栏强调色。可传主题颜色角色，省略时使用默认颜色。",
        "body_builder": "接收节点和父控件以填充节点内容。未提供时展示属性。",
        "description": "创建菜单中的说明或悬停提示。",
        "visual_id": "选择已注册的节点外观。指定后会优先使用该外观工厂，跳过 body_builder。",
    },
    "DataColumn": {
        "key": "读取和写入字典记录时使用的字段名。",
        "validator": "接收编辑后的值。返回 False 或字符串会拒绝写入，True 或 None 表示通过。",
    },
    "PropertyEntry": {
        "property_id": "在属性表中读写这一项时使用的稳定标识。",
        "group": "属性所属的分组标题。",
        "value": "当前值。使用自动编辑器时也用于推断编辑方式。",
        "editor": "编辑器类型名或 PropertyEditorSpec，可以指定自定义的控件工厂。",
    },
    "PropertyEditorSpec": {
        "kind": "auto 自动推断。也可选 text、integer、number、bool、enum、date、time、datetime、color、file、directory、structured 或 custom。",
        "options": "针对所选编辑器的配置，例如枚举候选或数字范围。",
        "factory": "创建自定义编辑器的函数，接收父控件并返回 QWidget。",
        "get_value": "从自定义编辑器控件读取当前值。",
        "set_value": "接收自定义编辑器和新值，将属性写回控件。",
    },
    "LanguageProvider": {
        "name": "语言服务的注册名。未提供的回调沿用同名语言的原有能力。",
        "extensions": "匹配的文件扩展名。注册时去掉前导点、转成小写并去重。",
        "engine_factory": "用于创建该语言的高亮引擎。",
        "completion": "按当前编辑位置提供补全候选的回调。",
        "hover": "提供鼠标停留处的符号说明。",
    },
    "PanelPlacement": {
        "area": "还原位置。可选 center、left、right、top、bottom 或 float。",
        "tab_group": "需要在同一组标签中展示的面板共用此标识。",
        "floating_geometry": "浮动时的位置和尺寸，按 x、y、宽、高排列。area 为 float 时必填。",
    },
    "WindowPlacement": {
        "window_id": "保存和还原顶层窗口时使用的稳定标识。",
        "workspace_id": "与该窗口关联的工作区标识。",
        "screen_name": "保存布局时窗口所在屏幕的名称。",
        "geometry": "包含系统边框的窗口矩形，按 x、y、宽、高排列。",
    },
    "DragDropPayload": {
        "mime_type": "传递数据采用的 MIME 类型。拖放双方需约定同一格式。",
        "data": "应用编码后的字节内容。字符串需先转换为字节。",
    },
    "UndoRedoCommand": {
        "undo": "撤销变更时由应用执行的回调。",
        "redo": "重新应用变更时由应用执行的回调。",
    },
    "CommandSpec": {
        "enabled": "命令当前是否允许执行。",
    },
    "CommandContribution": {
        "execute": "接收当前上下文并执行命令的回调。",
    },
    "ContextMenuRequest": {
        "widget": "收到上下文菜单请求的目标控件。",
        "local_pos": "请求位置在目标控件内的坐标。",
        "global_pos": "请求位置的全局屏幕坐标，可用于弹出菜单。",
        "reason": "Qt 报告的触发来源，例如鼠标或键盘。",
        "context": "挂载菜单时由应用提供的上下文。",
    },
    "ContextMenuContribution": {
        "factory": "接收 ContextMenuRequest 和父控件，按本次请求创建 QMenu。",
    },
    "EditorContribution": {
        "editor_id": "用于挂载或移除编辑器标签的标识。",
        "editor_type": "由宿主匹配的编辑器类型名。",
        "language": "编辑器处理的语言名称，未指定时可留空。",
        "icon": "编辑器标签使用的 QIcon。",
    },
    "GraphNodeVisualContribution": {
        "visual_id": "外观注册标识，与 NodeSpec.visual_id 配对使用。",
        "node_type": "该外观适用的节点类型名。",
        "factory": "接收节点与父控件，按需创建节点外观。",
        "visible_when": "接收节点并判断其自定义外观是否可见。",
        "enabled_when": "接收节点并判断其自定义外观是否可交互。",
    },
    "MenuContribution": {
        "icon": "显示在菜单项旁的 QIcon。",
        "factory": "接收上下文和父控件，创建并返回 QMenu。",
    },
    "NavigationContribution": {
        "navigation_id": "注册和选中导航项时使用的标识。",
        "group": "显示该导航项的分组名称。",
        "icon": "导航项使用的 QIcon。",
        "activate": "用户选择该项时接收上下文并处理导航。",
    },
    "PageContribution": {
        "page_id": "用于注册、打开或关闭页面的标识。",
    },
    "PaintContribution": {
        "paint_id": "用于注册和移除这一层绘制的标识。",
        "z_index": "按数值从小到大绘制，较大的值会在后面绘制。",
        "paint": "接收 QPainter、绘制矩形和上下文。仅在本次回调内使用画笔。",
    },
    "PropertyEditorContribution": {
        "property_editor_id": "注册和挂载属性编辑器面板时使用的标识。",
        "property_type": "由宿主匹配的属性类型。",
        "icon": "属性编辑器面板使用的 QIcon。",
    },
    "ToolbarContribution": {
        "toolbar_id": "用于挂载和移除工具栏的标识。",
        "area": "工具栏停靠位置，可选 top、bottom、left 或 right。",
        "factory": "接收上下文和父控件，创建并返回 QToolBar。",
    },
}


from .medical_notes import FIELDS as _MEDICAL_FIELDS

from .spatial_notes import FIELDS as _SPATIAL_FIELDS

from .media_notes import FIELDS as _MEDIA_FIELDS

_FIELDS.update(_MEDIA_FIELDS)
_FIELDS.update(_MEDICAL_FIELDS)
_FIELDS.update(_SPATIAL_FIELDS)


def field_note(owner, name):
    """先查所属类型，再查语义相同的公共字段。"""
    return _FIELDS.get(owner, {}).get(name) or _COMMON.get(name, "")
