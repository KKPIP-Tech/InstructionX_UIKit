# -*- coding: utf-8 -*-
"""CodeEditor 主控件（CE_SPEC §2）。

架构：``CodeEditor(QWidget)`` 组合

- ``Gutter``：行号槽（行号 / 断点 / 折叠箭头 / 诊断着色条）；
- ``_TextArea(QPlainTextEdit)``：文本区，自绘缩进参考线与行尾空白叠加层；
  括号层级着色走 ``RegionManager`` 的 ExtraSelections 前景色层（不重绘字形，
  避免抗锯齿重影）；等宽字体，tab_size 按字体度量换算；
- ``MiniMap``：小地图；
- ``FindReplaceBar`` / ``CompletionPopup`` / ``HoverBubble``：浮层。

原生主光标与附加选区共用 QTextDocument 的 UTF-16 偏移，批量输入按一次
编辑块提交。附加插入点由文本区叠加绘制。
"""

from array import array
from bisect import bisect_left, bisect_right
import inspect
import operator
import re

from PySide6.QtCore import QPoint, QPointF, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontInfo,
    QFontMetrics,
    QInputMethodEvent,
    QKeySequence,
    QPainter,
    QPen,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QPlainTextEdit,
    QWidget,
)

from ..i18n import localized_default, tr
from .._screen import window_screen
from .._theme_refresh import defer_update
from ..theme import T, ThemeManager
from ..tokens import MONO_FAMILY
from ._document_load import DocumentLoader, FoldBuilder, PreparedDocument
from .completion import completion_provider_for
from .gutter import Gutter
from .highlight import _engine_factory
from .minimap import MiniMap
from .panels import CompletionPopup, FindReplaceBar, HoverBubble
from .providers import _language_events, _registered
from .regions import RegionManager

__all__ = ["CodeEditor"]

_BRACKETS_OPEN = "([{"
_BRACKETS_CLOSE = ")]}"
_BRACKETS = frozenset(_BRACKETS_OPEN + _BRACKETS_CLOSE)
_BRACKET_RE = re.compile("[" + re.escape(_BRACKETS_OPEN + _BRACKETS_CLOSE) + "]")
_BRACKET_PAIR = {")": "(", "]": "[", "}": "{"}
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NON_BMP = re.compile(r"[\U00010000-\U0010ffff]")


def _qt_ranges(text, ranges):
    """把按文档顺序排列的 Python 字符范围转换为 QTextCursor 的 UTF-16 偏移。"""
    if not ranges or not _NON_BMP.search(text):
        return ranges
    result = []
    previous = extra = 0
    for start, stop in ranges:
        extra += len(_NON_BMP.findall(text, previous, start))
        first = start + extra
        extra += len(_NON_BMP.findall(text, start, stop))
        result.append((first, stop + extra))
        previous = stop
    return result


def _python_position(text, position):
    """从 Qt 光标位置换算 Python 字符下标，兼容补充平面的字符。"""
    for match in _NON_BMP.finditer(text, 0, position):
        if match.start() >= position:
            break
        position -= 1
    return position

#: 当前文档标识符补全上限；避免大文件把候选列表撑爆。
_COMPLETION_SYMBOL_LIMIT = 160
_CURSOR_LIMIT = 4096
_SEARCH_WINDOW = 512

#: 快捷键动作默认值（action -> QKeySequence 字符串）。
#: 该表同时是合法 action 名的唯一权威来源，``set_shortcut`` 依其校验。
_DEFAULT_SHORTCUTS = {
    "find": "Ctrl+F",
    "replace": "Ctrl+H",
    "goto_line": "Ctrl+G",
    "select_next_occurrence": "Ctrl+D",
    "trigger_completion": "Ctrl+Space",
    "redo": "Ctrl+Y",
}


def _mono_font(families, px: int) -> QFont:
    f = QFont()
    f.setFamilies(families)
    f.setStyleHint(QFont.TypeWriter)
    f.setFixedPitch(True)
    f.setPixelSize(px)
    return f


class _TextArea(QPlainTextEdit):
    """文本区：负责叠加绘制（缩进线 / 行尾空白）与按键路由。

    括号层级着色不在这里重绘字形，而是由 CodeEditor 写入 ExtraSelections
    前景色层——重绘括号会与原字形叠加产生重影。
    """

    def __init__(self, editor: "CodeEditor", parent=None):
        super().__init__(parent or editor)
        self._editor = editor
        self.setMouseTracking(True)
        self.setAutoFillBackground(False)
        self.setStyleSheet("background: transparent;")
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self._hover_pos = QPoint(-1, -1)
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(300)
        self._hover_timer.timeout.connect(self._fire_hover)

    # ------------------------------------------------------------------
    # 叠加绘制
    # ------------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 - Qt 命名
        super().paintEvent(event)
        ed = self._editor
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing, True)
        try:
            if ed._indent_guides:
                self._paint_indent_guides(p)
            if ed._whitespace_visible:
                self._paint_trailing_whitespace(p)
            if ed._paint_hook is not None:
                ed._paint_hook(p, self)
            if ed._multi:
                self._paint_extra_carets(p)
        finally:
            p.end()

    def _paint_extra_carets(self, painter) -> None:
        """绘制额外插入点，主光标仍使用平台原生闪烁与输入法。"""
        bounds = self.viewport().rect()
        cursor = QTextCursor(self.document())
        color = QColor(T("color.focus"))
        for start, end in self._editor._multi[:-1]:
            if start != end:
                continue
            cursor.setPosition(end)
            if cursor.block().isVisible():
                rect = self.cursorRect(cursor)
                if bounds.intersects(rect):
                    painter.fillRect(rect, color)

    def _visible_blocks(self):
        block = self.firstVisibleBlock()
        offset = self.contentOffset()
        vh = self.viewport().height()
        while block.isValid():
            geo = self.blockBoundingGeometry(block).translated(offset)
            if geo.top() > vh:
                break
            if block.isVisible() and geo.top() + geo.height() >= 0:
                yield block, geo.top(), geo.height()
            block = block.next()

    def _paint_indent_guides(self, p: QPainter) -> None:
        fm = QFontMetrics(self._editor.editor_font())
        tab_w = self._editor._tab_size * fm.horizontalAdvance(" ")
        x0 = self.contentOffset().x() + self.document().documentMargin()
        level_colors = [
            QColor(T("color.border")),
            QColor(T("color.border.strong")),
            QColor(T("color.text.disabled")),
        ]
        for block, top, height in self._visible_blocks():
            text = block.text()
            stripped = text.lstrip(" \t")
            if not stripped:
                continue
            ws = text[: len(text) - len(stripped)]
            cols = sum(
                self._editor._tab_size if ch == "\t" else 1 for ch in ws
            )
            levels = cols // self._editor._tab_size
            for lvl in range(1, levels + 1):
                pen = QPen(level_colors[(lvl - 1) % len(level_colors)])
                pen.setStyle(Qt.DashLine)
                p.setPen(pen)
                x = x0 + lvl * tab_w
                p.drawLine(int(x), int(top), int(x), int(top + height))

    def _paint_trailing_whitespace(self, p: QPainter) -> None:
        """只绘制行尾的连续空格 / 制表符（而非整篇空白）。"""
        color = QColor(T("color.text.tertiary"))
        x0 = self.contentOffset().x()
        for block, top, height in self._visible_blocks():
            text = block.text()
            stripped = text.rstrip(" \t")
            if len(stripped) == len(text):
                continue
            layout = block.layout()
            p.setPen(QPen(color, 1))
            for col in range(len(stripped), len(text)):
                line = layout.lineForTextPosition(col)
                if not line.isValid():
                    continue
                x = x0 + line.cursorToX(col)[0]
                baseline = top + line.y() + line.ascent()
                if text[col] == "\t":
                    # 制表符用一个小右箭头表示
                    p.drawLine(QPointF(x + 1, baseline - 2),
                               QPointF(x + 7, baseline - 2))
                    p.drawLine(QPointF(x + 4, baseline - 5),
                               QPointF(x + 7, baseline - 2))
                    p.drawLine(QPointF(x + 4, baseline + 1),
                               QPointF(x + 7, baseline - 2))
                else:
                    p.drawPoint(QPointF(x + 2, baseline - 2))

    # ------------------------------------------------------------------
    # 按键路由
    # ------------------------------------------------------------------
    def keyPressEvent(self, event):  # noqa: N802 - Qt 命名
        ed = self._editor
        key = event.key()
        # 补全弹窗优先（延迟创建：None 表示从未弹过，直接跳过）
        if ed._completion is not None and ed._completion.isVisible() \
                and ed._completion.handle_key(key):
            return
        # 点击文本区/移动光标时补全已过期，先收起；真实鼠标点击由
        # _TextArea.mousePressEvent 处理，这里覆盖 Home/End/方向键等。
        if key in (Qt.Key_Home, Qt.Key_End, Qt.Key_Left, Qt.Key_Right,
                   Qt.Key_PageUp, Qt.Key_PageDown):
            if ed._completion is not None:
                ed._completion.hide()
        # Esc：退出多选 / 关闭查找栏
        if key == Qt.Key_Escape:
            if ed._multi:
                ed._clear_multi()
                return
            if not ed._find_bar.isHidden():
                ed.close_find_bar()
                return
            super().keyPressEvent(event)
            return
        if self.isReadOnly():
            super().keyPressEvent(event)
            return
        # 多选区批量编辑
        if ed._multi:
            if key in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta):
                return
            if event.matches(QKeySequence.StandardKey.Copy):
                ed._copy_multi()
                return
            if event.matches(QKeySequence.StandardKey.Cut):
                if ed._copy_multi():
                    ed._apply_multi_edit()
                return
            if event.matches(QKeySequence.StandardKey.Paste):
                self.paste()
                return
            if key == Qt.Key_Tab:
                ed._apply_multi_edit(text=" " * ed._tab_size)
                return
            if key in (Qt.Key_Enter, Qt.Key_Return):
                ed._apply_multi_edit(text="\n")
                return
            if key == Qt.Key_Backspace:
                ed._apply_multi_edit(backspace=True)
                return
            if key == Qt.Key_Delete:
                ed._apply_multi_edit(delete=True)
                return
            text = event.text()
            if text and text.isprintable() and not event.modifiers() & (
                Qt.ControlModifier | Qt.MetaModifier
            ):
                ed._apply_multi_edit(text=text)
                return
            ed._clear_multi()
        if key in (Qt.Key_Tab, Qt.Key_Backtab):
            ed._indent_selection(dedent=key == Qt.Key_Backtab)
            return
        super().keyPressEvent(event)
        # 补全触发：默认输入即补全；手动模式（auto=False）下，如果弹窗
        # 已经由 Ctrl+Space 打开，继续输入也刷新过滤，而不是直接收起。
        text = event.text()
        is_word = key == Qt.Key_Backspace or (
            len(text) == 1 and (text.isalnum() or text == "_")
        )
        has_ctrl_alt = bool(event.modifiers() & (Qt.ControlModifier
                                                  | Qt.AltModifier))
        popup_visible = (ed._completion is not None
                         and ed._completion.isVisible())
        if is_word and not has_ctrl_alt:
            if ed.completion_auto_trigger() \
                    and ed._active_completion_provider():
                ed._trigger_completion()
            elif popup_visible:
                ed._trigger_completion()
        elif popup_visible:
            ed._completion.hide()

    def focusOutEvent(self, event):  # noqa: N802 - Qt 命名
        if self._editor._completion is not None:
            self._editor._completion.hide()
        super().focusOutEvent(event)

    def insertFromMimeData(self, source):  # noqa: N802
        if self._editor._multi and not self.isReadOnly() and source.hasText():
            if source.text():
                self._editor._apply_multi_edit(text=source.text())
            return
        super().insertFromMimeData(source)

    def inputMethodEvent(self, event):  # noqa: N802
        ed = self._editor
        if not self.isReadOnly() and (event.preeditString() or event.commitString()):
            ed.cancel_load()
        if not ed._multi or self.isReadOnly():
            super().inputMethodEvent(event)
            return
        if event.replacementStart() or event.replacementLength():
            # 输入法主动替换光标附近特定范围时，交由原生控件解释其相对坐标。
            ed._clear_multi()
            super().inputMethodEvent(event)
            return
        ed._updating_multi = True
        try:
            # 预编辑只在主光标显示，保留全部原选区至输入法最终提交。
            cur = self.textCursor()
            if cur.hasSelection():
                cur.setPosition(cur.selectionStart())
                self.setTextCursor(cur)
            if event.commitString():
                super().inputMethodEvent(QInputMethodEvent())
                ed._apply_multi_edit(text=event.commitString())
            if event.preeditString() or not event.commitString():
                super().inputMethodEvent(QInputMethodEvent(event.preeditString(), event.attributes()))
            event.accept()
        finally:
            ed._updating_multi = False

    def mousePressEvent(self, event):  # noqa: N802 - Qt 命名
        # 点击文本区会移动光标，补全前缀失效，直接收起。
        if self._editor._completion is not None:
            self._editor._completion.hide()
        if event.button() == Qt.LeftButton and event.modifiers() == Qt.AltModifier:
            cursor = self.cursorForPosition(event.position().toPoint())
            self.setFocus(Qt.MouseFocusReason)
            self._editor._toggle_caret(cursor.position())
            event.accept()
            return
        self._editor._clear_multi()
        super().mousePressEvent(event)

    # ------------------------------------------------------------------
    # 悬停
    # ------------------------------------------------------------------
    def mouseMoveEvent(self, event):  # noqa: N802 - Qt 命名
        self._hover_pos = event.position().toPoint()
        self._hover_timer.start()
        # 延迟创建：None 表示从未显示过气泡，无需隐藏
        if self._editor._hover_bubble is not None:
            self._editor._hover_bubble.hide()
        super().mouseMoveEvent(event)

    def _fire_hover(self):
        self._editor._show_hover_at(self._hover_pos)

    def leaveEvent(self, event):  # noqa: N802 - Qt 命名
        self._hover_timer.stop()
        if self._editor._hover_bubble is not None:
            self._editor._hover_bubble.hide()
        super().leaveEvent(event)

    def resizeEvent(self, event):  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        # 视口尺寸变化会改变可见 block 集合，括号前景色层只覆盖可见区。
        self._editor._update_bracket_colors()
        self._editor._refresh_search_view()


