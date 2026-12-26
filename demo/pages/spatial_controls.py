# -*- coding: utf-8 -*-
"""工作台的断点布局、只读对象树与属性检查。"""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QBoxLayout, QGridLayout, QVBoxLayout, QWidget

from InstructionX_UIKit.components import IconButton, PropertyEntry, PropertyGrid, TreeTable
from InstructionX_UIKit.theme import T
from ..manual.primitives import label


def zoom_button(parent, symbol, text, callback):
    button = IconButton(parent=parent, text=symbol, variant="default", accessible_name=text)
    button.setToolTip(text)
    button.clicked.connect(callback)
    return button


class Bar(QWidget):
    """跨过断点才重新排布，保持原有控件、选择和焦点。"""

    def __init__(self, parent, controls, compact, *, stretch=None):
        super().__init__(parent)
        self.box = QGridLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(T("layout.inline.gap"))
        self.controls = controls
        self.compact = compact
        self.stretch = stretch
        self.narrow = None
        self.adapt(True)

    def adapt(self, narrow):
        if narrow == self.narrow:
            return
        self.narrow = narrow
        for child in self.controls:
            self.box.removeWidget(child)
        for k in range(len(self.controls)+1):
            self.box.setColumnStretch(k, 0)
        if narrow:
            for i, (row, col, width) in enumerate(self.compact):
                self.box.addWidget(self.controls[i], row, col, 1, width)
        else:
            for i, item in enumerate(self.controls):
                self.box.addWidget(item, 0, i)
            self.box.setColumnStretch(self.stretch if self.stretch is not None else len(self.controls), 1)
        self.updateGeometry()


class ObjectInspector(QWidget):
    """键盘选择部件、测站或藏品，显示当前数据的单位和来源索引。"""

    def __init__(self, board):
        super().__init__(board.panel)
        self.board = board
        self.model = QStandardItemModel(self)
        self.tree = TreeTable(model=self.model, parent=self, row_height=T("layout.control.h.md"),
                              empty_text="加载场景后可浏览对象")
        self.tree.setHeaderHidden(True)
        self.tree.setAccessibleName("空间对象")
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.selectionModel().currentChanged.connect(self._select)
        self.tree.activated.connect(self._focus)
        self.grid = PropertyGrid(parent=self, empty_text="选择对象查看属性")
        self.grid.setAccessibleName("对象属性")
        self.grid.horizontalHeader().resizeSection(1, T("layout.control.h.md")*5)
        self.grid.setMinimumHeight(T("layout.control.h.md")*6)
        box = QVBoxLayout(self)
        box.setSpacing(T("layout.card.gap"))
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(label(self, "空间对象", "md", "semibold"))
        box.addWidget(self.tree, 4)
        box.addWidget(label(self, "对象属性", "md", "semibold"))
        box.addWidget(self.grid, 5)
        self.by_id = {}

    def clear(self):
        self.model.clear()
        self.by_id.clear()
        self.grid.set_entries([])

    def populate(self):
        self.clear()
        board = self.board

        def row(title, kind, key, parent=None):
            item = QStandardItem(title)
            item.setData((kind, key), Qt.UserRole)
            item.setEditable(False)
            if parent is not None and parent in self.by_id:
                self.by_id[parent].appendRow(item)
            else:
                self.model.appendRow(item)
            self.by_id[key] = item

        if board.robot is not None:
            for part in board.view.scene.entities:
                name = (part.label or part.entity_id).replace("/0", "  ·  网格")
                row(name, "part", part.entity_id, part.parent)
        elif board.gallery is not None:
            for i, path in enumerate(board.artworks):
                row(path.name, "art", i)
        elif board.sequence is not None:
            for i, station in enumerate(board.sequence.scans):
                row(f"测站 {i+1:02d}    ·    {board.sequence.times[i]:.1f} s", "station", i)
        self.tree.expandAll()

    def _properties(self, pairs):
        self.grid.set_entries([PropertyEntry(str(i), key, value, editable=False)
                               for i, (key, value) in enumerate(pairs)])

    def show_hit(self, hit):
        if hit is None:
            self.grid.set_entries([])
            return
        pairs = [("对象", hit.object_id), ("图层", hit.layer), ("坐标系", hit.frame_id),
                 ("原始索引", "—" if hit.approximate else hit.source_id),
                 *((k, f"{v:.4f} m") for k, v in zip("XYZ", hit.point)),
                 ("来源", hit.source), ("采样时间", f"{hit.stamp_ns/1.e9:.4f} s"),
                 ("地图修订", hit.revision), ("块修订", hit.block_revision)]
        pairs.extend((k, str(v)) for k, v in hit.attributes)
        self._properties(pairs)

    def _select(self, current, previous):
        if not current.isValid():
            return
        kind, key = current.data(Qt.UserRole)
        board = self.board
        if kind == "part":
            board.view.select_object(key)
        elif kind == "station" and board.sequence:
            if board.replay.playing:
                board.replay.action("toggle")
            board.replay.seek(float(board.replay._marks[key]))
            pt = board.sequence.positions[key, :3, 3]
            self._properties([("测站", key+1), ("原始索引", board.sequence.scans[key]),
                              ("实测时间", f"{board.sequence.times[key]:.3f} s"),
                              *((k, f"{v:.4f} m") for k, v in zip("XYZ", pt))])
        elif kind == "art" and board.gallery is not None:
            path = board.artworks[key]
            self._properties([("文件", path.name), ("坐标", "局部"), ("类型", "高斯外观")])
            if board.gallery_mode.current():
                self._locate_art(key)

    def _locate_art(self, key):
        if self.board.art.currentIndex() == key:
            self.board._refocus_art(key)
        else:
            self.board.art.setCurrentIndex(key)

    def _focus(self, index):
        kind, key = index.data(Qt.UserRole)
        if kind == "part":
            self.board.view.select_object(key, focus=True)
        elif kind == "art":
            self._locate_art(key)
        elif kind == "station":
            self.board.angles.set_current(2)


