# -*- coding: utf-8 -*-
"""Demo 演示页包：统一导航注册表。

``NAV`` 为有序结构：``[(分类键, 分类标题, [(页面键, 页面标题, 页面工厂), ...]), ...]``。
每个页面工厂遵循 ``create_page() -> QWidget`` 约定（返回一个完整演示页）。
MainWindow 依据 ``NAV`` 构建左侧导航树并懒加载右侧页面。

页面工厂保留原生控件。主窗口在首次访问时装配交互示例、可执行代码和接口参考。
"""

from . import (
    activity,
    anim_painted,
    anim_property,
    basic_widgets,
    blueprint,
    charts,
    code_editor,
    data_views,
    desktop_contributions,
    display,
    docking,
    dot_flow,
    feedback,
    icon_library,
    inputs,
    layouts,
    line_primitive,
    media,
    medical,
    showcase_workbench,
    spatial_view,
    tokens,
    trace_waterfall,
    workspaces,
)
from ..manual.examples import lessons
from ..instruments.catalog import INSTRUMENT_CLASSES, INSTRUMENT_SECTIONS

EXP_SUFFIX = "（EXP）"

#: 相对 dev 新增的公开界面类。只标记独立示例，避免把组合工作台重复计数。
NEW_COMPONENTS = {
    **INSTRUMENT_CLASSES,
    **media.CLASSES,
    "dot_flow": "DotFlow",
    "attachment_composer": "AttachmentComposer",
    "trace_waterfall": "TraceWaterfall",
    "hold_to_button": "HoldToButton",
    "data_grid": "DataGrid",
    "tree_table": "TreeTable",
    "property_grid": "PropertyGrid",
    "filter_panel": "FilterPanel",
    "data_inspector": "DataInspector",
    "log_viewer": "LogViewer",
    "task_panel": "TaskPanel",
    "workspace_view": "WorkspaceView",
    "dock_manager": "DockManager",
    "auto_hide_dock": "AutoHideDockWidget",
    "missing_dock": "MissingDockPanel",
    "tab_workspace": "TabWorkspace",
    "bottom_panel": "BottomPanel",
    "floating_panel": "FloatingPanel",
    "command_palette": "CommandPalette",
    "json_editor": "JsonEditor",
    "markdown_editor": "MarkdownEditor",
    "line_primitive": "LinePrimitiveView",
    "spatial_view": "SpatialView",
}

#: 保留原有中文导航标题，同时支持按公开类名查找。
PAGE_CLASSES = {
    **NEW_COMPONENTS,
    "charts": "ChartWidget",
    "blueprint": "BlueprintCanvas",
    "code_editor": "CodeEditor",
}

#: 同一份代码用于手册的核心片段和独立脚本，避免接口注释与实际示例分叉。
USAGE = {key: entry.source() for key, entry in lessons().items()}


#: 高级组件按使用场景分区。侧栏、分类页、搜索和前后翻页共享这一份顺序。
ADVANCED_SECTIONS = (
    ("graphics", "图形与节点", [
        ("charts", "图表（原生引擎）", charts.create_page),
        ("line_primitive", "LinePrimitiveView 折线图元", line_primitive.create_page),
        ("blueprint", "蓝图（节点图）", blueprint.create_page),
        ("spatial_view", "SpatialView 空间视图" + EXP_SUFFIX, spatial_view.create_page),
    ]),
    ("editors", "代码与文档", [
        ("code_editor", "代码编辑器（编辑器 / Diff / JSON / Markdown）", code_editor.create_page),
        ("diff_editor", "DiffEditor 差异对比", code_editor.create_diff_page),
        ("json_editor", "JsonEditor 结构化编辑", code_editor.create_json_page),
        ("markdown_editor", "MarkdownEditor 文档编辑", code_editor.create_markdown_page),
        ("markdown_view", "MarkdownView Markdown 渲染", display.create_markdown_page),
    ]),
    ("composite", "复合输入", [
        ("attachment_composer", "AttachmentComposer 附件编辑器", inputs.create_composer_page),
        ("budget_slider", "BudgetSliderGroup 预算滑块组", inputs.create_budget_slider_page),
    ]),
    ("activity", "日志与任务", [
        ("log_viewer", "LogViewer 日志查看器", activity.create_log_page),
        ("task_panel", "TaskPanel 任务面板", activity.create_task_page),
        ("dot_flow", "DotFlow 点阵任务流", dot_flow.create_page),
        ("trace_waterfall", "TraceWaterfall 调用链瀑布图", trace_waterfall.create_page),
    ]),
)