# ---------------------------------------------------------------------------
# CodeEditor
# ---------------------------------------------------------------------------

class CodeEditor(QWidget):
    """VS Code 对齐的原生代码编辑器（CE_SPEC §2）。"""

    # -- 信号（CE_SPEC §2 契约） -------------------------------------------
    #: 光标位置变化 ``(line, column)``，均为 1-based
    cursor_position_changed = Signal(int, int)
    #: 选中文本变化
    selection_changed = Signal(str)
    #: 内容变化
    text_edited = Signal()
    #: 语言变化
    language_changed = Signal(str)
    #: 断点切换 ``(line, on)``
    breakpoint_toggled = Signal(int, bool)
    #: 分批载入成功、显式取消或准备失败。普通 set_text 不发送成功信号。
    load_finished = Signal()
    load_cancelled = Signal()
    load_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        # 状态
        self._language = "plain"
        self._loader = None
        self._loaded_document = None
        self._engine = None
        self._current_factory = None
        self._tab_size = 4
        self._line_number_mode = "on"
        self._indent_guides = True
        self._bracket_colorization = True
        self._whitespace_visible = False
        self._breakpoints = set()
        self._fold_points = {}     # 起始行(1-based) -> 结束行(1-based, 含)
        self._folded = set()
        self._multi = None         # [(start, end)] 多选区
        self._updating_multi = False
        self._reset_search()
        #: 括号层级着色的每块起始深度缓存（None 表示需重建）
        self._bracket_depth_cache = None
        self._unindented_plain_text = False
        self._last_selection = None
        self._completion_provider = None       # 全局 fallback provider
        self._completion_providers = {}        # language -> provider
        self._completion_enabled = True
        self._completion_language_enabled = {}  # language -> bool
        self._hover_provider = None
        self._completion_prefix = ""
        self._completion_start = 0
        # VS Code 默认输入即补全；仍可通过 set_completion_auto_trigger(False)
        # 关闭，只用 Ctrl+Space 手动触发。
        self._completion_auto_trigger = True
        self._completion_language_auto = {}     # language -> bool
        self._completion_document_symbols = True
        self._completion_language_symbols = {}  # language -> bool
        self._completion_symbols_cache = None
        self._completion_symbols_timer = None
        self._line_label_provider = None
        self._line_marker_provider = None
        self._dual_line_label_provider = None
        self._paint_hook = None
        self._shortcuts_enabled = True
        self._shortcuts = dict(_DEFAULT_SHORTCUTS)
        self._shortcut_objs = []

        # 子控件
        self._text = _TextArea(self)
        self._text.setObjectName("CodeEditorTextArea")
        self._gutter = Gutter(self)
        self._minimap = MiniMap(self)
        self._regions = RegionManager(self._text)
        # 可见区域变化时更新括号前景色层（只处理可见 block，滚动开销很小）
        self._text.verticalScrollBar().valueChanged.connect(
            self._update_bracket_colors)
        self._find_bar = FindReplaceBar(self, parent=self)
        self._find_bar.hide()
        # 补全弹窗与悬停气泡**延迟创建**（见 _ensure_completion/
        # _ensure_hover_bubble）。
        # 它们带 ``Qt.ToolTip`` 标志，即使有父级也会各自占一个原生窗口：一行
        # 编辑器 3 个、代码编辑器演示页 10 个。这些窗口在**顶层窗口已可见**时被
        # 创建，Windows 上会被窗口系统闪现一帧——用户看到的就是「突然闪出一个
        # 小面板又关掉」（多屏下尤其明显）。改为首次真正需要时才建，构造期不再
        # 产生任何窗口级控件。
        self._completion = None
        self._hover_bubble = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._gutter)
        lay.addWidget(self._text, 1)
        lay.addWidget(self._minimap)

        # 默认等宽字体
        families = [f.strip().strip('"') for f in MONO_FAMILY.split(",")]
        families = [f for f in families if f != "monospace"] or ["monospace"]
        self._font_families = families
        self._font_size = 13
        self._apply_font()
        self._refresh_text_style()

        # 信号连接
        _language_events().changed.connect(self._on_language_service_changed)
        self._on_language_service_changed(self._language)
        self._text.cursorPositionChanged.connect(self._on_cursor_moved)
        self._text.selectionChanged.connect(self._on_selection_changed)
        self._connect_document()
        self._text.verticalScrollBar().valueChanged.connect(
            lambda _v: (self._gutter.update(), self._minimap.update()))
        self._text.horizontalScrollBar().valueChanged.connect(
            lambda _v: self._gutter.update())
        self._gutter.breakpoint_clicked.connect(self.toggle_breakpoint)
        self._gutter.fold_clicked.connect(self._toggle_fold_at)
        self._text.verticalScrollBar().valueChanged.connect(self._refresh_search_view)
        self._text.horizontalScrollBar().valueChanged.connect(self._refresh_search_view)
        self._find_bar.close_requested.connect(self.close_find_bar)
        ThemeManager.instance().theme_changed.connect(self._on_theme_changed)

        # 折叠重算去抖
        self._fold_timer = QTimer(self)
        self._fold_timer.setSingleShot(True)
        self._fold_timer.setInterval(200)
        self._fold_timer.timeout.connect(self._recompute_folds)

        # 编辑时搜索命中去抖刷新（查找栏可见时）
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self.find_update)

        # 括号层级着色（ExtraSelections 前景色，避免重绘字形产生重影）
        self._bracket_timer = QTimer(self)
        self._bracket_timer.setSingleShot(True)
        self._bracket_timer.setInterval(120)
        self._bracket_timer.timeout.connect(self._update_bracket_colors)

        # 当前文档标识符（Pylance 风格 symbol 补全）缓存；编辑时去抖刷新。
        self._completion_symbols_timer = QTimer(self)
        self._completion_symbols_timer.setSingleShot(True)
        self._completion_symbols_timer.setInterval(150)
        self._completion_symbols_timer.timeout.connect(
            self._refresh_completion_symbols)

        # 快捷键（统一由 _shortcuts 映射驱动，见 set_shortcut）
        self._install_shortcuts()

        self._gutter.refresh()
        self._on_cursor_moved()

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _shortcut_actions(self) -> dict:
        """action -> 槽函数（每次安装时重建，保证绑定当前实例方法）。"""
        return {
            "find": lambda: self.open_find_bar(False),
            "replace": lambda: self.open_find_bar(True),
            "goto_line": self._goto_line_dialog,
            "select_next_occurrence": self.select_next_occurrence,
            "trigger_completion": self._trigger_completion,
            "redo": self._text.redo,
        }

    def _install_shortcuts(self) -> None:
        """按 ``_shortcuts`` 映射重装全部 QShortcut（改动即时生效）。"""
        for sc in self._shortcut_objs:
            sc.setEnabled(False)
            sc.deleteLater()
        self._shortcut_objs = []
        if not self._shortcuts_enabled:
            return
        actions = self._shortcut_actions()
        for action, key in self._shortcuts.items():
            if not key:  # 空串 = 禁用该动作
                continue
            slot = actions.get(action)
            if slot is None:
                continue
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)
            self._shortcut_objs.append(sc)

    # ------------------------------------------------------------------
    # 快捷键管理
    # ------------------------------------------------------------------
    def set_shortcuts_enabled(self, on: bool) -> None:
        """启用 / 禁用全部自定义快捷键（默认 True，保持现状兼容）。

        关闭后编辑器不安装任何自定义快捷键（查找 / 替换 / 跳行 /
        多选 / 补全 / 重做）；Qt 原生文本编辑键（Ctrl+Z 撤销、
        Ctrl+C/V/X 等）不受影响。
        """
        self._shortcuts_enabled = bool(on)
        self._install_shortcuts()

    def shortcuts_enabled(self) -> bool:
        """自定义快捷键是否启用。"""
        return self._shortcuts_enabled

    def set_shortcut(self, action: str, key_sequence: str) -> None:
        """设置某动作的快捷键并即时生效（重装快捷键）。

        合法 ``action`` 与默认值::

            find                  Ctrl+F      打开查找栏
            replace               Ctrl+H      打开替换栏
            goto_line             Ctrl+G      跳行对话框
            select_next_occurrence Ctrl+D     选中词下一个匹配（多选）
            trigger_completion    Ctrl+Space  手动触发补全
            redo                  Ctrl+Y      重做

        ``key_sequence`` 为 ``QKeySequence`` 字符串（如 ``"Ctrl+J"``）；
        传空串表示禁用该动作。未知 ``action`` 抛 ``ValueError``。
        """
        if action not in _DEFAULT_SHORTCUTS:
            raise ValueError(
                f"未知快捷键动作: {action!r}（合法值: "
                f"{', '.join(sorted(_DEFAULT_SHORTCUTS))}）")
        self._shortcuts[action] = str(key_sequence or "")
        self._install_shortcuts()

    def shortcut(self, action: str) -> str:
        """返回某动作当前快捷键字符串（禁用为空串）。"""
        if action not in _DEFAULT_SHORTCUTS:
            raise ValueError(
                f"未知快捷键动作: {action!r}（合法值: "
                f"{', '.join(sorted(_DEFAULT_SHORTCUTS))}）")
        return self._shortcuts[action]

    def shortcuts(self) -> dict:
        """当前全部快捷键映射的副本 ``{action: key_sequence}``。"""
        return dict(self._shortcuts)

    def editor_font(self) -> QFont:
        """当前编辑器字体（字号/字族已被 set_font_* 解析）。"""
        return _mono_font(self._font_families, self._font_size)

    def _font_css_families(self) -> str:
        # QSS 的 font-family 多值回退在 Qt 6 上不可靠：列表里的字体
        # 未安装时可能直接落到 Arial，而不是下一项。先用 QFontInfo
        # 解析出真正可用的 family，再写单值。
        resolved = QFontInfo(self.editor_font()).family()
        return f'"{resolved}"' if resolved else "monospace"

    def _apply_font(self) -> None:
        self._text.setFont(self.editor_font())
        # 全局 QSS 的 QWidget{font-size} 会覆盖 setFont（Qt 6.11 实测）；
        # 必须再用 ID 选择器的实例级 QSS 显式设置 font-family / font-size。
        self._refresh_text_style()
        self._update_tab_stop()
        self._gutter.refresh()
        self._minimap.update()
        self._update_bracket_colors()
        self._refresh_search_view()

    def _refresh_text_style(self) -> None:
        """文本区实例级 QSS：主题令牌底色 / 前景 / 字体 / 选区色。

        ID 选择器保证压过全局 ``QWidget { font-size }``；只依赖类型
        选择器时 Qt 会把用户设置的字号静默改回全局字号。
        """
        self._text.setStyleSheet(
            "#CodeEditorTextArea {"
            f"background: {T('color.bg.base')};"
            f"color: {T('color.text.primary')};"
            "border: none;"
            f"font-family: {self._font_css_families()};"
            f"font-size: {self._font_size}px;"
            "font-weight: 400;"
            f"selection-background-color: {T('color.primary')};"
            f"selection-color: {T('color.on.primary')};"
            "}"
        )

    def _update_tab_stop(self) -> None:
        fm = QFontMetrics(self.editor_font())
        self._text.setTabStopDistance(
            self._tab_size * fm.horizontalAdvance(" "))

    # ------------------------------------------------------------------
    # 内容
    # ------------------------------------------------------------------
    def set_text(self, text: str) -> None:
        """设置全部文本（按「新文档」语义重置行级状态）。"""
        self.cancel_load()
        self._begin_document_reset()
        doc = self._text.document()
        revision = doc.revision()
        self._text.setPlainText(text)
        if (doc.revision() == revision + 1 and not doc.maximumBlockCount()
                and isinstance(text, str) and "\r" not in text
                and doc.blockCount() == text.count("\n") + 1):
            self._remember_plain_structure(text)
        self._end_document_reset()

    def set_text_async(self, text: str) -> None:
        """分批准备新文档，成功前保留已有内容。用户编辑或重复请求会取消旧任务。"""
        if not isinstance(text, str):
            raise TypeError("载入内容必须为字符串")
        if self._loader is None:
            self._loader = DocumentLoader(self)
        self.cancel_load()
        self._loader.start(self._prepare_text(text))

    def is_loading(self) -> bool:
        """是否有正在准备或因隐藏而暂停的文档。"""
        return self._loader is not None and self._loader.pending()

    def cancel_load(self) -> bool:
        """取消尚未提交的分批载入，返回是否取消了请求。"""
        if self._loader is None or not self._loader.discard():
            return False
        self.load_cancelled.emit()
        return True

    def _prepare_text(self, text):
        prepared = PreparedDocument(self, self._language)
        try:
            yield from prepared.prepare(self, text)
            prepared.prepare_layout(self)
            yield
            if prepared.factory is not _engine_factory(self._language):
                raise RuntimeError("文档准备期间语言服务已改变")
            return prepared
        except (Exception, GeneratorExit):
            prepared.discard()
            raise

    def _connect_document(self):
        doc = self._text.document()
        self._document_connections = (
            doc.contentsChanged.connect(self._on_contents_changed),
            doc.contentsChange.connect(self._on_text_range_changed))

    def _commit_loaded(self, prepared):
        self._adopt_document(prepared)
        self.load_finished.emit()

    def _prepare_structure(self, prepared, text):
        """单独准备折叠和括号数据。每批只处理已写入临时文档的一段。"""
        doc = prepared.document
        if ("\r" not in text and doc.blockCount() == text.count("\n") + 1
                and self._is_plain_structure(text)):
            prepared.plain = True
            prepared.depths = [0] * doc.blockCount()
            yield
            return
        raw = doc.toRawText()
        yield
        folds = FoldBuilder()
        depth = start = 0
        while True:
            end = raw.find("\u2029", start + 32768)
            chunk = raw[start:end] if end != -1 else raw[start:]
            folds.feed(self._line_indents(chunk))
            depth = self._append_depths(chunk, prepared.depths, depth)
            yield
            if end == -1:
                break
            start = end + 1
        prepared.fold_points = folds.finish()

    def _adopt_document(self, prepared, *, loader=None):
        """一次换入已准备的文档，旧文档交由原父对象或本控件精确释放。"""
        old = self._text.document()
        doc = prepared.document
        doc.setUndoRedoEnabled(old.isUndoRedoEnabled())
        doc.setModified(False)
        self._begin_document_reset()
        for connection in self._document_connections:
            old.disconnect(connection)
        if old is self._loaded_document:
            if loader is not None:
                loader.retire(old)
            else:
                old.deleteLater()
        if self._engine is not None and self._engine.parent() is not old:
            self._engine.setDocument(None)
            self._engine.deleteLater()
        self._engine = prepared.engine
        self._current_factory = prepared.factory
        previous_language = self._language
        self._language = prepared.language
        self._unindented_plain_text = prepared.plain
        self._bracket_depth_cache = prepared.depths
        self._fold_points = prepared.fold_points
        self._loaded_document = doc
        self._text.setDocument(doc)
        prepared.release_layout()
        self._connect_document()
        self._end_document_reset(structure_ready=True)
        if self._language != previous_language:
            self.language_changed.emit(self._language)
        self.text_edited.emit()

    @staticmethod
    def _is_plain_structure(text):
        return (not text.startswith((" ", "\t", "\u00a0"))
                and not any("\n" + ch in text for ch in " \t\u00a0")
                and not any(ch in text for ch in _BRACKETS))

    def _remember_plain_structure(self, text):
        """已知其余部分无缩进、无括号时，只需检查新文本即可确定折叠与括号层级。"""
        if self._is_plain_structure(text):
            self._unindented_plain_text = True
            self._bracket_depth_cache = [0] * self._text.blockCount()

    def _replace_readonly_rows(self, rows: range, lines: list) -> None:
        """仅供只读差异视图回滚。用 Qt 块位置替换连续行，保留全文重置语义。"""
        doc = self._text.document()
        start = doc.findBlockByNumber(rows.start).position()
        last = doc.findBlockByNumber(rows.stop - 1)
        end = last.position() + last.length() - 1
        if not lines:
            # 删除完整行时连同相邻的一个段落分隔符一起删除，保留原有尾换行。
            if rows.stop < doc.blockCount():
                end += 1
            elif start:
                start -= 1
        plain = self._unindented_plain_text
        revision = doc.revision()
        expected_rows = doc.blockCount() - len(rows) + len(lines)
        self._begin_document_reset()
        undo = doc.isUndoRedoEnabled()
        try:
            doc.setUndoRedoEnabled(False)
            cursor = QTextCursor(doc)
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.KeepAnchor)
            text = "\n".join(lines)
            if text:
                cursor.insertText(text)
            else:
                cursor.removeSelectedText()
        finally:
            doc.setUndoRedoEnabled(undo)
        doc.setModified(False)
        if (plain and doc.revision() == revision + 1 and doc.blockCount() == expected_rows
                and not doc.maximumBlockCount()):
            self._remember_plain_structure(text)
        self._text.setTextCursor(QTextCursor(doc))
        self._text.verticalScrollBar().setValue(0)
        self._text.horizontalScrollBar().setValue(0)
        self._end_document_reset()

    def _begin_document_reset(self) -> None:
        # 清理全部与旧文档偏移/行号绑定的状态：断点、诊断、搜索高亮、
        # 多选、折叠。否则错误行号会残留到新文档，甚至出现「folded_lines
        # 声称已折叠、但新文本块可见」的自相矛盾状态。
        self._fold_timer.stop()
        self._search_timer.stop()
        self._bracket_timer.stop()
        self._completion_symbols_timer.stop()
        self._completion_symbols_cache = None
        if self._completion is not None:
            self._completion.hide()
        self._breakpoints.clear()
        self._multi = None
        self._reset_search()
        self._folded.clear()
        self._fold_points = {}
        self._bracket_depth_cache = None
        self._unindented_plain_text = False
        self._last_selection = None
        self._regions.clear_all()

    def _end_document_reset(self, *, structure_ready=False) -> None:
        # 文本替换会同步触发 contentsChanged，上面已停掉去抖定时器，
        # 这里显式重算一次，避免新文档等待 200ms 才建立折叠点。
        self._fold_timer.stop()
        self._search_timer.stop()
        self._bracket_timer.stop()
        if not structure_ready and not self._unindented_plain_text:
            self._recompute_folds(new_document=True)
        self._gutter.refresh()
        self._minimap.schedule_refresh()
        self._regions.set_current_line(self._text.textCursor().position())
        self._update_bracket_match()
        self._update_bracket_colors()
        self._update_selection_highlight()
        if not self._find_bar.isHidden():
            self.find_update()
        else:
            self._regions.set_word_occurrences([])

    def text(self) -> str:
        """全部文本。"""
        return self._text.toPlainText()

    def set_language(self, name: str) -> None:
        """设置语言（经 highlight 注册表创建引擎）。"""
        if name != self._language:
            self.cancel_load()
        if name == self._language and self._engine is not None:
            return
        self._apply_language_service(name)
        self._language = name
        self.language_changed.emit(name)

    def _on_language_service_changed(self, name: str) -> None:
        if name == self._language:
            self.cancel_load()
            self._apply_language_service(name)

    def _apply_language_service(self, name: str) -> None:
        """热加载时只更换受影响的引擎，保留文档、光标和编辑历史。"""
        self._text._hover_timer.stop()
        if self._completion is not None:
            self._completion.hide()
            self._completion.set_items([])
        if self._hover_bubble is not None:
            self._hover_bubble.hide()
        factory = _engine_factory(name)
        if name == self._language and factory is self._current_factory:
            return
        engine = factory(self._text.document()) if factory is not None else None
        if self._engine is not None:
            self._engine.setDocument(None)
            self._engine.deleteLater()
        self._engine = engine
        self._current_factory = factory
        self._minimap.schedule_refresh()

    def language(self) -> str:
        return self._language

    def set_font_family(self, family: str) -> None:
        """设置字族（支持逗号分隔的回退链）。"""
        self._font_families = [
            f.strip().strip('"') for f in family.split(",") if f.strip()
        ] or ["monospace"]
        self._apply_font()

    def set_font_size(self, px: int) -> None:
        """设置字号（px，范围 8-32，与 CE_SPEC / USAGE 一致）。"""
        self._font_size = max(8, min(32, int(px)))
        self._apply_font()

    # ------------------------------------------------------------------
    # 视图开关
    # ------------------------------------------------------------------
    def set_word_wrap(self, on: bool) -> None:
        self._text.setLineWrapMode(
            QPlainTextEdit.WidgetWidth if on else QPlainTextEdit.NoWrap)
        self._update_bracket_colors()
        self._refresh_search_view()

    def set_minimap_visible(self, on: bool) -> None:
        self._minimap.setVisible(bool(on))
        self._layout_overlays()
        self._update_bracket_colors()

    def minimap_visible(self) -> bool:
        # 不能用 isVisible()：父级隐藏时它恒为 False，逻辑上的「已启用」
        # 会被误报为关闭。isHidden() 只反映控件自身的显隐设置。
        return not self._minimap.isHidden()

    def set_line_numbers(self, mode: str) -> None:
        """行号模式：``"on"`` / ``"off"`` / ``"relative"``。"""
        if mode not in ("on", "off", "relative"):
            raise ValueError(f"未知行号模式: {mode!r}")
        self._line_number_mode = mode
        self._gutter.refresh()
        self._update_bracket_colors()

    def line_number_mode(self) -> str:
        return self._line_number_mode

    def set_tab_size(self, n: int) -> None:
        size = max(1, int(n))
        if size != self._tab_size:
            self.cancel_load()
        self._tab_size = size
        self._update_tab_stop()
        self._text.viewport().update()
        self._recompute_folds()

    def tab_size(self) -> int:
        return self._tab_size

    def set_readonly(self, on: bool) -> None:
        self._text.setReadOnly(bool(on))
        self._find_bar.replace_btn.setEnabled(not on)
        self._find_bar.replace_all_btn.setEnabled(not on)
        if on:
            self._completion_symbols_timer.stop()
            self._completion_symbols_cache = None
            if self._completion is not None:
                self._completion.hide()

    def set_indent_guides(self, on: bool) -> None:
        self._indent_guides = bool(on)
        self._text.viewport().update()

    def set_bracket_colorization(self, on: bool) -> None:
        self._bracket_colorization = bool(on)
        self._update_bracket_colors()
        self._text.viewport().update()

    def set_whitespace_visible(self, on: bool) -> None:
        """行尾空白可见（只标记行末连续空格 / 制表符，不是整篇空白）。"""
        self._whitespace_visible = bool(on)
        self._text.viewport().update()

    # ------------------------------------------------------------------
    # 光标与选择
    # ------------------------------------------------------------------
    def cursor_position(self) -> tuple:
        """当前光标 ``(line, column)``，均为 1-based。"""
        cur = self._text.textCursor()
        return (cur.blockNumber() + 1, cur.positionInBlock() + 1)

    def goto_line(self, line: int, column: int = 1) -> None:
        """跳转到指定行列（1-based），触发 cursor_position_changed。"""
        doc = self._text.document()
        line = max(1, min(int(line), doc.blockCount()))
        block = doc.findBlockByNumber(line - 1)
        col = max(1, min(int(column), block.length()))
        cur = self._text.textCursor()
        cur.setPosition(block.position() + col - 1)
        self._text.setTextCursor(cur)
        self._text.centerCursor()
        self._text.setFocus()

    def _update_selection_highlight(self) -> None:
        """把原生选区复制到最高优先级 ExtraSelection 层。

        diff 行底色、搜索高亮等都是 ExtraSelection，Qt 会把它们叠在
        原生选区之上；只改 QSS 的 selection-background-color 在 diff 页
        仍会被整行底色遮住。这里用独立的 selection 层保证拖选始终可见。
        """
        cur = self._text.textCursor()
        rng = ((cur.selectionStart(), cur.selectionEnd())
               if cur.hasSelection() else (0, 0))
        if rng == self._last_selection:
            return
        self._last_selection = rng
        self._regions.set_selection(*rng)

    def _on_cursor_moved(self) -> None:
        if self._multi and not self._updating_multi:
            self._clear_multi()
        line, col = self.cursor_position()
        self._regions.set_current_line(self._text.textCursor().position())
        self._update_selection_highlight()
        self._update_bracket_match()
        self.cursor_position_changed.emit(line, col)

    def _on_selection_changed(self) -> None:
        if self._multi and not self._updating_multi:
            self._clear_multi()
        cur = self._text.textCursor()
        text = cur.selectedText().replace(" ", "\n")
        self._update_selection_highlight()
        self.selection_changed.emit(text)
        self._update_word_occurrences()

    def _on_text_range_changed(self, _position, removed, added) -> None:
        if (removed or added) and self.is_loading():
            self.cancel_load()
        if self._multi and not self._updating_multi and (removed or added):
            self._clear_multi()

    def _on_contents_changed(self) -> None:
        self._unindented_plain_text = False
        self.text_edited.emit()
        self._bracket_depth_cache = None
        self._fold_timer.start()
        self._bracket_timer.start()
        if self._text.isReadOnly():
            # 差异视图等只读文档无须在载入、回滚后扫描全文。恢复编辑时按需生成。
            self._completion_symbols_cache = None
            self._completion_symbols_timer.stop()
        else:
            self._completion_symbols_timer.start()
        self._gutter.refresh()
        self._minimap.schedule_refresh()
        if not self._find_bar.isHidden() and self._find_bar.pattern():
            self._search_timer.start()

    # ------------------------------------------------------------------
    # 选中词同词高亮
    # ------------------------------------------------------------------
    def _update_word_occurrences(self) -> None:
        cur = self._text.textCursor()
        word = cur.selectedText()
        if (
            not word
            or len(word) > 128
            or any(ch.isspace() for ch in word)
        ):
            self._regions.set_word_occurrences([])
            return
        text = self.text()
        ranges = []
        for m in re.finditer(re.escape(word), text):
            ranges.append((m.start(), m.end()))
            if len(ranges) >= 5000:
                break
        self._regions.set_word_occurrences(_qt_ranges(text, ranges))

    # ------------------------------------------------------------------
    # 括号匹配
    # ------------------------------------------------------------------
    def _update_bracket_match(self) -> None:
        pos = self._text.textCursor().position()
        doc = self._text.document()
        # Qt 光标以 UTF-16 为单位，ASCII 括号只占一个单元。普通导航无需复制整篇文档。
        if (doc.characterAt(pos) not in _BRACKETS
                and (not pos or doc.characterAt(pos - 1) not in _BRACKETS)):
            self._regions.set_bracket_pair([])
            return
        text = self.text()
        if doc.characterCount() != len(text) + 1:
            pos = _python_position(text, pos)
        pair = self._find_bracket_pair(text, min(pos, len(text)))
        if pair:
            self._regions.set_bracket_pair(_qt_ranges(text, pair))
        else:
            self._regions.set_bracket_pair([])

    def _bracket_start_depths(self, raw=None) -> list:
        """每个 block 起始处的括号嵌套深度（供视口着色使用缓存）。"""
        doc = self._text.document()
        n = doc.blockCount()
        cache = self._bracket_depth_cache
        if cache is not None and len(cache) == n:
            return cache
        # 原始段落分隔符和 QTextBlock 一一对应，保留软换行所在的块。
        # 只缓存每行的深度，不持有第二份文档或 QTextBlock 列表。
        if raw is None:
            raw = doc.toRawText()
        if not any(ch in raw for ch in _BRACKETS):
            depths = [0] * n
        else:
            depths = []
            self._append_depths(raw, depths, 0)
        self._bracket_depth_cache = depths
        return depths

    @staticmethod
    def _append_depths(raw, depths, depth):
        for line in raw.split("\u2029"):
            depths.append(depth)
            for ch in _BRACKET_RE.findall(line):
                if ch in _BRACKETS_OPEN:
                    depth += 1
                elif depth:
                    depth -= 1
        return depth

    def _update_bracket_colors(self) -> None:
        """用 ExtraSelections 前景色给可见括号按嵌套深度着色。

        不用 ``paintEvent`` 重绘括号字形：重绘与原字形叠加会出现重影
        （尤其是抗锯齿边缘），而且 x 坐标一偏就会在原文旁多出一个括号。
        ExtraSelection 的 foreground 只改一次字形颜色，没有叠加问题。
        """
        if getattr(self, "_regions", None) is None:
            return
        if not self._bracket_colorization:
            self._regions.clear_layer("bracket_color")
            return
        depths = self._bracket_start_depths()
        colors = [
            QColor(T("color.primary")),
            QColor(T("color.success")),
            QColor(T("color.warning")),
        ]
        fmts = []
        for color in colors:
            fmt = QTextCharFormat()
            fmt.setForeground(color)
            fmts.append(fmt)
        items = []
        for block, _top, _height in self._text._visible_blocks():
            bn = block.blockNumber()
            depth = depths[bn] if bn < len(depths) else 0
            text = block.text()
            extra = 0
            for col, ch in enumerate(text):
                if ord(ch) > 0xffff:
                    extra += 1
                    continue
                if ch in _BRACKETS_CLOSE:
                    depth = max(0, depth - 1)
                if ch in _BRACKETS_OPEN or ch in _BRACKETS_CLOSE:
                    start = block.position() + col + extra
                    items.append((start, start + 1, fmts[depth % len(fmts)]))
                if ch in _BRACKETS_OPEN:
                    depth += 1
        self._regions.set_region_formats("bracket_color", items)

    @staticmethod
    def _find_bracket_pair(text: str, pos: int):
        """在光标前 / 后查找括号并配对其搭档，返回 ``[(a,a+1),(b,b+1)]``。"""
        idx = -1
        ch = ""
        if pos > 0 and text[pos - 1] in _BRACKETS:
            idx = pos - 1
            ch = text[idx]
        elif pos < len(text) and text[pos] in _BRACKETS:
            idx = pos
            ch = text[idx]
        if idx < 0:
            return None
        if ch in _BRACKETS_OPEN:
            target = _BRACKETS_CLOSE[_BRACKETS_OPEN.index(ch)]
            depth = 0
            for i in range(idx + 1, len(text)):
                c = text[i]
                if c == ch:
                    depth += 1
                elif c == target:
                    if depth == 0:
                        return [(idx, idx + 1), (i, i + 1)]
                    depth -= 1
        else:
            target = _BRACKET_PAIR[ch]
            depth = 0
            for i in range(idx - 1, -1, -1):
                c = text[i]
                if c == ch:
                    depth += 1
                elif c == target:
                    if depth == 0:
                        return [(i, i + 1), (idx, idx + 1)]
                    depth -= 1
        return None

    # ------------------------------------------------------------------
    # 诊断 / 断点 / 自定义层
    # ------------------------------------------------------------------
    def set_diagnostics(self, items) -> None:
        """设置诊断：``{"line","column","length","severity","message"}``。"""
        self._regions.set_diagnostics(items)
        self._gutter.update()
        self._minimap.update()

    def diagnostics(self) -> list:
        return self._regions.diagnostics()

    def diagnostic_lines(self) -> dict:
        return self._regions.diagnostic_lines()

    def toggle_breakpoint(self, line: int) -> None:
        """切换某行断点（1-based；越界行号直接忽略）。"""
        line = int(line)
        if not 1 <= line <= self._text.document().blockCount():
            return
        if line in self._breakpoints:
            self._breakpoints.discard(line)
            self.breakpoint_toggled.emit(line, False)
        else:
            self._breakpoints.add(line)
            self.breakpoint_toggled.emit(line, True)
        self._gutter.update()
        self._minimap.update()

    def breakpoints(self) -> set:
        return set(self._breakpoints)

    def set_region_highlight(self, layer: str, ranges, color: str) -> None:
        """自定义区域高亮（公共扩展点）。"""
        self._regions.set_region_highlight(layer, ranges, color)

    def region_manager(self) -> RegionManager:
        """区域高亮管理器（高级扩展入口）。"""
        return self._regions

    # ------------------------------------------------------------------
    # Provider 扩展点
    # ------------------------------------------------------------------
    def set_completion_provider(self, fn, language: str = None) -> None:
        """设置补全 provider；``language=None`` 时为全局 fallback。

        Provider 推荐签名::

            fn(prefix, line, col, language) -> list[dict]

        兼容旧的三参数 ``fn(prefix, line, col)``。未设置自定义 provider
        时使用 ``completion.py`` 的内置语言候选；传 ``None`` 清除对应
        自定义 provider。
        """
        if language is None:
            self._completion_provider = fn
        else:
            name = str(language)
            if fn is None:
                self._completion_providers.pop(name, None)
            else:
                self._completion_providers[name] = fn
        if self._completion is not None:
            self._completion.hide()

    def completion_provider(self, language: str = None):
        """当前生效的 provider（自定义优先，其次内置；无则 None）。"""
        return self._active_completion_provider(language)

    def set_completion_enabled(self, on: bool,
                               language: str = None) -> None:
        """启用/禁用补全。

        ``language=None`` 设置全局主开关并清空所有语言级覆盖；
        指定 ``language`` 时只覆盖该语言。
        """
        if language is None:
            self._completion_enabled = bool(on)
            self._completion_language_enabled.clear()
        else:
            self._completion_language_enabled[str(language)] = bool(on)
        self._hide_completion_if_disabled()

    def completion_enabled(self, language: str = None) -> bool:
        """补全是否启用；未指定语言时看当前语言。"""
        name = self._language if language is None else str(language)
        return self._completion_language_enabled.get(
            name, self._completion_enabled)

    def set_completion_auto_trigger(self, on: bool,
                                    language: str = None) -> None:
        """输入时是否自动弹补全。

        ``language=None`` 设置全局主开关并清空所有语言级覆盖；
        指定 ``language`` 时只覆盖该语言的自动触发。
        """
        if language is None:
            self._completion_auto_trigger = bool(on)
            self._completion_language_auto.clear()
        else:
            self._completion_language_auto[str(language)] = bool(on)

    def completion_auto_trigger(self, language: str = None) -> bool:
        """输入自动触发是否开启；未指定语言时看当前语言。"""
        name = self._language if language is None else str(language)
        return self._completion_language_auto.get(
            name, self._completion_auto_trigger)

    def set_completion_document_symbols(self, on: bool,
                                        language: str = None) -> None:
        """是否补全当前文档中出现的标识符（Pylance 风格 symbol）。

        ``language=None`` 设置全局主开关并清空语言级覆盖；指定语言则
        只覆盖该语言。关闭后只返回 provider/内置关键字候选。
        """
        if language is None:
            self._completion_document_symbols = bool(on)
            self._completion_language_symbols.clear()
        else:
            self._completion_language_symbols[str(language)] = bool(on)

    def completion_document_symbols(self, language: str = None) -> bool:
        """当前语言是否补全文档内标识符。"""
        name = self._language if language is None else str(language)
        return self._completion_language_symbols.get(
            name, self._completion_document_symbols)

    def _refresh_completion_symbols(self) -> None:
        """扫描当前文档标识符并写入缓存（150ms 去抖）。"""
        try:
            text = self._text.toPlainText()
        except RuntimeError:
            return
        seen = set()
        symbols = []
        comment_starts = ("#", "//", "/*", "*", "<!--", "--")
        for line in text.splitlines():
            stripped = line.lstrip()
            if stripped.startswith(comment_starts):
                continue
            for match in _WORD_RE.finditer(line):
                word = match.group(0)
                if word in seen:
                    continue
                seen.add(word)
                symbols.append(word)
                if len(symbols) >= _COMPLETION_SYMBOL_LIMIT:
                    self._completion_symbols_cache = symbols
                    return
        self._completion_symbols_cache = symbols

    def _document_completion_symbols(self):
        if not self.completion_document_symbols():
            return []
        if self._completion_symbols_cache is None:
            self._refresh_completion_symbols()
        return self._completion_symbols_cache or []

    @staticmethod
    def _merge_document_symbols(items, symbols, prefix: str, limit=60):
        """把文档标识符追加到语言候选后，去重并按前缀过滤。"""
        p = str(prefix or "").casefold()
        existing = {str(it.get("label", "")).casefold() for it in items}
        out = list(items)
        added = 0
        for word in symbols:
            key = word.casefold()
            if key == p or key in existing or not key.startswith(p):
                continue
            existing.add(key)
            out.append({
                "label": word,
                "kind": "symbol",
                "detail": localized_default(None, "completion.document"),
                "insert": word,
            })
            added += 1
            if added >= limit:
                break
        return out

    def _active_completion_provider(self, language: str = None):
        name = self._language if language is None else str(language)
        if not self.completion_enabled(name):
            return None
        provider = self._completion_providers.get(name)
        if provider is None:
            provider = self._completion_provider
        if provider is None:
            provider = completion_provider_for(name)
        return provider

    @staticmethod
    def _invoke_completion_provider(provider, prefix, line, col,
                                    language):
        """调用 provider，兼容 3 参数旧签名与 4 参数语言感知签名。"""
        try:
            params = inspect.signature(provider).parameters.values()
        except (TypeError, ValueError):
            return provider(prefix, line, col)
        positional = [
            p for p in params
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY,
                          inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL
                          for p in params)
        if has_varargs or len(positional) >= 4:
            return provider(prefix, line, col, language)
        if len(positional) >= 3:
            return provider(prefix, line, col)
        if len(positional) == 1:
            return provider(prefix)
        return []

    def _hide_completion_if_disabled(self) -> None:
        if self._completion is not None and self._completion.isVisible() \
                and self._active_completion_provider() is None:
            self._completion.hide()

    def set_hover_provider(self, fn) -> None:
        """悬停 provider：``fn(line, col) -> str | None``（富文本）。"""
        self._hover_provider = fn
        if self._hover_bubble is not None:
            self._hover_bubble.hide()

    def hover_provider(self):
        """返回实例指定的悬停回调，未指定时使用当前语言服务。"""
        if self._hover_provider is not None:
            return self._hover_provider
        provider = _registered.get(self._language)
        return provider.hover if provider is not None else None

    def set_line_label_provider(self, fn) -> None:
        """自定义行号提供者（默认 None，行为不变）。

        ``fn(display_line_1based) -> str | None``：返回该显示行的
        行号文本；返回 ``None`` 表示该行不绘制行号（如 diff 并排
        视图的占位空行）。设置后 gutter 绘制优先使用 provider，
        取代 ``"on" / "relative"`` 模式下的内置编号。
        """
        self._line_label_provider = fn
        self._gutter.refresh()

    def line_label_provider(self):
        """当前行号提供者（未设置为 None）。"""
        return self._line_label_provider

    def set_line_marker_provider(self, fn) -> None:
        """行号旁变更符号提供者（默认 None，行为不变）。

        ``fn(display_line_1based) -> str | None``：返回该行行号旁的
        标记文本（如 diff 视图的 ``"+"`` / ``"−"``）；``None`` 表示
        无标记。标记绘制在行号右侧的标记列内，``+`` 取 success 色、
        ``−``/``-`` 取 danger 色，其余取次要文本色。
        """
        self._line_marker_provider = fn
        self._gutter.refresh()

    def line_marker_provider(self):
        """当前行标记提供者（未设置为 None）。"""
        return self._line_marker_provider

    def set_dual_line_labels(self, fn) -> None:
        """双列行号提供者（默认 None，行为不变；VS Code 内联 diff 样式）。

        ``fn(display_line_1based) -> (left, right, marker) | None``：
        left / right 分别为左列（原始文件）/ 右列（修改文件）的行号
        文本（可含 ``+`` / ``−`` 后缀），``None`` 表示该列留空；
        marker 为 ``"+"`` / ``"−"`` / ``None``，决定着色（success /
        danger / 默认）。设置后 gutter 切换为双列布局并加宽，优先于
        ``set_line_label_provider``；传 ``None`` 恢复单列。
        """
        self._dual_line_label_provider = fn
        self._gutter.refresh()

    def dual_line_label_provider(self):
        """当前双列行号提供者（未设置为 None）。"""
        return self._dual_line_label_provider

    def set_paint_hook(self, fn) -> None:
        """文本区视口叠加绘制钩子（默认 None）。

        ``fn(painter, text_area)`` 在文本区 ``paintEvent`` 基础绘制
        之后调用，坐标系为 viewport；因为在同一 paint pass 内执行，
        叠加内容与文本滚动严格同步（diff 占位区斜线阴影块等用途）。
        """
        self._paint_hook = fn
        self._text.viewport().update()

    def paint_hook(self):
        """当前视口叠加绘制钩子（未设置为 None）。"""
        return self._paint_hook

    # ------------------------------------------------------------------
    # 查找替换
    # ------------------------------------------------------------------
    def open_find_bar(self, replace: bool = False) -> None:
        """打开查找替换浮条（顶部右侧）。"""
        self._clear_multi()
        self._search_timer.stop()
        cur = self._text.textCursor()
        seed = ""
        if cur.hasSelection():
            sel = cur.selectedText()
            if "\n" not in sel and " " not in sel and len(sel) <= 200:
                seed = sel
        self._find_bar.open(replace, seed)
        self._layout_overlays()

    def close_find_bar(self) -> None:
        """关闭查找替换浮条并清除搜索高亮。"""
        self._search_timer.stop()
        self._find_bar.hide()
        self._reset_search()
        self._regions.set_search_matches([], None)
        self._minimap.update()
        self._text.setFocus()

    def _compile_search(self):
        """按浮条选项编译搜索正则；失败返回 None。"""
        pattern = self._find_bar.pattern()
        if not pattern:
            return None
        opts = self._find_bar.options()
        flags = 0 if opts["case"] else re.IGNORECASE
        pat = pattern if opts["regex"] else re.escape(pattern)
        if opts["word"]:
            pat = r"\b(?:" + pat + r")\b"
        try:
            return re.compile(pat, flags)
        except re.error:
            return None

    def _reset_search(self) -> None:
        # 完整索引只保存紧凑的 Qt UTF-16 坐标与行号。控件和光标仅用于显示层。
        self._search_starts = array("I")
        self._search_ends = array("I")
        self._search_lines = array("I")
        self._search_matches = []
        self._search_index = -1
        self._search_revision = None
        self._search_ascii = True

    def find_update(self) -> None:
        """按浮条输入索引全文的非空命中，并为视口重新生成高亮。"""
        self._search_timer.stop()
        self._reset_search()
        rx = self._compile_search()
        if rx is not None:
            doc = self._text.document()
            self._search_revision = doc.revision()
            text = self.text()
            self._search_ascii = text.isascii()
            wide = not self._search_ascii and _NON_BMP.search(text) is not None
            previous = extra = next_block = 0
            for match in rx.finditer(text):
                start, end = match.span()
                if start == end:
                    continue
                if wide:
                    extra += len(_NON_BMP.findall(text, previous, start))
                    left = start + extra
                    extra += len(_NON_BMP.findall(text, start, end))
                    previous = end
                else:
                    left = start
                self._search_starts.append(left)
                self._search_ends.append(end + extra)
                if left >= next_block:
                    block = doc.findBlock(left)
                    self._search_lines.append(block.blockNumber() + 1)
                    next_block = block.position() + block.length()
        total = len(self._search_starts)
        if total:
            pos = self._text.textCursor().position()
            self._search_index = bisect_left(self._search_starts, pos) % total
        self._show_search_matches()
        self._find_bar.set_count(self._search_index + 1, total)
        self._minimap.update()

    def _ensure_search_current(self) -> None:
        if self._search_timer.isActive() or (
            self._search_revision is not None and
            self._search_revision != self._text.document().revision()
        ):
            self.find_update()

    def _match_at(self, i):
        return self._search_starts[i], self._search_ends[i]

    def _refresh_search_view(self) -> None:
        if (len(self._search_starts) > _SEARCH_WINDOW and
                self._search_revision == self._text.document().revision()):
            self._show_search_matches()

    def _search_slices(self, block, top, lo, hi):
        """限制特别长的段落。Qt 的最后一块含文末留白，不能拿块底去命中测试。"""
        layout = block.layout()
        if hi - lo <= _SEARCH_WINDOW or not layout.lineCount():
            yield lo, hi
            return
        area = self._text
        origin = block.position()
        starts, ends = self._search_starts, self._search_ends
        if layout.lineCount() > 1:
            # 自动折行后从首末可见排版行取完整逻辑区间，包含双向文本与跨行命中。
            lines = range(layout.lineCount())
            first = bisect_right(lines, -top, key=lambda i: layout.lineAt(i).y()) - 1
            last = bisect_left(lines, area.viewport().height() - top, key=lambda i: layout.lineAt(i).y())
            start = layout.lineAt(max(0, first)).textStart()
            stop = layout.lineAt(last).textStart() if last < len(lines) else block.length()
            lo = bisect_left(ends, origin + start, lo, hi)
            hi = bisect_right(starts, origin + stop, lo, hi)
            yield lo, hi
            return

        line = layout.lineAt(0)
        x = -area.contentOffset().x()
        left = line.xToCursor(x)
        right = line.xToCursor(x + area.viewport().width())
        if self._search_ascii:
            yield (bisect_left(ends, origin + min(left, right), lo, hi),
                   bisect_right(starts, origin + max(left, right), lo, hi))
            return
        # 混排时视觉上的左右端点不一定是逻辑位置的最小值和最大值。
        # 沿排版顺序收集可见光标，跳过处可能相隔数万字符，不能直接取外包区间。
        positions = {left, right}
        pos = left
        while pos != right:
            pos = layout.rightCursorPosition(pos)
            if pos in positions:
                break
            positions.add(pos)
        # 方向切换点可共用一个视觉插入位，两侧各保留一个字符。
        first = last = None
        for pos in sorted(positions):
            if last is not None and pos > last + 1:
                yield (bisect_left(ends, origin + first - 1, lo, hi),
                       bisect_right(starts, origin + last + 1, lo, hi))
                first = None
            if first is None:
                first = pos
            last = pos
        yield (bisect_left(ends, origin + first - 1, lo, hi),
               bisect_right(starts, origin + last + 1, lo, hi))

    def _show_search_matches(self) -> None:
        starts, ends = self._search_starts, self._search_ends
        if len(starts) <= _SEARCH_WINDOW:
            ranges = list(zip(starts, ends))
        else:
            # 只将可见行交给 Qt。特别长的单行按水平滚动位置再次定位。
            ranges = []
            area = self._text
            for block, top, _height in area._visible_blocks():
                lo = bisect_right(ends, block.position())
                hi = bisect_left(starts, block.position() + block.length())
                for begin, end in self._search_slices(block, top, lo, hi):
                    for i in range(begin, end):
                        left, right = self._match_at(i)
                        if ranges and left <= ranges[-1][1]:
                            # 仅合并高亮底色，保留独立的定位、替换和当前项。
                            ranges[-1] = (ranges[-1][0], right)
                        else:
                            ranges.append((left, right))
        self._search_matches = ranges
        current = self._match_at(self._search_index) if self._search_index >= 0 else None
        self._regions.set_search_matches(ranges, current)

    def _goto_match(self, idx: int) -> None:
        count = len(self._search_starts)
        if not count:
            return
        self._search_index = idx % count
        a, b = self._match_at(self._search_index)
        cur = self._text.textCursor()
        cur.setPosition(a)
        cur.setPosition(b, QTextCursor.KeepAnchor)
        self._text.setTextCursor(cur)
        self._text.centerCursor()
        self._show_search_matches()
        self._find_bar.set_count(self._search_index + 1, count)
        self._minimap.update()

    def find_next(self) -> None:
        """跳到下一个命中（回绕）。"""
        self._ensure_search_current()
        self._goto_match(self._search_index + 1)

    def find_prev(self) -> None:
        """跳到上一个命中（回绕）。"""
        self._ensure_search_current()
        self._goto_match(self._search_index - 1)

    def replace_current(self) -> None:
        """替换当前命中并重新搜索。"""
        if self._text.isReadOnly():
            return
        self._ensure_search_current()
        if self._search_index < 0:
            return
        a, b = self._match_at(self._search_index)
        cur = self._text.textCursor()
        cur.setPosition(a)
        cur.setPosition(b, QTextCursor.KeepAnchor)
        cur.insertText(self._find_bar.replacement())
        self.find_update()

    def replace_all(self) -> None:
        """按匹配时的文档从后向前替换所有非空命中，整次操作可一次撤销。"""
        if self._text.isReadOnly():
            return
        self._ensure_search_current()
        starts, ends = self._search_starts, self._search_ends
        if not starts:
            return
        repl = self._find_bar.replacement()
        # 大量旧光标会随每次修改逐一移动，先释放高亮，提交后按新文档重建。
        self._regions.set_word_occurrences([])
        self._regions.set_search_matches([], None)
        cur = QTextCursor(self._text.document())
        cur.beginEditBlock()
        try:
            i = len(starts)
            while i:
                last = i - 1
                first = last
                while first and ends[first-1] == starts[first]:
                    first -= 1
                cur.setPosition(starts[first])
                cur.setPosition(ends[last], QTextCursor.KeepAnchor)
                cur.insertText(repl * (i - first))
                i = first
        finally:
            cur.endEditBlock()
        self.find_update()

    def search_match_lines(self) -> list:
        """搜索命中起始行（1-based，去重且有序）。"""
        self._ensure_search_current()
        return list(self._search_lines)

    def _visible_search_lines(self, first: int, last: int):
        lines = self._search_lines
        return lines[bisect_left(lines, first):bisect_right(lines, last)]

    def find_count(self) -> tuple:
        """``(当前序号 0-based, 总数)``，无匹配时 ``(-1, 0)``。"""
        self._ensure_search_current()
        return (self._search_index, len(self._search_starts))

    # ------------------------------------------------------------------
    # 补全
    # ------------------------------------------------------------------
    def _current_prefix(self) -> tuple:
        """光标前单词前缀与起点偏移：``(prefix, start_pos)``。"""
        cur = self._text.textCursor()
        if cur.hasSelection():
            selected = cur.selectedText()
            if selected and _WORD_RE.fullmatch(selected):
                return selected, cur.selectionStart()
            return "", cur.position()
        pos = cur.position()
        text = self._text.document().findBlock(pos).text()
        col = _python_position(text, cur.positionInBlock())
        m = None
        for m in _WORD_RE.finditer(text, 0, col):
            if m.end() == col:
                break
        else:
            m = None
        if m is None:
            return ("", pos)
        return (m.group(0), pos - len(m.group(0)))

    def _trigger_completion(self) -> None:
        """触发补全（输入触发或 Ctrl+Space）。"""
        if self._text.isReadOnly() or self._multi:
            return
        provider = self._active_completion_provider()
        if provider is None:
            if self._completion is not None:
                self._completion.hide()
            return
        prefix, start = self._current_prefix()
        self._completion_prefix = prefix
        self._completion_start = start
        line, col = self.cursor_position()
        language = self._language
        try:
            items = self._invoke_completion_provider(
                provider, prefix, line, col, language) or []
        except Exception:
            items = []
        # Pylance 风格：语言关键字之后追加当前文档里出现过的标识符。
        items = self._merge_document_symbols(
            items, self._document_completion_symbols(), prefix)
        if not items:
            if self._completion is not None:
                self._completion.hide()
            return
        popup = self._ensure_completion()
        popup.set_items(items)
        rect = self._text.cursorRect()
        pos = self._text.viewport().mapToGlobal(rect.bottomLeft())
        # 贴边/贴底时夹到可用屏幕内；否则底部行的候选会被屏幕裁掉。
        screen = QGuiApplication.screenAt(pos) or window_screen(self._text)
        if screen is not None:
            avail = screen.availableGeometry()
            w, h = popup.width(), popup.height()
            x = max(avail.left(), min(pos.x(), avail.right() - w + 1))
            y = pos.y()
            if y + h > avail.bottom():
                y = pos.y() - rect.height() - h
            y = max(avail.top(), y)
            pos = QPoint(x, y)
        popup.popup_at(pos)

    def _apply_completion(self, insert_text: str) -> None:
        """确认补全：用弹出时捕获的前缀/起点替换为插入文本。

        不在确认时重新计算前缀：弹窗显示期间鼠标点击/Home/End 等
        可能移动光标，重算会把文本插到错误位置。
        """
        if self._text.isReadOnly():
            return
        start = self._completion_start
        prefix = self._completion_prefix
        doc = self._text.document()
        if start < 0 or start + len(prefix) > doc.characterCount() - 1:
            prefix, start = self._current_prefix()
        cur = self._text.textCursor()
        cur.setPosition(start)
        cur.setPosition(start + len(prefix), QTextCursor.KeepAnchor)
        cur.insertText(insert_text)
        self._text.setTextCursor(cur)
        if self._completion is not None:
            self._completion.hide()

    # ------------------------------------------------------------------
    # 悬停
    # ------------------------------------------------------------------
    def _show_hover_at(self, pos: QPoint) -> None:
        """在文本区坐标 ``pos`` 处请求悬停气泡（provider 驱动）。"""
        provider = self.hover_provider()
        if provider is None:
            return
        cur = self._text.cursorForPosition(pos)
        line = cur.blockNumber() + 1
        col = cur.positionInBlock() + 1
        try:
            html = provider(line, col)
        except Exception:
            html = None
        if not html:
            return
        global_pos = self._text.viewport().mapToGlobal(
            QPoint(pos.x() + 12, pos.y() + 18))
        self._ensure_hover_bubble().show_at(global_pos, html)

    # ------------------------------------------------------------------
    # 折叠（基于缩进）
    # ------------------------------------------------------------------
    def _line_indents(self, raw=None) -> list:
        """按 Qt 文本块统计缩进列数，空行记为 None，软换行不另计一行。"""
        if raw is None:
            raw = self._text.document().toRawText()
        raw = raw.replace("\u00a0", " ")
        indents = []
        for line in raw.split("\u2029"):
            if not line:
                indents.append(None)
            elif line[0] not in " \t":
                indents.append(0)
            else:
                content = line.lstrip(" \t")
                width = len(line) - len(content)
                tabs = line.count("\t", 0, width)
                indents.append(width + (self._tab_size - 1) * tabs if content else None)
        return indents

    def _recompute_folds(self, *, new_document=False) -> None:
        """单次扫描生成折叠区间，段尾不纳入连续空行。"""
        doc = self._text.document()
        # 原地编辑可能令旧折叠点失效，需先恢复隐藏块。整篇替换已生成可见的新块。
        if not new_document and self._folded:
            block = doc.firstBlock()
            while block.isValid():
                if not block.isVisible():
                    block.setVisible(True)
                block = block.next()

        # 折叠和括号共享同一次 Qt 文本读取。无缩进时无需逐行拆分或计算层级。
        raw = doc.toRawText()
        if self._bracket_colorization:
            self._bracket_start_depths(raw)
        indented = (raw.startswith((" ", "\t", "\u00a0"))
                    or any("\u2029" + ch in raw for ch in " \t\u00a0"))
        indents = self._line_indents(raw) if indented else ()
        folds = FoldBuilder()
        folds.feed(indents)
        points = folds.finish()
        # 保留仍合法的折叠状态，并按新范围重新隐藏
        self._fold_points = points
        self._folded = {line for line in self._folded if line in points}
        for line in sorted(self._folded):
            end = points[line]
            for ln in range(line + 1, end + 1):
                b = doc.findBlockByNumber(ln - 1)
                if b.isValid():
                    b.setVisible(False)
        self._gutter.update()
        self._update_bracket_colors()
        self._refresh_search_view()

    def fold_points(self) -> dict:
        """可折叠起始行 ``{起始行: 结束行}``（1-based，结束行含）。"""
        return dict(self._fold_points)

    def folded_lines(self) -> set:
        """当前已折叠的起始行集合（1-based）。"""
        return set(self._folded)

    def fold(self, line: int) -> None:
        """折叠以 ``line``（1-based）开始的区域。"""
        line = int(line)
        if line not in self._fold_points or line in self._folded:
            return
        end = self._fold_points[line]
        doc = self._text.document()
        for ln in range(line + 1, end + 1):
            block = doc.findBlockByNumber(ln - 1)
            if block.isValid():
                block.setVisible(False)
        self._folded.add(line)
        self._after_fold_change(line)

    def unfold(self, line: int) -> None:
        """展开 ``line``（1-based）处的折叠。"""
        line = int(line)
        if line not in self._folded:
            return
        end = self._fold_points.get(line, line)
        doc = self._text.document()
        for ln in range(line + 1, end + 1):
            block = doc.findBlockByNumber(ln - 1)
            if block.isValid():
                block.setVisible(True)
        self._folded.discard(line)
        self._after_fold_change(line)

    def fold_all(self) -> None:
        """折叠全部可折叠区域。"""
        for line in sorted(self._fold_points):
            self.fold(line)

    def unfold_all(self) -> None:
        """展开全部折叠。"""
        for line in sorted(self._folded, reverse=True):
            self.unfold(line)

    def _toggle_fold_at(self, line: int) -> None:
        if line in self._folded:
            self.unfold(line)
        else:
            self.fold(line)

    def _after_fold_change(self, line: int) -> None:
        doc = self._text.document()
        block = doc.findBlockByNumber(max(0, line - 1))
        if block.isValid():
            doc.markContentsDirty(block.position(), block.length())
        self._text.viewport().update()
        self._text.updateGeometry()
        self._gutter.update()
        self._minimap.schedule_refresh()
        self._update_bracket_colors()
        self._refresh_search_view()

    # ------------------------------------------------------------------
    # 缩进选择区（Tab / Shift+Tab）
    # ------------------------------------------------------------------
    def _indent_selection(self, dedent: bool = False) -> None:
        """Tab / Shift+Tab：缩进选择区；无选区时在光标处插入缩进。"""
        cur = self._text.textCursor()
        doc = self._text.document()
        unit = " " * self._tab_size

        def dedent_block(block) -> int:
            """删除 block 行首最多一个缩进档，返回删除字符数。"""
            c = QTextCursor(block)
            text = block.text()
            remove = 0
            for ch in text[: self._tab_size]:
                if ch == " ":
                    remove += 1
                elif ch == "\t":
                    remove += 1
                    break
                else:
                    break
            if remove:
                c.movePosition(QTextCursor.NextCharacter,
                               QTextCursor.KeepAnchor, remove)
                c.removeSelectedText()
            return remove

        if cur.hasSelection():
            sel_start = cur.selectionStart()
            sel_end = cur.selectionEnd()
            start_bn = doc.findBlock(sel_start).blockNumber()
            end_bn = doc.findBlock(sel_end).blockNumber()
            # 选区结束在下一行行首时，不应把那一行也缩进（VS Code 语义），
            # 同时避免选中以换行结尾时给末尾空行补缩进。
            if (end_bn > start_bn
                    and sel_end == doc.findBlock(sel_end).position()):
                end_bn -= 1
            start_bn = max(0, min(start_bn, doc.blockCount() - 1))
            end_bn = max(start_bn, min(end_bn, doc.blockCount() - 1))

            edit_cur = QTextCursor(doc)
            edit_cur.beginEditBlock()
            for bn in range(start_bn, end_bn + 1):
                block = doc.findBlockByNumber(bn)
                if not block.isValid():
                    continue
                if dedent:
                    dedent_block(block)
                else:
                    QTextCursor(block).insertText(unit)
            edit_cur.endEditBlock()

            # 恢复为「完整行选择」：包含缩进后的行首空白，下一次 Tab 可
            # 继续对同一组行缩进，不会再出现半行/多一行。
            first = doc.findBlockByNumber(start_bn)
            last = doc.findBlockByNumber(end_bn)
            if first.isValid() and last.isValid():
                c = self._text.textCursor()
                c.setPosition(first.position())
                c.setPosition(last.position() + len(last.text()),
                              QTextCursor.KeepAnchor)
                self._text.setTextCursor(c)
            self._text.setFocus()
            return

        # 无选区：Tab 在光标处插入缩进；Shift+Tab 去掉当前行行首缩进。
        block = doc.findBlock(cur.position())
        if not block.isValid():
            return
        if dedent:
            pos = cur.position()
            removed = dedent_block(block)
            if removed:
                c = self._text.textCursor()
                c.setPosition(max(block.position(), pos - removed))
                self._text.setTextCursor(c)
        else:
            cur.insertText(unit)
            self._text.setTextCursor(cur)
        self._text.setFocus()

    # ------------------------------------------------------------------
    # 多选与多光标
    # ------------------------------------------------------------------
    def set_cursors(self, positions) -> None:
        """设置多个插入点。传入 Qt 文档 UTF-16 偏移，最后一个为主光标。

        重复位置合并，空序列仅退出多光标。位置越界、拆分字符或超过
        4096 个不同位置时拒绝整次更新。
        """
        doc = self._text.document()
        unique = {}
        for value in positions:
            position = operator.index(value)
            if not 0 <= position < doc.characterCount():
                raise ValueError("光标位置超出文档范围")
            block = doc.findBlock(position)
            if position != block.position() and not block.layout().isValidCursorPosition(
                position - block.position()
            ):
                raise ValueError("光标位置必须是完整字符边界")
            unique.pop(position, None)
            unique[position] = None
            if len(unique) > _CURSOR_LIMIT:
                raise ValueError("插入点不能超过 4096 个")
        if unique:
            self._set_multi([(p, p) for p in unique])
        if len(unique) < 2:
            self._clear_multi()

    def _toggle_caret(self, position: int) -> None:
        """Alt 单击增减一个光标，命中已有选区时移除该选区。"""
        cursor = self._text.textCursor()
        ranges = self.multi_selections() or [(cursor.selectionStart(), cursor.selectionEnd())]
        for i, (a, b) in enumerate(ranges):
            if a <= position <= b:
                if len(ranges) == 1:
                    self.set_cursors([position])
                    return
                ranges.pop(i)
                break
        else:
            if len(ranges) >= _CURSOR_LIMIT:
                return
            ranges.append((position, position))
        self._set_multi(ranges)
        if len(ranges) == 1:
            self._clear_multi()

    def select_next_occurrence(self) -> None:
        """Ctrl+D 选中当前词或追加一个匹配，保留 UTF-16 选区。"""
        cur = self._text.textCursor()
        if self._multi is None:
            if not cur.hasSelection():
                cur.select(QTextCursor.WordUnderCursor)
                if not cur.hasSelection():
                    return
            self._set_multi([(cur.selectionStart(), cur.selectionEnd())])
            return
        if len(self._multi) >= _CURSOR_LIMIT:
            return
        a, b = self._multi[0]
        if a == b:
            return
        cur.setPosition(a)
        cur.setPosition(b, QTextCursor.KeepAnchor)
        word = cur.selectedText()
        if "\u2029" in word:
            return
        doc = self._text.document()
        origin = self._multi[-1][1]
        for start, limit in ((origin, doc.characterCount()), (0, origin)):
            while start < limit:
                match = doc.find(word, start, QTextDocument.FindCaseSensitively)
                if match.isNull() or match.selectionEnd() > limit:
                    break
                a, b = match.selectionStart(), match.selectionEnd()
                if not any(left < b and a < right or a <= left == right <= b
                           for left, right in self._multi):
                    self._set_multi([*self._multi, (a, b)])
                    return
                start = b

    def multi_selections(self) -> list:
        """当前多选区与插入点的 UTF-16 偏移，最后一个是主光标。"""
        return list(self._multi or [])

    def _set_multi(self, ranges) -> None:
        """同步原生主光标、附加选区与覆盖绘制，保留最后加入的主光标。"""
        old = self._updating_multi
        self._updating_multi = True
        try:
            if self._completion is not None:
                self._completion.hide()
            self._multi = list(ranges)
            start, end = self._multi[-1]
            cur = self._text.textCursor()
            cur.setPosition(start)
            cur.setPosition(end, QTextCursor.KeepAnchor)
            self._text.setTextCursor(cur)
            self._regions.set_multi_selections([(a, b) for a, b in self._multi if a != b])
            self._text.viewport().update()
        finally:
            self._updating_multi = old

    def _clear_multi(self) -> None:
        if self._multi is not None:
            self._multi = None
            self._regions.set_multi_selections([])
            self._text.viewport().update()

    def _copy_multi(self) -> bool:
        selected = []
        cur = self._text.textCursor()
        for a, b in sorted(self._multi):
            if a < b:
                cur.setPosition(a)
                cur.setPosition(b, QTextCursor.KeepAnchor)
                selected.append(cur.selectedText().replace("\u2029", "\n"))
        if selected:
            QGuiApplication.clipboard().setText("\n".join(selected))
        return bool(selected)

    def _apply_multi_edit(self, text: str = None, backspace: bool = False,
                          delete: bool = False) -> None:
        """以一条撤销记录应用编辑，用 Qt 字符边界和实际插入长度维护光标。"""
        if not self._multi or self._text.isReadOnly():
            return
        doc = self._text.document()
        cur = QTextCursor(doc)
        edits = []
        for i, (a, b) in enumerate(self._multi):
            if a == b and (delete or backspace):
                cur.setPosition(a)
                step = QTextCursor.PreviousCharacter if backspace else QTextCursor.NextCharacter
                cur.movePosition(step, QTextCursor.KeepAnchor)
                a, b = cur.selectionStart(), cur.selectionEnd()
            edits.append((a, b, i))
        merged = []
        for a, b, i in sorted(edits):
            if merged and a < merged[-1][1]:
                last = merged[-1]
                merged[-1] = (last[0], max(last[1], b), max(last[2], i))
            else:
                merged.append((a, b, i))
        old = self._updating_multi
        self._updating_multi = True
        try:
            recorded = []
            delta = 0
            cur.beginEditBlock()
            try:
                for a, b, index in merged:
                    cur.setPosition(a + delta)
                    cur.setPosition(b + delta, QTextCursor.KeepAnchor)
                    if text:
                        cur.insertText(text)
                    elif a < b:
                        cur.removeSelectedText()
                    pos = cur.position()
                    delta = pos - b
                    recorded.append((index, (pos, pos)))
            finally:
                cur.endEditBlock()
            # 相邻光标删除后可能合并，后续按键在同一位置只执行一次。
            positions = list(dict.fromkeys(pair for _, pair in sorted(recorded, reverse=True)))
            self._set_multi(reversed(positions))
            if len(positions) == 1:
                self._clear_multi()
        finally:
            self._updating_multi = old

    # ------------------------------------------------------------------
    # 主题 / 布局
    # ------------------------------------------------------------------
    def _on_theme_changed(self, _mode: str) -> None:
        """主题切换：引擎自动重刷，这里刷新自绘层。"""
        if defer_update(self._on_theme_changed, _mode):
            return
        try:
            self._refresh_text_style()
            self._regions.refresh_theme()
            self._update_bracket_colors()
        except RuntimeError:
            return  # 控件已销毁
        self._gutter.update()
        self._minimap.update()
        self._text.viewport().update()

    def _goto_line_dialog(self) -> None:
        """Ctrl+G：跳行输入框。"""
        total = self._text.document().blockCount()
        line, ok = QInputDialog.getInt(
            self, tr(self, "editor.goto"), tr(self, "editor.line_number", total=total),
            self.cursor_position()[0], 1, total)
        if ok:
            self.goto_line(line)

    def _layout_overlays(self) -> None:
        """查找栏定位：编辑器顶部右侧（避开小地图）。"""
        if self._find_bar.isHidden():
            return
        self._find_bar.adjustSize()
        right_pad = 12 + (self._minimap.width()
                          if not self._minimap.isHidden() else 0)
        x = max(self._gutter.width() + 8,
                self.width() - self._find_bar.width() - right_pad)
        self._find_bar.move(x, 8)
        self._find_bar.raise_()

    def resizeEvent(self, event):  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self._layout_overlays()

    # ------------------------------------------------------------------
    # 子控件访问（E2/E3/E4 扩展）
    # ------------------------------------------------------------------
    def text_area(self) -> QPlainTextEdit:
        """内部文本区（QPlainTextEdit 子类）。"""
        return self._text

    def gutter(self) -> Gutter:
        return self._gutter

    def minimap(self) -> MiniMap:
        return self._minimap

    def find_bar(self) -> FindReplaceBar:
        return self._find_bar

    def completion_popup(self) -> CompletionPopup:
        return self._ensure_completion()

    def hover_bubble(self) -> HoverBubble:
        return self._ensure_hover_bubble()

    def _ensure_completion(self) -> CompletionPopup:
        """补全弹窗（首次调用时创建，见 __init__ 中的延迟创建说明）。"""
        if self._completion is None:
            self._completion = CompletionPopup(self, parent=self)
            self._completion.item_chosen.connect(self._apply_completion)
            self._completion.hide()
        return self._completion

    def _ensure_hover_bubble(self) -> HoverBubble:
        """悬停气泡（首次调用时创建，见 __init__ 中的延迟创建说明）。"""
        if self._hover_bubble is None:
            self._hover_bubble = HoverBubble(self, parent=self)
            self._hover_bubble.hide()
        return self._hover_bubble

    def highlight_engine(self):
        """当前高亮引擎（plain 语言时为 None）。"""
        return self._engine