class AdaptiveControls:
    """使窄窗口属性独立展开，主视口和时间线不被右栏挤压。"""

    def _adapt(self, width):
        compact = width < T("breakpoint.md")
        wide = width >= T("breakpoint.lg")
        mode = compact, wide
        if getattr(self, "_adapted", None) == mode:
            return
        self._adapted = mode
        self.body.setDirection(QBoxLayout.TopToBottom if compact else QBoxLayout.LeftToRight)
        self.panel.setMaximumWidth(16777215 if compact else T("layout.sidebar.w"))
        self.panel.setMinimumWidth(0 if compact else T("layout.sidebar.w"))
        self.panel.setVisible(wide if self._panel_choice is None else self._panel_choice)
        self.playrow.adapt(compact)
        self.robotrow.adapt(compact)
        self.artrow.adapt(compact)
        self.footer.adapt(compact)
        self.view.setMinimumHeight(T("layout.control.h.md") * (9 if compact else 14))
        self.prev.setText("上一站" if not compact else "上一")
        self.next.setText("下一站" if not compact else "下一")
        self._panel_state()

    def _panel_state(self):
        shown = not self.panel.isHidden()
        self.panel_btn.setProperty("expanded", shown)
        self.panel_btn.setAccessibleDescription("已展开" if shown else "已收起")
        self.panel_btn.setToolTip("收起检查器" if shown else "展开检查器")

    def _toggle_panel(self):
        self._panel_choice = self.panel.isHidden()
        self.panel.setVisible(self._panel_choice)
        self._panel_state()

    def _zoom(self):
        cam = self.view.camera
        self.view.set_camera(cam.zoom_at(1.25 if self.sender() is self.closer else .8,
                                         self.view.width()*.5, self.view.height()*.5))

    def eventFilter(self, obj, event):
        if obj is getattr(self, "view", None) and event.type() == QEvent.KeyPress and not event.modifiers():
            if self.sequence and event.key() in (Qt.Key_1, Qt.Key_2, Qt.Key_3):
                self.faults.set_current(event.key()-Qt.Key_1)
                self.tabs.set_current(0)
                return True
            if event.key() == Qt.Key_R:
                self._reset()
                return True
            if event.key() == Qt.Key_F and self.sequence is None:
                if self.robot is not None:
                    self._angle(2)
                return True
            if event.key() == Qt.Key_M and self.gallery is not None:
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and not self.panel.isHidden() and self.width() < T("breakpoint.lg"):
            self._toggle_panel()
            self.view.setFocus()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event):
        if hasattr(self, "footer"):
            self._adapt(event.size().width())
        super().resizeEvent(event)
