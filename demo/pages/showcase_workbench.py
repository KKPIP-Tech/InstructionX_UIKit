# -*- coding: utf-8 -*-
"""UIKit Showcase Workbench 演示页。

本页把 UIKit 的工作区、Dock、DataGrid、Chart、Blueprint 和 CodeEditor
组合成一个独立的验证工作台。所有行数据、图表序列、节点拓扑、编辑器文本、
布局状态和按钮回调都由 Demo 创建，Kit 只提供被调用的组件和工作区容器。
"""

from __future__ import annotations

from datetime import date
from enum import Enum

from PySide6.QtCore import QPointF, QSignalBlocker, Qt
from PySide6.QtGui import QAction, QColor, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSplitter,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.code_editor import CodeEditor, DiffEditor
from InstructionX_UIKit.components import (
    Button,
    ComboBox,
    DataGrid,
    LogViewer,
    NavMenu,
    PropertyEntry,
    PropertyEditorSpec,
    PropertyGrid,
    SegmentedControl,
    TaskItem,
    TaskPanel,
)
from InstructionX_UIKit.data import DataColumn, DataModel
from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.desktop import (
    DockManager,
    DockPanelSpec,
    PaintContribution,
    PaintContributionHost,
    PaintContributionRegistry,
    WorkspaceLayout,
    WorkspaceView,
    set_screen_adaptation,
)
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph
from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property

from .blueprint import DEMO_OWNER, register_demo_node_types
from .common import Card, hint_label, make_page

__all__ = ["create_page", "ShowcaseWorkbench"]


class _DemoFormat(Enum):
    JSON = "JSON"
    CSV = "CSV"


