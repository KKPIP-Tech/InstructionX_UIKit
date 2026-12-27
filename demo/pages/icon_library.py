# -*- coding: utf-8 -*-
"""Iconoir 图标库浏览器（设计基础 → 图标库）。

完整加载 Iconoir v7.12.1 的 1,671 个图标（1,383 Regular + 288 Solid），
提供搜索、Regular/Solid 过滤、尺寸/描边预览和单击复制接口示例。
"""

from collections import OrderedDict

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from InstructionX_UIKit import (
    ICONOIR_NAMES,
    ICONOIR_REGULAR_NAMES,
    ICONOIR_SOLID_NAMES,
    ICONOIR_VERSION,
    get_pixmap,
)
from InstructionX_UIKit.components import Button, ComboBox, LineEdit
from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property

from .common import Section, flow_row, hint_label, make_page

__all__ = ["create_page"]

_PAGE_SIZE = 32
_PAGE_STROKE = 1.5


class _Swatch(QWidget):
    """单个调色盘色块：自绘圆角方块 + 选中描边。"""

    clicked = Signal(str, QColor)

    def __init__(self, token: str, color: QColor, parent=None):
        super().__init__(parent)
        self._token = token
        self._color = QColor(color)
        self._selected = False
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(token)

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt 命名
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(2, 2, -2, -2)
        p.setBrush(self._color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)
        if self._selected:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(T("color.text.primary")), 2))
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        p.end()

    def mousePressEvent(self, event):  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._token, QColor(self._color))
        super().mousePressEvent(event)


