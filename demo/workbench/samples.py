# -*- coding: utf-8 -*-
"""工作台左侧条目对应的可操作示例和代码片段。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHeaderView, QStackedWidget, QVBoxLayout, QWidget

from InstructionX_UIKit.code_editor import CodeEditor
from InstructionX_UIKit.components import Button, DataGrid, Switch, Tree
from InstructionX_UIKit.data import DataColumn, DataModel
from InstructionX_UIKit.theme import T

from .chrome import CATALOG
from .progress import ProgressPreview, SampleCard, caption


class PreviewStack(QStackedWidget):
    """保留预览页的当前条目和编辑器草稿。右侧面板在切换标签时保持原值。"""

    navigate = Signal(str)

    def __init__(self, parent, inspector):
        super().__init__(parent)
        self.setProperty("role", "canvas")
        self.inspector = inspector
        self.en = inspector.en
        self.current = "progress"
        self.progress = ProgressPreview(self, inspector)
        self.pages = {"progress": self.progress, "slider": self.progress}
        self.addWidget(self.progress)
        hidden = QWidget(self)
        self.paused = Button("Show preview" if self.en else "显示预览", parent=hidden)
        self.paused.clicked.connect(inspector.preview.click)
        layout = QVBoxLayout(hidden)
        layout.addWidget(self.paused, 0, Qt.AlignCenter)
        self.addWidget(hidden)
        self.hidden_preview = hidden
        inspector.preview.toggled.connect(self._visible)

    def _visible(self, visible):
        self.setCurrentWidget(self.pages[self.current] if visible else self.hidden_preview)

    def select(self, key):
        if key not in self.pages:
            self.pages[key] = self._build(key)
            self.addWidget(self.pages[key])
        self.current = key
        self._visible(self.inspector.preview.isChecked())
        # 滑杆演示直接复用三控件联动，键盘焦点定位到对应控件。
        if key == "slider":
            self.progress.slider.setFocus(Qt.ShortcutFocusReason)

    def _build(self, key):
        en = self.en
        wrapper = QWidget(self)
        wrapper.setProperty("role", "canvas")
        layout = QVBoxLayout(wrapper)
        pad = T("layout.page.pad")
        layout.setContentsMargins(pad, pad, pad, pad)
        title = next(name for _, _, items in CATALOG for item, _, name, _ in items if item == key)
        card = SampleCard(wrapper, title, "Preview" if en else "预览", accent=True)
        layout.addWidget(card)
        if key in ("button", "switch"):
            card.body.addStretch()
            if key == "button":
                button = Button("Advance by 10" if en else "进度增加 10", variant="primary",
                                size="lg", parent=card)
                button.clicked.connect(self._advance)
                card.body.addWidget(button, 0, Qt.AlignCenter)
                bar = caption(card, "", "title.md", "semibold")
                self.inspector.value.valueChanged.connect(lambda value: bar.setText(f"{value}%"))
                bar.setText(f"{self.inspector.value.value()}%")
                card.body.addWidget(bar, 0, Qt.AlignCenter)
            else:
                control = Switch(checked=self.inspector.enabled.isChecked(), parent=card)
                name = "Enable progress controls" if en else "启用进度控件"
                control.setAccessibleName(name)
                control.toggled.connect(self.inspector.enabled.setChecked)
                self.inspector.enabled.toggled.connect(control.setChecked)
                card.body.addWidget(control, 0, Qt.AlignCenter)
                card.body.addWidget(caption(card, name), 0, Qt.AlignCenter)
            card.body.addStretch()
        elif key == "tree":
            tree = Tree(parent=card)
            for zh, english, rows in CATALOG:
                root = tree.add_item(english if en else zh)
                for item, text, name, _ in rows:
                    node = tree.add_item(name if en else text, parent=root)
                    node.setData(0, Qt.UserRole, item)
            tree.expand_all()
            tree.itemActivated.connect(self._tree_item)
            card.body.addWidget(tree, 1)
            card.detail.setText("Open a component" if en else "双击打开组件")
        elif key == "grid":
            labels = ("Group", "Component", "ID") if en else ("分类", "组件", "标识符")
            columns = [DataColumn(key, title) for key, title in zip(("group", "name", "id"), labels)]
            rows = [(english if en else zh, name if en else text, item)
                    for zh, english, items in CATALOG for item, text, name, _ in items]
            grid = DataGrid(model=DataModel(columns, rows, parent=card), parent=card)
            grid.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            grid.set_sorting_enabled(True)
            grid.activated.connect(self._grid_item)
            card.body.addWidget(grid, 1)
            card.detail.setText("Sort or open" if en else "点击表头排序，双击打开")
        elif key == "editor":
            editor = CodeEditor(parent=card)
            editor.set_language("python")
            editor.set_minimap_visible(False)
            editor.set_text(self.progress.source())
            card.body.addWidget(editor, 1)
            card.detail.setText("Editable draft" if en else "可编辑草稿")
        return wrapper

    def _advance(self):
        control = self.inspector.value
        control.setValue(0 if control.value() == 100 else min(100, control.value() + 10))

    def _tree_item(self, item, column):
        if key := item.data(0, Qt.UserRole):
            self.navigate.emit(key)

    def _grid_item(self, index):
        self.navigate.emit(index.model().value(index.row(), "id"))

    def source(self, key):
        """下栏只展示与当前操作相关的片段，用户草稿不参与执行。"""
        if key in ("progress", "slider"):
            return self.progress.source()
        examples = {
            "button": (
                "from InstructionX_UIKit.components import Button",
                'button = Button("+10", variant="primary", size="lg")',
                "button.clicked.connect(advance)",
            ),
            "switch": (
                "from InstructionX_UIKit.components import Switch",
                f"control = Switch(checked={self.inspector.enabled.isChecked()})",
                "control.toggled.connect(progress.setEnabled)",
            ),
            "tree": (
                "from InstructionX_UIKit.components import Tree",
                "tree = Tree()",
                'root = tree.add_item("Controls")',
                'tree.add_item("Slider", parent=root)',
                "tree.expand_all()",
            ),
            "grid": (
                "from InstructionX_UIKit.components import DataGrid",
                "from InstructionX_UIKit.data import DataModel",
                'model = DataModel(["group", "name"], [("Controls", "Slider")])',
                "grid = DataGrid(model=model)",
                "grid.set_sorting_enabled(True)",
            ),
            "editor": (
                "from InstructionX_UIKit.code_editor import CodeEditor",
                "editor = CodeEditor()",
                'editor.set_language("python")',
                "editor.set_minimap_visible(False)",
                "editor.set_text(source)",
            ),
            "charts": (
                "from InstructionX_UIKit.charts import ChartWidget",
                "chart = ChartWidget()",
                "chart.set_option(options)",
                'tabs.add_tab("chart", chart, "Chart")',
            ),
            "blueprint": (
                "from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph",
                "from PySide6.QtCore import QPointF",
                "graph = BlueprintGraph()",
                "canvas = BlueprintCanvas(graph)",
                'canvas.add_node_at("start", QPointF(45, 166))',
                "canvas.fit_view()",
            ),
        }
        return "\n".join(examples[key])