class ShowcaseWorkbench(QMainWindow):
    """由 Demo 提供上下文的集成工作台窗口。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("showcase-workbench")
        self.setDockNestingEnabled(True)
        self.setWindowTitle("UIKit Showcase Workbench")
        self.resize(1120, 700)
        self.setMinimumSize(860, 560)
        set_screen_adaptation(self)
        self._layout_snapshot: dict | None = None
        self._density_manager = DensityManager(self)
        self._status = QLabel("Demo 工作台已就绪", self)
        set_property(self._status, "role", "secondary")

        self._workspace = WorkspaceView(parent=self)
        self.setCentralWidget(self._workspace)
        self._dock = DockManager(self, "uikit-showcase", self)

        self._build_toolbar()
        self._build_tabs()
        self._build_docks()
        self._workspace.set_bottom_panel(
            self._build_log_panel(), "日志", closable=False, visible=True
        )
        self._build_task_panel()

    @property
    def workspace(self) -> WorkspaceView:
        """返回 Demo 工作台使用的工作区容器。"""
        return self._workspace

    @property
    def dock_manager(self) -> DockManager:
        """返回 Demo 工作台使用的 Dock 管理器。"""
        return self._dock

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("工作台操作", self)
        toolbar.setObjectName("showcase-toolbar")
        self.addToolBar(Qt.TopToolBarArea, toolbar)

        save_action = QAction("保存布局", toolbar)
        save_action.triggered.connect(self._save_layout)
        restore_action = QAction("恢复布局", toolbar)
        restore_action.triggered.connect(self._restore_layout)
        inspector_action = QAction("切换属性", toolbar)
        inspector_action.triggered.connect(
            lambda: self._dock.set_panel_visible(
                "showcase.inspector",
                not bool(self._dock.panel("showcase.inspector")
                         and self._dock.panel("showcase.inspector").isVisible()),
            )
        )
        toolbar.addAction(save_action)
        toolbar.addAction(restore_action)
        toolbar.addAction(inspector_action)
        toolbar.addSeparator()
        density_label = QLabel("密度", toolbar)
        density_label.setProperty("role", "secondary")
        toolbar.addWidget(density_label)
        density_combo = QComboBox(toolbar)
        density_combo.setObjectName("showcase-density")
        density_combo.addItem("紧凑", "compact")
        density_combo.addItem("标准", "standard")
        density_combo.addItem("触控", "touch")
        density_combo.setCurrentIndex(1)
        density_combo.currentIndexChanged.connect(
            lambda index: self._density_manager.apply(
                density_combo.itemData(index)
            )
        )
        toolbar.addWidget(density_combo)
        theme_label = QLabel("主题", toolbar)
        theme_label.setProperty("role", "secondary")
        toolbar.addWidget(theme_label)
        theme_combo = QComboBox(toolbar)
        theme_combo.setObjectName("showcase-theme")
        theme_combo.addItem("亮色", "light")
        theme_combo.addItem("暗色", "dark")
        theme_combo.addItem("跟随系统", "system")
        self._theme_combo = theme_combo
        self._sync_theme()
        theme_combo.currentIndexChanged.connect(self._select_theme)
        ThemeManager.instance().theme_changed.connect(self._sync_theme)
        toolbar.addWidget(theme_combo)
        toolbar.addWidget(self._status)

    def _sync_theme(self) -> None:
        """保留跟随系统的选择，同时响应工作台之外的主题修改。"""
        combo = self._theme_combo
        with QSignalBlocker(combo):
            combo.setCurrentIndex(combo.findData(ThemeManager.instance().mode))

    def _select_theme(self, index: int) -> None:
        if index >= 0:
            ThemeManager.instance().set_mode(self._theme_combo.itemData(index))

    def _build_tabs(self) -> None:
        tabs = self._workspace.tab_workspace
        tabs.add_tab("overview", self._build_overview(), "概览", closable=False)
        tabs.add_tab("data", self._build_data_view(), "数据", closable=False)
        tabs.add_tab("chart", self._build_chart_view(), "图表", closable=False)
        tabs.add_tab("graph", self._build_graph_view(), "蓝图", closable=False)
        tabs.add_tab("editor", self._build_editor_view(), "编辑器", closable=False)
        tabs.set_current_tab("overview")

    def _build_overview(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(T("layout.card.pad_x"), T("layout.card.pad_top"),
                                  T("layout.card.pad_x"), T("layout.card.pad_bottom"))
        layout.setSpacing(T("layout.card.gap"))
        title = QLabel("组合工作台")
        set_font(title, "font.title.lg", "bold")
        set_property(title, "role", "primary")
        layout.addWidget(title)
        description = hint_label(
            "这个工作台只验证 UIKit 的组件组合与工作区能力。示例数据、节点图、"
            "编辑器内容和布局操作全部由 Demo 提供。"
        )
        layout.addWidget(description)
        for text in (
            "左侧导航切换数据、图表、蓝图和编辑器标签。",
            "右侧属性面板和底部日志、任务面板由 UIKit 容器管理。",
            "工具栏的保存与恢复只操作 Demo 内存中的 WorkspaceLayout 快照。",
        ):
            item = QLabel(text)
            item.setWordWrap(True)
            set_property(item, "role", "secondary")
            layout.addWidget(item)
        layout.addStretch(1)
        return page

    def _build_data_view(self) -> QWidget:
        columns = [
            DataColumn("service", "服务"),
            DataColumn("status", "状态"),
            DataColumn("latency", "延迟 ms"),
            DataColumn("owner", "负责人"),
        ]
        rows = [
            {
                "service": service,
                "status": "正常" if index % 4 else "观察",
                "latency": 18 + index * 3,
                "owner": ("平台组" if index % 2 else "客户端组"),
            }
            for index, service in enumerate(
                ("gateway", "chart", "graph", "editor", "theme", "data"),
                start=1,
            )
        ]
        grid = DataGrid(model=DataModel(columns, rows))
        grid.setObjectName("showcase-data-grid")
        return grid

    def _build_chart_view(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.card.gap"))
        chart = ChartWidget()
        chart.setObjectName("showcase-chart")
        chart.set_option({
            "title": {"text": "Demo 服务延迟"},
            "tooltip": {"trigger": "axis"},
            "xAxis": {"type": "category", "data": ["一", "二", "三", "四", "五", "六"]},
            "yAxis": {"type": "value"},
            "series": [{
                "type": "line",
                "name": "延迟",
                "data": [18, 24, 21, 31, 27, 23],
                "showSymbol": True,
            }],
        })
        # 这条阈值线是 Demo 的示例标注，绘制贡献 API 只负责提供宿主无关
        # 的透明 QPainter 图层，不读取或生成图表业务数据。
        paint_registry = PaintContributionRegistry(chart)

        def paint_threshold(painter, rect, context):
            painter.save()
            try:
                painter.setPen(QPen(
                    QColor(T("color.warning")),
                    int(T("layout.indicator.w")),
                ))
                y = rect.top() + rect.height() * float(
                    context["marker_ratio"]
                )
                painter.drawLine(rect.left() + T("space.4"), y,
                                 rect.right() - T("space.4"), y)
            finally:
                painter.restore()

        paint_registry.register(PaintContribution(
            "demo-threshold", "Demo 阈值标记", owner="demo.showcase",
            z_index=20, paint=paint_threshold,
        ))
        paint_host = PaintContributionHost(
            chart,
            paint_registry,
            {"marker_ratio": 0.58},
        )
        # Demo 持有宿主和注册表，确保页面销毁前上下文与回调生命周期明确。
        chart._showcase_paint_registry = paint_registry
        chart._showcase_paint_host = paint_host
        throughput = ChartWidget()
        throughput.setObjectName("showcase-chart-throughput")
        throughput.set_option({
            "title": {"text": "Demo 请求吞吐"},
            "xAxis": {"type": "category", "data": ["一", "二", "三", "四", "五", "六"]},
            "yAxis": {"type": "value"},
            "series": [{
                "type": "bar",
                "name": "请求数",
                "data": [120, 146, 132, 168, 154, 181],
            }],
        })
        layout.addWidget(chart, 1)
        layout.addWidget(throughput, 1)
        return page

    def _build_graph_view(self) -> QWidget:
        register_demo_node_types()
        graph = BlueprintGraph()
        canvas = BlueprintCanvas(graph, owner=DEMO_OWNER)
        canvas.setObjectName("showcase-blueprint")
        start = canvas.add_node_at("start", QPointF(60, 120))
        load = canvas.add_node_at("load_image", QPointF(280, 120))
        normalize = canvas.add_node_at("normalize", QPointF(500, 120))
        save = canvas.add_node_at("save_result", QPointF(720, 120))
        graph.add_edge(start.id, "out", load.id, "in")
        graph.add_edge(load.id, "out", normalize.id, "in")
        graph.add_edge(normalize.id, "out", save.id, "in")
        canvas.fit_view()
        return canvas

    def _build_editor_view(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Vertical, page)
        editor = CodeEditor()
        editor.setObjectName("showcase-editor")
        editor.set_language("python")
        editor.set_text(
            "from InstructionX_UIKit import DataGrid\n\n"
            "grid = DataGrid(model=caller_model)\n"
            "grid.set_sorting_enabled(True)\n"
        )
        diff = DiffEditor()
        diff.setObjectName("showcase-diff-editor")
        diff.set_documents(
            "grid.set_sorting_enabled(False)\n",
            "grid.set_sorting_enabled(True)\n",
            "python",
            old_title="Demo v1",
            new_title="Demo v2",
        )
        splitter.addWidget(editor)
        splitter.addWidget(diff)
        splitter.setSizes([260, 260])
        layout.addWidget(splitter)
        return page

    def _build_docks(self) -> None:
        navigation = NavMenu()
        navigation.add_group("工作台")
        for tab_id, title in (
            ("overview", "概览"),
            ("data", "数据"),
            ("chart", "图表"),
            ("graph", "蓝图"),
            ("editor", "编辑器"),
        ):
            navigation.add_item(
                tab_id,
                title,
                group="工作台",
            )
        navigation.currentChanged.connect(
            self._workspace.tab_workspace.set_current_tab
        )
        navigation.set_current("overview")

        inspector = PropertyGrid(
            [
                PropertyEntry("workspace", "工作区", "Showcase", group="Demo"),
                PropertyEntry("theme", "主题", "跟随全局", group="Demo", editable=False),
                PropertyEntry("sample_rows", "示例行数", 6, group="数据"),
                PropertyEntry("live_preview", "实时预览", True, group="显示"),
                PropertyEntry(
                    "format", "导出格式", _DemoFormat.JSON, group="数据",
                    editor=PropertyEditorSpec(
                        "enum",
                        {"choices": [("JSON", _DemoFormat.JSON), ("CSV", _DemoFormat.CSV)]},
                    ),
                ),
                PropertyEntry(
                    "release_date", "发布日期", date(2026, 12, 18), group="Demo",
                    editor="date",
                ),
                PropertyEntry(
                    "accent", "强调色", QColor(T("color.primary")), group="显示",
                    editor="color",
                ),
                PropertyEntry(
                    "metadata", "元数据", {"source": "Demo", "editable": True},
                    group="Demo", editor="structured",
                ),
            ],
            empty_text="暂无 Demo 属性",
        )
        inspector.setObjectName("showcase-property-grid")

        self._dock.add_panel(
            DockPanelSpec(
                "showcase.navigator", "导航", owner="demo.showcase",
                area="left", panel_type="navigation",
            ),
            navigation,
        )
        self._dock.add_panel(
            DockPanelSpec(
                "showcase.inspector", "属性", owner="demo.showcase",
                area="right", panel_type="property", auto_hide=True,
            ),
            inspector,
        )

    def _build_log_panel(self) -> QWidget:
        log = LogViewer(max_lines=200)
        log.append_lines(
            [
                "Demo 日志面板：工作台初始化完成。",
                "布局快照保存在 Demo 内存中。",
                "日志内容由 Showcase Workbench 提供。",
            ]
        )
        return log

    def _build_task_panel(self) -> None:
        # 示例任务和更新状态均由 Demo 提供，TaskPanel 只负责展示。
        from .activity import TASK_STATUS_LABELS

        panel = TaskPanel(
            [
                TaskItem("workbench-load", "加载工作台示例", "success", 100, "Demo 初始化完成"),
                TaskItem("workbench-check", "检查组件契约", "running", 68, "正在检查公开 API"),
            ],
            title="任务",
            max_tasks=20,
        )
        panel.set_status_labels(TASK_STATUS_LABELS)
        panel.update_task("workbench-check", progress=82, detail="Demo 检查已完成大半")
        self._dock.add_panel(
            DockPanelSpec(
                "showcase.tasks", "任务", owner="demo.showcase",
                area="bottom", panel_type="tasks",
            ),
            panel,
        )

    def _save_layout(self) -> None:
        self._layout_snapshot = self._dock.save_layout(include_toolbars=True).to_dict()
        self._status.setText("Demo 布局已保存到内存")

    def _restore_layout(self) -> None:
        if self._layout_snapshot is None:
            self._status.setText("尚未保存 Demo 布局")
            return
        layout = WorkspaceLayout.from_dict(self._layout_snapshot)
        diagnostics = self._dock.restore_layout(
            layout, show_missing=True, include_toolbars=True,
        )
        self._status.setText(
            "Demo 布局已恢复" if not diagnostics
            else "Demo 布局已恢复，存在诊断信息"
        )


class WorkbenchLauncher(Card):
    """专题页只创建启动控件。工作台拥有独立的顶层窗口和完整停靠区域。"""

    def __init__(self):
        super().__init__(
            "组件预览工作区",
            description="宣传片 00:33 的工作区。拖动滑杆，将进度从 47% 调到 77%，"
                        "再把「属性面板」拖出窗口，切换到「图表」查看四种图表。",
        )
        tools = QHBoxLayout()
        tools.setSpacing(T("layout.gutter"))
        self.open_button = Button("打开组合工作台", variant="primary", size="lg", parent=self)
        self.open_button.setObjectName("open-component-workbench")
        self.open_button.clicked.connect(self._launch)
        tools.addWidget(self.open_button)
        self.language = SegmentedControl(["中文", "English"], parent=self)
        self.language.setAccessibleName("工作台语言")
        self.language.currentChanged.connect(self._language_changed)
        tools.addWidget(self.language)
        tools.addStretch()
        self.theme = ComboBox(parent=self)
        self.theme.setObjectName("showcase-theme")
        self.theme.setAccessibleName("全局主题")
        self.theme.setToolTip("切换手册与工作台的主题")
        for label, mode in (("亮色", "light"), ("暗色", "dark"), ("跟随系统", "system")):
            self.theme.addItem(label, mode)
        self._sync_theme()
        self.theme.currentIndexChanged.connect(self._theme_changed)
        ThemeManager.instance().theme_changed.connect(self._sync_theme)
        tools.addWidget(self.theme)
        self.layout().addLayout(tools)
        self.layout().addWidget(hint_label(
            "按 Ctrl+K 查找命令，输入「恢复默认布局」并回车。也可以直接按 Ctrl+1。",
        ))

    def _sync_theme(self):
        with QSignalBlocker(self.theme):
            self.theme.setCurrentIndex(self.theme.findData(ThemeManager.instance().mode))

    def _theme_changed(self):
        ThemeManager.instance().set_mode(self.theme.currentData())

    def _language_changed(self):
        if hasattr(self.page, "article"):
            self.page.article.sample.set_options(**self._options())

    def _options(self):
        return {"english": True} if self.language.current() == 1 else {}

    def _launch(self):
        from ..manual.code import ExampleRunner
        from ..manual.examples import lessons
        ExampleRunner.for_window(self.window()).open(
            "组合工作台", lessons()["showcase_workbench"], **self._options())


def create_page() -> QWidget:
    """创建组合工作台专题，按钮和下方代码示例使用同一个窗口工厂。"""
    launcher = WorkbenchLauncher()
    page = make_page(
        "组合工作台",
        "在独立窗口里组合组件列表、属性面板、标签页和 Python 用法，体验面板停靠与布局恢复。",
        [launcher],
    )
    launcher.page = page
    return page