class _ColorPalette(QWidget):
    """主题语义色调色盘；点击后实时刷新图标颜色。"""

    color_changed = Signal(str, QColor)

    #: 预置色：主色/成功/警告/危险/正文/次要文本
    TOKENS = (
        "color.primary",
        "color.success",
        "color.warning",
        "color.danger",
        "color.text.primary",
        "color.text.secondary",
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(T("space.2"))
        self._swatches = []
        self._selected = "color.primary"
        for token in self.TOKENS:
            swatch = _Swatch(token, QColor(T(token)), self)
            swatch.clicked.connect(self._on_swatch)
            lay.addWidget(swatch)
            self._swatches.append(swatch)
        lay.addStretch(1)
        self.select(self._selected)

    def select(self, token: str) -> None:
        self._selected = token
        for swatch in self._swatches:
            swatch.set_selected(swatch._token == token)

    def refresh(self) -> None:
        """主题切换后重取令牌色。"""
        for swatch in self._swatches:
            swatch.set_color(QColor(T(swatch._token)))

    def _on_swatch(self, token: str, color: QColor) -> None:
        self.select(token)
        self.color_changed.emit(token, color)


class _IconTile(QStyledItemDelegate):
    """在视口请求绘制时才渲染图标。列表项只持有稳定的图标名。"""

    def sizeHint(self, option, index):  # noqa: N802
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        grid = self.parent()
        name = index.data(Qt.UserRole)
        selected = option.state & QStyle.State_Selected
        hovered = option.state & QStyle.State_MouseOver
        focused = option.state & QStyle.State_HasFocus
        painter.save()
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            cell = option.rect.adjusted(2, 2, -2, -2)
            if selected or hovered or focused:
                radius = T("radius.md")
                painter.setPen(QPen(QColor(T("color.focus"))) if focused else Qt.NoPen)
                painter.setBrush(QColor(T("color.primary.subtle" if selected else "color.bg.subtle")))
                painter.drawRoundedRect(cell, radius, radius)
            gap = T("space.1")
            label = cell.adjusted(gap, 0, -gap, -gap)
            label.setTop(label.bottom() - option.fontMetrics.height() + 1)
            tile = cell.adjusted(0, 0, 0, label.top() - cell.bottom() - 1)
            icon_area = QRect(0, 0, grid._size, grid._size)
            icon_area.moveCenter(tile.center())
            grid.icon_for(name).paint(painter, icon_area, Qt.AlignCenter)
            text = option.fontMetrics.elidedText(name, Qt.ElideMiddle, label.width())
            painter.setPen(QColor(T("color.text.primary" if selected else "color.text.secondary")))
            painter.drawText(label, Qt.AlignCenter, text)
        finally:
            painter.restore()


class _IconGrid(QListWidget):
    """保留搜索和选择位置，只缓存最近绘制的少量图标。"""

    _LIMIT = 128

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = {}
        self._cache = OrderedDict()
        self._color = QColor(T("color.primary"))
        self._size = _PAGE_SIZE
        self._stroke = _PAGE_STROKE
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setGridSize(QSize(116, 78))
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setStyleSheet("QListWidget { background: transparent; border: none; }")
        self.setItemDelegate(_IconTile(self))
        for name in ICONOIR_NAMES:
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(name)
            self.addItem(item)
            self._items[name] = item

    def icon_for(self, name):
        if name in self._cache:
            self._cache.move_to_end(name)
        else:
            self._cache[name] = QIcon(get_pixmap(name, self._size, self._color, self._stroke))
            if len(self._cache) > self._LIMIT:
                self._cache.popitem(last=False)
        return self._cache[name]

    def set_style(self, size: int, stroke: float) -> None:
        self._size = int(size)
        self._stroke = float(stroke)
        self._cache.clear()
        self.viewport().update()

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self._cache.clear()
        self.viewport().update()

    def apply_filter(self, query: str, solid_filter) -> int:
        """按名称与 Regular/Solid 过滤；返回可见数量。"""
        text = str(query or "").strip().lower()
        visible = 0
        first = None
        for name, item in self._items.items():
            is_solid = name.endswith("-solid")
            ok_solid = (solid_filter is None or
                        (solid_filter is True) == is_solid)
            ok_text = not text or text in name.lower()
            show = ok_solid and ok_text
            item.setHidden(not show)
            if show:
                visible += 1
                if first is None:
                    first = item
        if self.currentItem() is None or self.currentItem().isHidden():
            self.setCurrentItem(first)
        return visible


class _IconDetail(QFrame):
    """选中图标的预览、名称与最小调用示例。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        set_property(self, "role", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(96, 96)
        self.refresh_surface()
        lay.addWidget(self.preview)

        self.name_label = QLabel("选择一个图标")
        set_font(self.name_label, "md", "semibold")
        self.name_label.setWordWrap(True)
        lay.addWidget(self.name_label)

        self.code_label = QLabel()
        self.code_label.setWordWrap(True)
        self.code_label.setProperty("role", "tertiary")
        set_font(self.code_label, "sm")
        lay.addWidget(self.code_label)

        self.copy_btn = Button("复制调用代码", size="sm")
        self.copy_btn.clicked.connect(self._copy)
        lay.addWidget(self.copy_btn)
        lay.addStretch(1)

        self._name = ""
        self._size = _PAGE_SIZE
        self._stroke = _PAGE_STROKE
        self._color = QColor(T("color.primary"))

    def refresh_surface(self):
        self.preview.setStyleSheet(
            f"background: {T('color.bg.subtle')};"
            f" border: 1px solid {T('color.border')}; border-radius: {T('radius.md')}px;")

    def set_icon(self, name: str, size: int, stroke: float,
                 color: QColor) -> None:
        self._name = name
        self._size = int(size)
        self._stroke = float(stroke)
        self._color = QColor(color)
        pm = get_pixmap(name, 64, color, stroke)
        self.preview.setPixmap(pm)
        self.name_label.setText(name)
        self.code_label.setText(
            f'get_icon("{name}", size={size}, '
            f'stroke_width={stroke:g}, color="{color.name()}")')
        self.copy_btn.setEnabled(bool(name))

    def _copy(self) -> None:
        if self._name:
            QApplication.clipboard().setText(
                f'get_icon("{self._name}", size={self._size}, '
                f'stroke_width={self._stroke:g}, '
                f'color="{self._color.name()}")')


class _IconLibraryPage(QWidget):
    """页面状态：搜索/过滤/尺寸/描边/主题。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._size = _PAGE_SIZE
        self._stroke = _PAGE_STROKE
        self._color_token = "color.primary"
        self._color = QColor(T(self._color_token))
        self._solid_filter = None
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(120)

        self.search = LineEdit(placeholder="搜索图标名称，例如 arrow、home、solid")
        self.search.setMinimumWidth(260)
        self.solid_combo = ComboBox(["全部", "Regular", "Solid"], size="sm")
        self.size_combo = ComboBox(["16", "24", "32", "48"], size="sm")
        self.size_combo.setCurrentText(str(_PAGE_SIZE))
        self.stroke_combo = ComboBox(["1.0", "1.5", "2.0"], size="sm")
        self.stroke_combo.setCurrentText(f"{_PAGE_STROKE:g}")
        self.count_label = QLabel()
        set_font(self.count_label, "sm")
        set_property(self.count_label, "role", "tertiary")
        self.palette = _ColorPalette()
        self.palette.color_changed.connect(self._on_color)

        self.grid = _IconGrid()
        self.grid.setMinimumHeight(500)
        self.grid.setSizePolicy(QSizePolicy.Policy.Expanding,
                                QSizePolicy.Policy.Expanding)
        self.detail = _IconDetail()
        self.detail.setFixedWidth(260)

        self.search.textChanged.connect(self._schedule_filter)
        self.solid_combo.currentTextChanged.connect(self._on_filter)
        self.size_combo.currentTextChanged.connect(self._on_size)
        self.stroke_combo.currentTextChanged.connect(self._on_stroke)
        self.grid.currentItemChanged.connect(self._on_current)
        ThemeManager.instance().theme_changed.connect(self._on_theme)
        self._search_timer.timeout.connect(self._apply_filter)

        body = QWidget()
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(T("layout.card.gap"))
        body_lay.addWidget(self.grid, 1)
        body_lay.addWidget(self.detail, 0)
        self._build_ui(body)

    def _build_ui(self, body) -> None:
        section = Section("全部图标", spacing=T("layout.card.gap"))
        section.layout().addWidget(
            flow_row(
                QLabel("搜索"), self.search,
                QLabel("风格"), self.solid_combo,
                QLabel("尺寸"), self.size_combo,
                QLabel("描边"), self.stroke_combo,
                QLabel("颜色"), self.palette,
                self.count_label,
                spacing=6,
            )
        )
        section.layout().addWidget(
            hint_label(
                f"Iconoir v{ICONOIR_VERSION} · {len(ICONOIR_NAMES)} 个图标 "
                f"（Regular {len(ICONOIR_REGULAR_NAMES)} / Solid "
                f"{len(ICONOIR_SOLID_NAMES)}）；点击图标查看调用代码。",
                role="secondary"))
        section.layout().addWidget(body, 1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(section)

        self._apply_filter()

    def _schedule_filter(self, _text=None) -> None:
        self._search_timer.start()

    def _on_filter(self, text: str) -> None:
        self._solid_filter = {"Regular": False, "Solid": True}.get(text)
        self._apply_filter()

    def _on_size(self, text: str) -> None:
        try:
            self._size = int(text)
        except ValueError:
            return
        self._update_style()

    def _on_stroke(self, text: str) -> None:
        try:
            self._stroke = float(text)
        except ValueError:
            return
        self._update_style()

    def _update_style(self):
        self.grid.set_style(self._size, self._stroke)
        self._on_current(self.grid.currentItem())

    def _on_color(self, token: str, color: QColor) -> None:
        """只更新详情与可见图标，保留当前选择和滚动位置。"""
        self._color_token = token
        self._color = QColor(color)
        self.grid.set_color(color)
        self._on_current(self.grid.currentItem())

    def _apply_filter(self) -> None:
        visible = self.grid.apply_filter(self.search.text(),
                                         self._solid_filter)
        self.count_label.setText(f"{visible} / {len(ICONOIR_NAMES)}")

    def _on_current(self, current, _previous=None) -> None:
        if current is None:
            self.detail._name = ""
            self.detail.preview.clear()
            self.detail.name_label.setText("没有匹配的图标")
            self.detail.code_label.clear()
            self.detail.copy_btn.setEnabled(False)
            return
        name = current.data(Qt.ItemDataRole.UserRole)
        self.detail.set_icon(name, self._size, self._stroke, self._color)

    def _on_theme(self, _mode) -> None:
        """按当前选中的语义色更新预览。"""
        self.palette.refresh()
        self.detail.refresh_surface()
        self._on_color(self._color_token, QColor(T(self._color_token)))


def create_page() -> QWidget:
    """创建 Icon Library 演示页。"""
    return make_page(
        "图标库",
        "完整浏览 Iconoir v7.12.1：搜索、Regular/Solid 过滤、尺寸/描边/颜色"
        "实时预览，并直接查看 get_icon 调用参数。",
        [_IconLibraryPage()],
    )