#: 分类和页面顺序同时用于树形目录、首页和键盘浏览。页面键与源文件位置无关。
NAV = [
    ("tokens", "设计基础", [
        ("tokens", "设计令牌总览", tokens.create_page),
        ("icon_library", "图标库", icon_library.create_page),
        ("i18n", "界面文案与国际化", tokens.create_i18n_page),
    ]),
    ("basic_widgets", "Qt 原生控件", [
        ("basic_widgets", "基础控件全家福", basic_widgets.create_page),
    ]),
    ("actions", "按钮与操作", [
        ("button", "Button 按钮", inputs.create_button_page),
        ("icon_button", "IconButton 图标按钮", inputs.create_icon_button_page),
        ("hold_to_button", "HoldToButton 长按操作按钮", inputs.create_hold_to_button_page),
        ("dropdown", "DropdownButton 下拉菜单", feedback.create_dropdown_page),
    ]),
    ("inputs", "输入与选择", [
        ("line_edit", "LineEdit 输入框", inputs.create_line_edit_page),
        ("text_area", "TextArea 文本域", inputs.create_text_area_page),
        ("auto_complete", "AutoComplete 自动完成", inputs.create_auto_complete_page),
        ("spin_box", "SpinBox 数字框", inputs.create_spin_box_page),
        ("double_spin_box", "DoubleSpinBox 小数框", inputs.create_double_spin_box_page),
        ("slider", "Slider 滑块", inputs.create_slider_page),
        ("rating", "Rating 评分", inputs.create_rating_page),
        ("checkbox", "CheckBox 复选框", inputs.create_checkbox_page),
        ("radio", "RadioButton 单选框", inputs.create_radio_page),
        ("switch", "Switch 开关", inputs.create_switch_page),
        ("segmented", "SegmentedControl 分段", inputs.create_segmented_page),
        ("combo_box", "ComboBox 下拉框", inputs.create_combo_box_page),
        ("cascader", "Cascader 级联选择", inputs.create_cascader_page),
        ("transfer", "Transfer 穿梭框", inputs.create_transfer_page),
        ("date_picker", "DatePicker 日期", inputs.create_date_picker_page),
        ("time_picker", "TimePicker 时间", inputs.create_time_picker_page),
        ("color_picker", "ColorPicker 颜色", inputs.create_color_picker_page),
        ("upload", "UploadWidget 上传", inputs.create_upload_page),
        ("form", "FormLayout 表单", inputs.create_form_page),
    ]),
    ("navigation", "导航与步骤", [
        ("nav_menu", "NavMenu 侧边导航", feedback.create_nav_menu_page),
        ("page_header", "PageHeader 页头", feedback.create_page_header_page),
        ("breadcrumb", "Breadcrumb 面包屑", feedback.create_breadcrumb_page),
        ("tabs", "Tabs 标签页", feedback.create_tabs_page),
        ("anchor", "Anchor 锚点", feedback.create_anchor_page),
        ("pagination", "Pagination 分页", feedback.create_pagination_page),
        ("steps", "Steps 步骤条", feedback.create_steps_page),
    ]),
    ("display", "内容展示", [
        ("avatar", "Avatar 头像", display.create_avatar_page),
        ("badge", "Badge 徽标", display.create_badge_page),
        ("card", "Card 卡片", display.create_card_page),
        ("descriptions", "Descriptions 描述列表", display.create_descriptions_page),
        ("comment", "CommentView 评论", display.create_comment_page),
        ("image_view", "ImageView 图片", display.create_image_view_page),
        ("qrcode_view", "QRCodeView 二维码", display.create_qrcode_page),
        ("carousel", "Carousel 走马灯", display.create_carousel_page),
        ("collapse", "Collapse 折叠面板", display.create_collapse_page),
        ("calendar", "Calendar 日历", display.create_calendar_page),
        ("timeline", "Timeline 时间轴", display.create_timeline_page),
        ("statistic", "Statistic 统计数值", display.create_statistic_page),
        ("empty", "Empty 空状态", display.create_empty_page),
    ]),
    ("feedback", "状态与反馈", [
        ("progress_bar", "ProgressBar 进度条", feedback.create_progress_bar_page),
        ("circle_progress", "CircleProgress 环形进度", feedback.create_circle_progress_page),
        ("spinner", "Spinner 加载中", feedback.create_spinner_page),
        ("skeleton", "Skeleton 骨架屏", feedback.create_skeleton_page),
        ("alert", "Alert 警告提示", feedback.create_alert_page),
        ("message", "Message 全局提示", feedback.create_message_page),
        ("notification", "Notification 通知提醒", feedback.create_notification_page),
        ("result", "ResultView 结果页", feedback.create_result_page),
    ]),
    ("overlays", "弹窗与引导", [
        ("dialog", "Dialog 对话框", feedback.create_dialog_page),
        ("drawer", "Drawer 抽屉", feedback.create_drawer_page),
        ("popconfirm", "Popconfirm 气泡确认", feedback.create_popconfirm_page),
        ("popover", "Popover 气泡卡片", display.create_popover_page),
        ("tooltip", "Tooltip 工具提示", display.create_tooltip_page),
        ("tour", "Tour 漫游引导", feedback.create_tour_page),
    ]),
    ("data_views", "数据视图", [
        ("list_view", "ListWidget 列表", display.create_list_view_page),
        ("table", "Table 表格", display.create_table_page),
        ("tree", "Tree 树", display.create_tree_page),
        ("data_grid", "DataGrid 数据表格", data_views.create_grid_page),
        ("tree_table", "TreeTable 层级表格", data_views.create_tree_page),
        ("filter_panel", "FilterPanel 筛选面板", data_views.create_filter_page),
        ("property_grid", "PropertyGrid 属性表", data_views.create_property_page),
        ("data_inspector", "DataInspector 属性检查器", data_views.create_inspector_page),
    ]),
    ("advanced", "高级组件", [page for _, _, pages in ADVANCED_SECTIONS for page in pages]),
    ("advanced_media", "媒体组件" + EXP_SUFFIX, [page for _, _, pages in media.SECTIONS for page in pages]),
    ("flight_instruments", "飞行与航行仪表" + EXP_SUFFIX, [
        page for _, _, pages in INSTRUMENT_SECTIONS for page in pages
    ]),
    ("medical", "医疗数据可视化与HIS系统" + EXP_SUFFIX, [
        ("medical_waveform", "WaveformView 多通道生理波形", medical.page("medical_waveform")),
        ("medical_ecg", "EcgView 十二导联心电图", medical.page("medical_ecg")),
        ("medical_caliper", "SignalCaliperLayer 波形卡尺层", medical.page("medical_caliper")),
        ("medical_elements", "DicomElementView DICOM 标签查看器", medical.page("medical_elements")),
        ("medical_series", "SeriesStrip 序列缩略条", medical.page("medical_series")),
        ("medical_image", "ImageViewport 医学影像视口", medical.page("medical_image")),
        ("medical_orientation", "OrientationLayer 方向与标尺层", medical.page("medical_orientation")),
        ("medical_window_level", "WindowLevelEditor 窗宽窗位编辑器", medical.page("medical_window_level")),
        ("medical_annotations", "AnnotationLayer 标注与二维测量层", medical.page("medical_annotations")),
        ("medical_mpr", "MprView 多平面重建视口", medical.page("medical_mpr")),
        ("medical_crosshair", "CrosshairLayer 十字定位层", medical.page("medical_crosshair")),
        ("medical_volume", "VolumeView 三维体绘制视口", medical.page("medical_volume")),
        ("medical_mesh", "MeshView 口内扫描与网格视口", medical.page("medical_mesh")),
        ("medical_surface_measure", "SurfaceMeasureLayer 曲面标注与测量层", medical.page("medical_surface_measure")),
        ("medical_odontogram", "Odontogram 牙位图", medical.page("medical_odontogram")),
        ("medical_patient_banner", "PatientBanner 患者信息条", medical.page("medical_patient_banner")),
        ("medical_call_tile", "CallTile 远呼状态单元", medical.page("medical_call_tile")),
        ("medical_frame_navigator", "FrameNavigator 帧与时间轴", medical.page("medical_frame_navigator")),
        ("medical_dimension_selector", "DimensionSelector 多维索引器", medical.page("medical_dimension_selector")),
        ("medical_transfer_function", "TransferFunctionEditor 体绘制传递函数", medical.page("medical_transfer_function")),
        ("medical_fusion", "FusionLayer 双序列融合层", medical.page("medical_fusion")),
        ("medical_segmentation", "SegmentationLayer 分割与轮廓层", medical.page("medical_segmentation")),
        ("medical_landmarks", "LandmarkLayer 对应点与配准复核层", medical.page("medical_landmarks")),
        ("medical_report", "MeasurementReportView 结构化测量视图", medical.page("medical_report")),
        ("medical_dental_grid", "DentalFilmGrid 牙片定位网格", medical.page("medical_dental_grid")),
        ("medical_electrodes", "ElectrodeMap 电极位置示意图", medical.page("medical_electrodes")),
        ("medical_metric", "MetricTile 设备数值单元", medical.page("medical_metric")),
        ("medical_clinical_edit", "ClinicalValueEdit 医学数值输入", medical.page("medical_clinical_edit")),
        ("medical_results", "ResultCellDelegate 检验值表格委托", medical.page("medical_results")),
        ("medical_reference_band", "ReferenceBand 参考区间标尺", medical.page("medical_reference_band")),
        ("medical_bed", "BedTile 床位状态单元", medical.page("medical_bed")),
        ("medical_web_parts", "DicomWebPartsView DICOMweb 资源视图", medical.page("medical_web_parts")),
        ("medical_hl7", "Hl7MessageView HL7 v2 消息查看器", medical.page("medical_hl7")),
        ("medical_fhir", "FhirResourceView FHIR 资源查看器", medical.page("medical_fhir")),
        ("medical_wst", "Wst846MessageView WS/T 846 消息查看器", medical.page("medical_wst")),
        ("medical_vendor", "VendorFieldView 厂商字段查看器", medical.page("medical_vendor")),
        ("medical_curved", "CurvedReformatView 曲面重建视口", medical.page("medical_curved")),
        ("medical_periodontal", "PeriodontalChart 牙周记录图", medical.page("medical_periodontal")),
        ("medical_body_site", "BodySiteMap 身体部位选择图", medical.page("medical_body_site")),
        ("medical_sources", "WFDB 十二导联心电数据", medical.create_sources_page),
    ]),
    ("layouts", "布局预设", list(layouts.LAYOUT_PAGES)),
    ("anim_property", "属性动画", [
        ("anim_property", "属性动画（28）", anim_property.create_page),
    ]),
    ("anim_painted", "自绘动画", [
        ("anim_painted", "自绘动画（24）", anim_painted.create_page),
    ]),
    ("workspaces", "桌面工作区", [
        ("workspace_view", "WorkspaceView 工作区", workspaces.create_workspace_page),
        ("dock_manager", "DockManager 停靠管理", docking.create_dock_page),
        ("auto_hide_dock", "AutoHideDockWidget 自动隐藏", docking.create_auto_hide_page),
        ("missing_dock", "MissingDockPanel 缺失面板", docking.create_missing_page),
        ("tab_workspace", "TabWorkspace 标签工作区", workspaces.create_tabs_page),
        ("bottom_panel", "BottomPanel 底部面板", workspaces.create_bottom_page),
        ("floating_panel", "FloatingPanel 浮动面板", workspaces.create_floating_page),
        ("command_palette", "CommandPalette 命令面板", workspaces.create_command_page),
    ]),
    ("desktop", "扩展与集成", [
        ("desktop_contributions", "桌面 UI Contribution", desktop_contributions.create_page),
        ("showcase_workbench", "UIKit Showcase Workbench", showcase_workbench.create_page),
    ]),
]

__all__ = ["NAV"]
