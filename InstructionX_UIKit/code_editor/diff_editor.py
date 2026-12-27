# -*- coding: utf-8 -*-
"""DiffEditor 差异对比控件（CE_SPEC §4，E3）。

组合两个 / 一个 :class:`CodeEditor`（复用 E1，只读 + 语法高亮）实现
行级 diff 的三种视图：

- **并排**（``"side-by-side"``）：左右两栏（旧 / 新），删除行左侧
  danger 半透明底、插入行右侧 success 半透明底、replace 行两侧
  warning 半透明底；两侧用等效空行占位保证 equal 块垂直对齐，
  垂直滚动同步；每栏顶部显示标题与统计徽标。
- **内联**（``"inline"``）：单编辑器，删除行（danger 底 + 行首自绘
  ``-``）与插入行（success 底 + ``+``）按 diff 序穿插，等宽前缀列
  由视口左缘的自绘叠加层绘制（不污染文档文本，语法高亮不受影响）。
- **自动**（``"auto"``）：容器宽度小于 ``auto_breakpoint``（缺省
  900px）时内联，否则并排；``resizeEvent`` 中平滑切换并保持当前
  hunk 定位。

diff 模型：行级 opcodes（大区间用 patience 唯一行锚点 + LIS 分治，
小区间回退 ``difflib.SequenceMatcher``）→ hunk（equal 之外的
delete / insert / replace；相邻非 equal 操作之间间隔不超过
``_MERGE_GAP`` 行的 equal 小块会被吸收进同一个 hunk）。replace
块内部再按行相似度配对，避免把相邻语义行硬按 index 配成错位行。

行底色通过 ``RegionManager`` 的 ``diff_bg`` 自定义 ExtraSelections 层
实现（避免 QTextBlockFormat 在大文件上触发整篇重排），主题切换时实时
取 ``T()`` 重刷。
"""

import bisect
import difflib
from contextlib import ExitStack
from dataclasses import dataclass, field

from PySide6.QtCore import QPoint, QRect, QSignalBlocker, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetrics,
    QPainter,
    QPen,
    QPixmap,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from ..i18n import bind_text, default_text, resolve, tr, watch
from ..components.button import Button
from ..components.segmented import SegmentedControl
from ..icons import get_icon
from .._theme_refresh import defer_update
from ..theme import T, ThemeManager
from ._document_load import DocumentLoader, PreparedDocument
from .editor import CodeEditor, _qt_ranges
from .highlight import _engine_factory

__all__ = ["DiffEditor", "DiffHunk"]

#: 相邻变更之间不超过该行数的 equal 间隔被合并进同一 hunk
_MERGE_GAP = 1

#: 小于该规模的行区间直接交给 difflib（质量优先）；大区间走 patience
#: 锚点分治，避免 SequenceMatcher 在大量相似行上的 O(n²) 退化。
_DIFF_BRUTE_LIMIT = 250_000

#: 字符级匹配单独限量，保留原有的长行前后缀剔除边界与行配对规则。
_CHAR_BRUTE_LIMIT = 65_536

#: replace 行块内部的相似度对齐上限；超过则退回逐行配对，避免大块
#: O(n*m) 的相似度计算。
_REPLACE_ALIGN_LIMIT = 40_000

#: 行底色透明度
_BG_ALPHA = 70

#: 占位区斜线阴影（hatch）：对角斜线纹理，方向 /，瓦片边长（px）。
#: 45° 斜线水平/垂直周期 = 瓦片边长，垂直间距 ≈ 边长/√2（9 → 6.4px）
_HATCH_TILE = 9
#: hatch 线条透明度（≈40%）
_HATCH_ALPHA = 102

#: 字符级 diff 高亮盒背景透明度（行底色之上再加深一档）
_CHAR_BG_ALPHA = 110

#: 中央槽宽（并排模式回滚箭头列）
_SLOT_W = 28

#: 右缘 overview ruler 宽
_RULER_W = 14

_VIEW_SIDE = "side-by-side"
_VIEW_INLINE = "inline"

#: QTextFormat 文本描边属性：Qt5 名 TextOutlineProperty，Qt6 改名
#: OutlinePen（QTextFormat.Property 作用域枚举），按可用性取值
_TEXT_OUTLINE = (
    getattr(QTextFormat, "TextOutlineProperty", None)
    or getattr(QTextFormat.Property, "TextOutlineProperty", None)
    or QTextFormat.Property.OutlinePen
)


@dataclass
class DiffHunk:
    """一个差异块（原始文档行区间，0-based，end 开区间）。

    ``kind`` 为 ``"delete"`` / ``"insert"`` / ``"replace"``；
    ``side_line`` / ``inline_line`` 为渲染后该 hunk 在对应视图中的
    起始视图行（0-based，由 DiffEditor 填充）。
    """

    kind: str
    old_start: int
    old_end: int
    new_start: int
    new_end: int
    side_line: int = 0
    inline_line: int = 0
    #: 组内原始 opcodes（供渲染保留内部 equal 间隔）
    ops: list = field(default_factory=list)

    @property
    def old_count(self) -> int:
        return self.old_end - self.old_start

    @property
    def new_count(self) -> int:
        return self.new_end - self.new_start


@dataclass
class _DiffColumn:
    """一个视图列的正文、原文行号、操作类型和字符区间。"""

    text: str
    kinds: list
    labels: list
    chars: dict
    right_labels: list = field(default_factory=list)


def _merge_opcodes(ops):
    """合并相邻同类 opcode 并去掉零长度项，保证区间连续且无空段。"""
    out = []
    for tag, a0, a1, b0, b1 in ops:
        if a0 == a1 and b0 == b1:
            continue
        if (out and out[-1][0] == tag
                and out[-1][2] == a0 and out[-1][4] == b0):
            prev = out[-1]
            out[-1] = (tag, prev[1], a1, prev[3], b1)
        else:
            out.append((tag, a0, a1, b0, b1))
    return out


class _LongLineMatcher(difflib.SequenceMatcher):
    """长行用后缀自动机找最长公共子串，其余分段和操作序列仍由 difflib 生成。

    仅用于没有忽略字符且关闭 autojunk 的文本。等长匹配优先取旧行中最早
    的位置，再取新行中最早的位置，与 SequenceMatcher 的选择顺序一致。
    """

    def __init__(self, old, new):
        super().__init__(None, old, new, autojunk=False)
        self._previous = None

    def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
        ahi = len(self.a) if ahi is None else ahi
        bhi = len(self.b) if bhi is None else bhi
        if alo >= ahi or blo >= bhi:
            return difflib.Match(alo, blo, 0)

        # 子区间的最长匹配不会超过父区间。密集的短替换常常重复同一
        # 长度。按旧行从左到右只试前四个起点，命中上限时取新行最早位置。
        if self._previous:
            a, b, a0, a1, b0, b1, bound = self._previous
            if (a is self.a and b is self.b and bound
                    and a0 <= alo <= ahi <= a1 and b0 <= blo <= bhi <= b1):
                for i in range(alo, min(alo + 4, ahi - bound + 1)):
                    j = self.b.find(self.a[i:i + bound], blo, bhi)
                    if j >= 0:
                        return difflib.Match(i, j, bound)

        # 在较短的一侧建索引。转移和后缀链接只存整数，返回后即可释放。
        index_old = ahi - alo < bhi - blo
        if index_old:
            source, first, stop = self.a, alo, ahi
            target, begin, end = self.b, blo, bhi
        else:
            source, first, stop = self.b, blo, bhi
            target, begin, end = self.a, alo, ahi
        edges, links, lengths, ends = [{}], [-1], [0], [first - 1]
        last = 0
        for pos in range(first, stop):
            ch = source[pos]
            current = len(edges)
            edges.append({})
            links.append(0)
            lengths.append(lengths[last] + 1)
            ends.append(pos)
            p, last = last, current
            while p >= 0 and ch not in edges[p]:
                edges[p][ch] = current
                p = links[p]
            if p < 0:
                continue
            q = edges[p][ch]
            if lengths[p] + 1 == lengths[q]:
                links[current] = q
                continue
            # 分裂状态时继承原串的最早结束位置，保证同长子串的定位稳定。
            clone = len(edges)
            edges.append(edges[q].copy())
            links.append(links[q])
            lengths.append(lengths[p] + 1)
            ends.append(ends[q])
            while p >= 0 and edges[p].get(ch) == q:
                edges[p][ch] = clone
                p = links[p]
            links[current] = links[q] = clone

        state = size = best = 0
        left, right = alo, blo
        for pos in range(begin, end):
            ch = target[pos]
            while state and ch not in edges[state]:
                state = links[state]
                size = lengths[state]
            state = edges[state].get(ch, 0)
            size = size + 1 if state else 0
            if not size or size < best:
                continue
            i, j = ends[state] - size + 1, pos - size + 1
            if not index_old:
                i, j = j, i
            if size > best or (i, j) < (left, right):
                left, right, best = i, j, size
        self._previous = self.a, self.b, alo, ahi, blo, bhi, best
        return difflib.Match(left, right, best)


def _line_matcher(old: str, new: str):
    """长行先剔除相同前后缀，避免重复字符在巨大匹配表中两两比较。"""
    start = end = 0
    n, m = len(old), len(new)
    if n * m > _DIFF_BRUTE_LIMIT:
        common = min(n, m)
        while start < common and old[start] == new[start]:
            start += 1
        while end < common - start and old[n - end - 1] == new[m - end - 1]:
            end += 1
    left, right = old[start:n - end], new[start:m - end]
    if len(left) * len(right) > _CHAR_BRUTE_LIMIT:
        matcher = _LongLineMatcher(left, right)
    else:
        matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
    return start, end, matcher


def _line_ratio(old: str, new: str) -> float:
    """被剔除的共同字符在整行相似度里仍计为匹配。"""
    start, end, matcher = _line_matcher(old, new)
    if not (start or end):
        return matcher.ratio()
    matched = start + end + sum(block.size for block in matcher.get_matching_blocks())
    return 2 * matched / (len(old) + len(new))


def _align_replace_rows(old_lines, new_lines, *, steps=False):
    work = _align_steps(old_lines, new_lines)
    return work if steps else _finish_steps(work)


def _align_steps(old_lines, new_lines):
    """把 replace 行块按相似度重新配对，返回 ``[(old_i|None, new_i|None)]``。

    直接按 index 配对会把 ``if not line.strip():`` 和
    ``stripped = line.strip()`` 配成一行、把真正的
    ``if not stripped:`` 当成 insert，侧栏看起来“错位”。这里用
    Needleman-Wunsch 做一次小规模相似度对齐：相似行配对，余量拆成
    delete / insert 行。大块直接退回 index 配对，避免性能退化。
    """
    n, m = len(old_lines), len(new_lines)
    if n == 0:
        return [(None, j) for j in range(m)]
    if m == 0:
        return [(i, None) for i in range(n)]
    if n == m == 1:
        return [(0, 0)]
    if n * m > _REPLACE_ALIGN_LIMIT:
        out = []
        for k in range(max(n, m)):
            if k and k % 16384 == 0:
                yield
            out.append((k if k < n else None, k if k < m else None))
        return out

    # 0 = 对角配对，1 = 删除旧行，2 = 插入新行
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    move = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            ratio = _line_ratio(old_lines[i - 1], new_lines[j - 1])
            diag = dp[i - 1][j - 1] + ratio
            up = dp[i - 1][j]
            left = dp[i][j - 1]
            best, choice = diag, 0
            if up > best:
                best, choice = up, 1
            if left > best:
                best, choice = left, 2
            dp[i][j] = best
            move[i][j] = choice
            if ((i - 1) * m + j) % 256 == 0:
                yield

    rows = []
    i, j = n, m
    while i or j:
        if i and j and move[i][j] == 0:
            rows.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i and (j == 0 or move[i][j] == 1):
            rows.append((i - 1, None))
            i -= 1
        else:
            rows.append((None, j - 1))
            j -= 1
    rows.reverse()
    return rows


def _finish_steps(steps):
    """同步调用沿用同一计算过程，直接取得生成器的最终结果。"""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def _unique_positions(lines, start, end, *, steps=False):
    work = _position_steps(lines, start, end)
    return work if steps else _finish_steps(work)


def _position_steps(lines, start, end):
    """保持首次出现顺序，重复行统一标为 -1，避免对子区间再切片计数。"""
    positions = {}
    for offset in range(start, end, 16384):
        stop = min(end, offset + 16384)
        for i in range(offset, stop):
            line = lines[i]
            positions[line] = -1 if line in positions else i
        if stop - offset == 16384:
            yield
    return positions


def _lis_pairs(pairs, *, steps=False):
    work = _lis_steps(pairs)
    return work if steps else _finish_steps(work)


def _lis_steps(pairs):
    """按第二个坐标求最长递增子序列，返回升序锚点对。"""
    # 局部增删改通常不改变共有行的顺序，此时全部锚点本身就是答案。
    if all(pairs[i - 1][1] < pairs[i][1] for i in range(1, len(pairs))):
        return pairs
    tails = []
    tail_idx = []
    prev = [-1] * len(pairs)
    for idx, (_ai, bi) in enumerate(pairs):
        if idx and idx % 16384 == 0:
            yield
        k = bisect.bisect_left(tails, bi)
        if k == len(tails):
            tails.append(bi)
            tail_idx.append(idx)
        else:
            tails[k] = bi
            tail_idx[k] = idx
        prev[idx] = tail_idx[k - 1] if k > 0 else -1
    out = []
    i = tail_idx[-1]
    while i >= 0:
        out.append(pairs[i])
        i = prev[i]
    out.reverse()
    return out


def _patience_opcodes(a, b):
    return _finish_steps(_opcode_steps(a, b))


def _opcode_steps(a, b):
    """Patience 风格行 diff：唯一行锚点 + LIS 分治，避免 O(n²) 退化。

    小区间仍用 ``difflib.SequenceMatcher`` 保证边界与 hunk 质量；大区间
    若找不到唯一锚点，直接整体视为 replace（大文件场景的快速兜底）。
    """
    out = []

    def rec(a0, a1, b0, b1):
        # 先去掉公共前缀，并把前缀作为 equal 输出（opcode 必须完整覆盖）
        start_a, start_b = a0, b0
        while a0 < a1 and b0 < b1 and a[a0] == b[b0]:
            a0 += 1
            b0 += 1
        if a0 > start_a:
            out.append(("equal", start_a, a0, start_b, b0))
        # 再探测公共后缀（先不消费，处理完核心区再补 equal）
        suffix = 0
        while (a1 - suffix > a0 and b1 - suffix > b0
               and a[a1 - 1 - suffix] == b[b1 - 1 - suffix]):
            suffix += 1
        a1c, b1c = a1 - suffix, b1 - suffix

        if a0 == a1c:
            if b0 < b1c:
                out.append(("insert", a0, a0, b0, b1c))
        elif b0 == b1c:
            out.append(("delete", a0, a1c, b0, b0))
        elif (a1c - a0) * (b1c - b0) <= _DIFF_BRUTE_LIMIT:
            sub = difflib.SequenceMatcher(
                None, a[a0:a1c], b[b0:b1c], autojunk=False)
            for tag, i1, i2, j1, j2 in sub.get_opcodes():
                out.append((tag, a0 + i1, a0 + i2, b0 + j1, b0 + j2))
        else:
            pos_a = yield from _unique_positions(a, a0, a1c, steps=True)
            pos_b = yield from _unique_positions(b, b0, b1c, steps=True)
            anchors = []
            for k, (line, i) in enumerate(pos_a.items(), 1):
                if i >= 0 and (j := pos_b.get(line, -1)) >= 0:
                    anchors.append((i, j))
                if k % 16384 == 0:
                    yield
            del pos_a, pos_b
            anchors = yield from _lis_pairs(anchors, steps=True)
            if not anchors:
                out.append(("replace", a0, a1c, b0, b1c))
            else:
                pa, pb = a0, b0
                # 相邻且位置同步的锚点直接合并，避免逐行递归空区间和创建短元组。
                run_a = run_b = None
                for k, (ai, bi) in enumerate(anchors, 1):
                    if k % 32768 == 0:
                        yield
                    if ai != pa or bi != pb or run_a is None:
                        if run_a is not None:
                            out.append(("equal", run_a, pa, run_b, pb))
                        if ai != pa or bi != pb:
                            yield from rec(pa, ai, pb, bi)
                        run_a, run_b = ai, bi
                    pa, pb = ai + 1, bi + 1
                out.append(("equal", run_a, pa, run_b, pb))
                if pa < a1c or pb < b1c:
                    yield from rec(pa, a1c, pb, b1c)

        if suffix:
            out.append(("equal", a1c, a1, b1c, b1))

    yield from rec(0, len(a), 0, len(b))
    return _merge_opcodes(out)


def diff_opcodes(old_lines, new_lines):
    """行级 diff 的 opcode 列表（patience 实现，兼容 difflib 语义）。"""
    a = old_lines if isinstance(old_lines, (list, tuple)) else list(old_lines)
    b = new_lines if isinstance(new_lines, (list, tuple)) else list(new_lines)
    return _patience_opcodes(a, b)


def build_hunks(old_lines, new_lines, merge_gap=_MERGE_GAP, opcodes=None):
    """由两段文本的行列表构建 hunk 列表（equal 不产生 hunk）。

    相邻变更间不超过 ``merge_gap`` 行的 equal 间隔会被吸收；
    吸收后组内同时含删除与插入行时归类为 ``replace``。
    """
    ops = diff_opcodes(old_lines, new_lines) if opcodes is None else opcodes
    hunks = []
    i = 0
    n = len(ops)
    while i < n:
        tag, a0, a1, b0, b1 = ops[i]
        if tag == "equal":
            i += 1
            continue
        members = [ops[i]]
        ga1, gb1 = a1, b1
        j = i + 1
        while j < n:
            t2, a20, a21, b20, b21 = ops[j]
            if t2 == "equal":
                # 小间隔且后面仍接变更 → 吸收进本 hunk
                if (a21 - a20) <= merge_gap and j + 1 < n \
                        and ops[j + 1][0] != "equal":
                    members.append(ops[j])
                    ga1, gb1 = a21, b21
                    j += 1
                    continue
                break
            members.append(ops[j])
            ga1, gb1 = a21, b21
            j += 1
        has_old = any(t in ("delete", "replace") for t, *_ in members)
        has_new = any(t in ("insert", "replace") for t, *_ in members)
        if has_old and has_new:
            kind = "replace"
        elif has_old:
            kind = "delete"
        else:
            kind = "insert"
        hunks.append(DiffHunk(
            kind=kind,
            old_start=members[0][1], old_end=ga1,
            new_start=members[0][3], new_end=gb1,
            ops=list(members),
        ))
        i = j
    return hunks


def stats_from_opcodes(ops):
    """从 opcode 列表统计 ``(新增行数, 删除行数)``。"""
    adds = dels = 0
    for tag, a0, a1, b0, b1 in ops:
        if tag in ("insert", "replace"):
            adds += b1 - b0
        if tag in ("delete", "replace"):
            dels += a1 - a0
    return adds, dels


def diff_stats(old_lines, new_lines, opcodes=None):
    """``(新增行数, 删除行数)``：replace 同时计旧行删除与新行新增。"""
    ops = diff_opcodes(old_lines, new_lines) if opcodes is None else opcodes
    return stats_from_opcodes(ops)


def _char_segments(old_line: str, new_line: str):
    """replace 行对的字符级比较（difflib）。

    返回 ``(old_segments, new_segments)``：各自行内变更字符的列区间
    ``[(col_start, col_end), ...]``（从零起算的 UTF-16 位置，右端不含）。
    """
    start, _, sm = _line_matcher(old_line, new_line)
    olds, news = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if i2 > i1 and tag in ("replace", "delete"):
            olds.append((start + i1, start + i2))
        if j2 > j1 and tag in ("replace", "insert"):
            news.append((start + j1, start + j2))
    return _qt_ranges(old_line, olds), _qt_ranges(new_line, news)


class _InlinePrefixOverlay(QWidget):
    """内联视图的等宽前缀列自绘叠加层。

    父控件为内联编辑器的文本区（``QPlainTextEdit``），绘制在
    ``setViewportMargins`` 让出的左侧条带内：删除行 ``-``、插入行
    ``+``，并对变更行补齐与行底同色的条带底色。不接收鼠标事件。
    """

    def __init__(self, text_area, owner: "DiffEditor"):
        super().__init__(text_area)
        self._ta = text_area
        self._owner = owner
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        text_area.installEventFilter(self)
        text_area.verticalScrollBar().valueChanged.connect(self.update)
        self._sync_geometry()

    # ------------------------------------------------------------------
    def prefix_width(self) -> int:
        fm = QFontMetrics(self._ta.font())
        return fm.horizontalAdvance(" ") * 2 + 10

    def _sync_geometry(self) -> None:
        self.setGeometry(0, 0, self.prefix_width(), self._ta.height())

    def eventFilter(self, obj, event):  # noqa: N802 - Qt 命名
        from PySide6.QtCore import QEvent

        if obj is self._ta and event.type() in (QEvent.Resize, QEvent.Show):
            self._sync_geometry()
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 - Qt 命名
        kinds = self._owner._inline_kinds
        if not kinds:
            return
        ta = self._ta
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        fm = ta.fontMetrics()
        base_y = ta.viewport().geometry().top()
        offset = ta.contentOffset()
        block = ta.firstVisibleBlock()
        vh = ta.viewport().height()
        while block.isValid():
            geo = ta.blockBoundingGeometry(block).translated(offset)
            top = geo.top()
            if top > vh:
                break
            bn = block.blockNumber()
            if block.isVisible() and 0 <= bn < len(kinds):
                kind = kinds[bn]
                if kind in ("delete", "insert"):
                    color = self._owner._kind_color(kind)
                    if color is not None:
                        p.setPen(Qt.NoPen)
                        p.setBrush(QBrush(color))
                        p.drawRect(0, int(base_y + top),
                                   self.width(), int(geo.height() + 1))
                    ch = "-" if kind == "delete" else "+"
                    p.setPen(QColor(T("color.text.secondary")))
                    p.drawText(
                        0, int(base_y + top), self.width(),
                        int(geo.height()),
                        Qt.AlignCenter, ch)
            block = block.next()
        p.end()


class _RevertSlot(QWidget):
    """并排模式两编辑器之间的中央槽（VS Code 回滚箭头列）。

    每个 hunk 在对应垂直位置（以左编辑器块几何定位）绘制一个
    回滚箭头按钮（``arrow-left`` 图标）；点击后由 DiffEditor 执行
    ``revert_hunk``（右侧新文档该 hunk 恢复为左侧旧内容）。
    背景透明自绘，滚动时经 ``update()`` 同步重绘。
    """

    def __init__(self, owner: "DiffEditor"):
        super().__init__(owner._side_page)
        self._owner = owner
        self._hover = -1
        self._btn_rects = {}          # hunk index -> QRect（本次绘制）
        self.setFixedWidth(_SLOT_W)
        self.setAutoFillBackground(False)
        self.setStyleSheet("background: transparent;")
        self.setMouseTracking(True)
        for ed in (owner._ed_left, owner._ed_right):
            ed.text_area().verticalScrollBar().valueChanged.connect(
                self.update)

    # ------------------------------------------------------------------
    def _hunk_button_rect(self, hunk):
        """hunk 对应的按钮矩形（槽坐标系）；不可见返回 None。"""
        ta = self._owner._ed_left.text_area()
        block = ta.document().findBlockByNumber(hunk.side_line)
        if not block.isValid() or not block.isVisible():
            return None
        geo = ta.blockBoundingGeometry(block).translated(ta.contentOffset())
        vp_top = self.mapFromGlobal(
            ta.viewport().mapToGlobal(QPoint(0, 0))).y()
        y = vp_top + geo.top()
        line_h = max(18, geo.height())
        if y + line_h < vp_top or y > vp_top + ta.viewport().height():
            return None
        side = min(20, int(line_h) - 2)
        return QRect((_SLOT_W - side) // 2, int(y) + 1, side, side)

    # ------------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 - Qt 命名
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        # 两侧细分隔线
        p.setPen(QColor(T("color.border")))
        p.drawLine(0, 0, 0, self.height())
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        self._btn_rects = {}
        if not self._owner._revert_enabled:
            p.end()
            return
        icon = get_icon("arrow-left", 12,
                        QColor(T("color.text.secondary")))
        # 差异块按并排行号有序，只对视口附近的块计算按钮几何。边缘各
        # 保留一行，让最终裁切继续由实际像素位置决定。
        hunks = self._owner._hunks
        ta = self._owner._ed_left.text_area()
        first = ta.firstVisibleBlock().blockNumber()
        last = ta.cursorForPosition(ta.viewport().rect().bottomLeft()).blockNumber()
        start = bisect.bisect_left(hunks, first - 1, key=lambda h: h.side_line)
        stop = bisect.bisect_right(hunks, last + 1, key=lambda h: h.side_line)
        for i in range(start, stop):
            r = self._hunk_button_rect(hunks[i])
            if r is None:
                continue
            self._btn_rects[i] = r
            p.setPen(QPen(QColor(T("color.border.strong"))))
            bg = QColor(T("color.bg.elevated" if i != self._hover
                          else "color.bg.subtle"))
            p.setBrush(QBrush(bg))
            p.drawRoundedRect(r, 4, 4)
            icon.paint(p, r.adjusted(4, 4, -4, -4))
        p.end()

    # ------------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802 - Qt 命名
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            for i, r in self._btn_rects.items():
                if r.contains(pos):
                    self._owner.revert_hunk(i)
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt 命名
        pos = event.position().toPoint()
        hover = -1
        for i, r in self._btn_rects.items():
            if r.contains(pos):
                hover = i
                break
        if hover != self._hover:
            self._hover = hover
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt 命名
        if self._hover != -1:
            self._hover = -1
            self.update()
        super().leaveEvent(event)


class _OverviewRuler(QWidget):
    """右缘 overview ruler：按 hunk 在新文档中的位置绘制变更刻度。

    插入 → success、删除 → danger、replace → warning（主题令牌色），
    透明自绘，随主题 / 文档 / 视图切换重绘。
    """

    def __init__(self, owner: "DiffEditor"):
        super().__init__(owner)
        self._owner = owner
        self.setFixedWidth(_RULER_W)
        self.setAutoFillBackground(False)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event):  # noqa: N802 - Qt 命名
        owner = self._owner
        total = max(1, len(owner._new_lines))
        h = self.height()
        if h <= 0 or not owner._hunks:
            return
        p = QPainter(self)
        p.setPen(Qt.NoPen)
        token = {"insert": "color.success", "delete": "color.danger",
                 "replace": "color.warning"}
        for hunk in owner._hunks:
            y0 = hunk.new_start / total * h
            lines = max(hunk.new_count, 1)
            rh = max(3.0, lines / total * h)
            c = QColor(T(token.get(hunk.kind, "color.warning")))
            p.setBrush(QBrush(c))
            p.drawRect(2, int(y0), self.width() - 4, int(rh))
        p.end()


class DiffEditor(QWidget):
    """行级 diff 对比控件（并排 / 内联 / 自动，CE_SPEC §4）。"""

    #: 当前 hunk 变化信号 ``(index, total)``，index 为 0-based
    hunk_changed = Signal(int, int)
    #: 某 hunk 经中央槽回滚箭头（或 ``revert_hunk``）回滚 ``(index)``
    hunk_reverted = Signal(int)
    #: 分批载入只在三栏文档、行号和高亮全部就绪后通知成功。
    load_finished = Signal()
    load_cancelled = Signal()
    load_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DiffEditor")
        self._loader = None
        self._mode = _VIEW_SIDE
        self._effective = _VIEW_SIDE
        self._auto_breakpoint = 900
        self._old_lines = []
        self._new_lines = []
        self._language = "plain"
        self._old_title = default_text("diff.old")
        self._new_title = default_text("diff.new")
        self._hunks = []
        self._current = -1
        self._adds = 0
        self._dels = 0
        self._syncing_scroll = False
        self._side_left_kinds = []   # 并排左栏每视图行类型
        self._side_right_kinds = []
        self._inline_kinds = []
        # 每视图行的真实文件行号（1-based；占位行为 None）——供 gutter
        # 行号 provider 显示与 VS Code 一致的原始行号
        self._side_left_labels = []
        self._side_right_labels = []
        self._inline_labels = []
        # 仅记录内联行对应的新文件行号。数字文本与符号在绘制或导出时生成。
        self._inline_right_labels = []
        # 字符级 diff：editor -> {块号: [(col_start, col_end, family)]}
        self._char_ranges = {}
        self._char_diff_enabled = True
        self._revert_enabled = True
        self._hatch_brush = None     # hatch 纹理画刷（按主题缓存）

        # -- 工具行 ------------------------------------------------------
        self._btn_prev = Button(size="sm", parent=self)
        self._btn_next = Button(size="sm", parent=self)
        bind_text(self._btn_prev, "diff.previous")
        bind_text(self._btn_next, "diff.next")
        self._btn_prev.clicked.connect(self.prev_hunk)
        self._btn_next.clicked.connect(self.next_hunk)
        self._hunk_label = QLabel(self)
        self._stats_label = QLabel(self)
        self._seg = SegmentedControl(size="sm", parent=self)
        self._seg.currentChanged.connect(self._on_seg_changed)

        bar = QHBoxLayout()
        bar.setContentsMargins(8, 6, 8, 6)
        bar.setSpacing(8)
        bar.addWidget(self._btn_prev)
        bar.addWidget(self._btn_next)
        bar.addWidget(self._hunk_label)
        bar.addWidget(self._stats_label)
        bar.addStretch(1)
        bar.addWidget(self._seg)

        # -- 并排页 ------------------------------------------------------
        self._ed_left = self._make_editor()
        self._ed_right = self._make_editor()
        self._title_left = QLabel()
        self._title_right = QLabel()
        self._badge_left = QLabel()
        self._badge_right = QLabel()
        # **必须带 parent**：不带 parent 的 QWidget 是顶层窗口，``QStackedLayout.
        # addWidget`` 显示它时会先以顶层窗口身份创建并上屏一帧，随后才被重新挂到
        # 父级下——多屏（尤其混合 DPI）下窗口管理器会把这一帧显出来，表现为
        # 「进入该页时闪出一个窗口又关掉」。实测该窗口 640x480、标题为空（默认）。
        self._side_page = QWidget(self)
        side_lay = QHBoxLayout(self._side_page)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.setSpacing(2)
        side_lay.addLayout(self._make_column(
            self._title_left, self._badge_left, self._ed_left), 1)
        # 中央槽（回滚箭头列，VS Code 并排 diff 样式）
        self._slot = _RevertSlot(self)
        side_lay.addWidget(self._slot)
        side_lay.addLayout(self._make_column(
            self._title_right, self._badge_right, self._ed_right), 1)

        # 占位区斜线阴影（hatch）：文本区视口叠加绘制钩子，与文本
        # 同一 paint pass 执行，滚动严格同步、无额外控件开销
        self._ed_left.set_paint_hook(
            lambda p, ta: self._paint_hatch(p, ta, self._side_left_kinds))
        self._ed_right.set_paint_hook(
            lambda p, ta: self._paint_hatch(p, ta, self._side_right_kinds))

        # 滚动同步
        self._ed_left.text_area().verticalScrollBar().valueChanged.connect(
            lambda v: self._sync_scroll(self._ed_left, self._ed_right, v))
        self._ed_right.text_area().verticalScrollBar().valueChanged.connect(
            lambda v: self._sync_scroll(self._ed_right, self._ed_left, v))

        # -- 内联页 ------------------------------------------------------
        self._ed_inline = self._make_editor()
        ta = self._ed_inline.text_area()
        self._prefix_overlay = _InlinePrefixOverlay(ta, self)
        ta.setViewportMargins(self._prefix_overlay.prefix_width(), 0, 0, 0)
        self._inline_page = QWidget(self)      # 同上：不带 parent 会先以顶层窗口上屏
        inline_lay = QVBoxLayout(self._inline_page)
        inline_lay.setContentsMargins(0, 0, 0, 0)
        inline_lay.setSpacing(0)
        inline_lay.addWidget(self._ed_inline, 1)

        # -- 总布局 ------------------------------------------------------
        self._stack = QStackedLayout()
        self._stack.addWidget(self._side_page)
        self._stack.addWidget(self._inline_page)

        # 右缘 overview ruler（变更刻度条）
        self._ruler = _OverviewRuler(self)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addLayout(self._stack, 1)
        row.addWidget(self._ruler)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(bar)
        root.addLayout(row, 1)

        ThemeManager.instance().theme_changed.connect(self._on_theme_changed)
        self._refresh_style()
        self._retranslate()
        watch(self)

    # ------------------------------------------------------------------
    # 构建辅助
    # ------------------------------------------------------------------
    def _make_editor(self) -> CodeEditor:
        ed = CodeEditor(self)
        ed.set_readonly(True)
        ed.set_minimap_visible(False)
        return ed

    def _make_column(self, title: QLabel, badge: QLabel,
                     editor: CodeEditor) -> QVBoxLayout:
        title.setObjectName("DiffColumnTitle")
        badge.setObjectName("DiffColumnBadge")
        head = QHBoxLayout()
        head.setContentsMargins(10, 4, 10, 4)
        head.setSpacing(8)
        head.addWidget(title)
        head.addWidget(badge)
        head.addStretch(1)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addLayout(head)
        col.addWidget(editor, 1)
        return col

    # ------------------------------------------------------------------
    # 公共 API（CE_SPEC §4 契约）
    # ------------------------------------------------------------------
    def set_documents(self, old_text: str, new_text: str,
                      language: str = "plain",
                      old_title: str = default_text("diff.old"),
                      new_title: str = default_text("diff.new")) -> None:
        """设置对比文档并重建 diff 视图（并排与内联两页均渲染）。"""
        self.cancel_load()
        self._old_lines = old_text.split("\n")
        self._new_lines = new_text.split("\n")
        self._language = language or "plain"
        self._old_title = old_title
        self._new_title = new_title
        self._stable_alignment = None
        self._rebuild()

    def set_documents_async(self, old_text: str, new_text: str,
                            language: str = "plain", old_title: str = default_text("diff.old"),
                            new_title: str = default_text("diff.new")) -> None:
        """分批准备两种视图。完成前可查看旧对比，再次提交会取消上次请求。"""
        if not isinstance(old_text, str) or not isinstance(new_text, str):
            raise TypeError("新旧文档必须为字符串")
        if not all(isinstance(value, str) for value in (language, old_title, new_title)):
            raise TypeError("语言和文档标题必须为字符串")
        if self._loader is None:
            self._loader = DocumentLoader(self)
        self.cancel_load()
        for ed in (self._ed_left, self._ed_right, self._ed_inline):
            ed.cancel_load()
        self._loader.start(self._prepare_documents(
            old_text, new_text, language or "plain", old_title, new_title))

    def is_loading(self) -> bool:
        """返回是否有正在准备或暂停的对比请求。"""
        return self._loader is not None and self._loader.pending()

    def cancel_load(self) -> bool:
        """取消尚未提交的对比，已显示的两种视图保持不变。"""
        if self._loader is None or not self._loader.discard():
            return False
        self.load_cancelled.emit()
        return True

    def _prepare_documents(self, old_text, new_text, language, old_title, new_title):
        old = old_text.split("\n")
        yield
        new = new_text.split("\n")
        yield
        ops = yield from _opcode_steps(old, new)
        hunks = build_hunks(old, new, opcodes=ops)
        stats = stats_from_opcodes(ops)
        yield
        left, right = yield from self._build_side(old, new, hunks)
        yield
        inline = yield from self._build_inline(old, new, hunks, left, right)
        yield
        prepared = []
        views = (self._ed_left, self._ed_right, self._ed_inline)
        try:
            for ed, column in zip(views, (left, right, inline)):
                draft = PreparedDocument(ed, language)
                prepared.append(draft)
                yield from draft.prepare(ed, column.text)
                column.text = ""
                draft.prepare_layout(ed)
                yield
            for ed, draft in zip(views, prepared):
                if draft.factory is not _engine_factory(language) or draft.tab_size != ed.tab_size():
                    raise RuntimeError("准备期间语言服务或制表宽度已改变，请重新载入")
            return (old, new, hunks, stats, language, old_title, new_title,
                    left, right, inline, prepared)
        except (Exception, GeneratorExit):
            for draft in prepared:
                draft.discard(self._loader)
            raise

    def _commit_loaded(self, ready):
        views = (self._ed_left, self._ed_right, self._ed_inline)
        languages = [ed.language() for ed in views]
        (self._old_lines, self._new_lines, self._hunks, (self._adds, self._dels),
         self._language, self._old_title, self._new_title,
         left, right, inline, prepared) = ready
        self._stable_alignment = None
        # 避免第一栏的内容通知让外部在三栏提交中途读到另外两栏的旧内容。
        with ExitStack() as stack:
            for ed in views:
                stack.enter_context(QSignalBlocker(ed))
            self._render_side(left, right)
            self._render_inline(inline)
            with ExitStack() as areas:
                for ed, draft in zip(views, prepared):
                    areas.enter_context(QSignalBlocker(ed.text_area()))
                    ed._adopt_document(draft, loader=self._loader)
            self._finish_rebuild()
        for ed, language in zip(views, languages):
            if language != self._language:
                ed.language_changed.emit(self._language)
            ed.text_edited.emit()
        self.load_finished.emit()

    def old_text(self) -> str:
        """当前旧（左）文档文本。"""
        return "\n".join(self._old_lines)

    def new_text(self) -> str:
        """当前新（右）文档文本（回滚后会更新）。"""
        return "\n".join(self._new_lines)

    def _rebuild(self, reverted=None, ops=None) -> None:
        """按当前 ``_old_lines`` / ``_new_lines`` 重建 diff 两视图。"""
        if ops is None:
            ops = diff_opcodes(self._old_lines, self._new_lines)
        hunks = build_hunks(self._old_lines, self._new_lines, opcodes=ops)
        self._adds, self._dels = stats_from_opcodes(ops)

        if reverted is None or not self._patch_reverted_rows(reverted, hunks):
            self._hunks = hunks
            left, right = _finish_steps(self._build_side(self._old_lines, self._new_lines, hunks))
            inline = _finish_steps(self._build_inline(self._old_lines, self._new_lines,
                                                       hunks, left, right))
            self._render_side(left, right)
            self._render_inline(inline)
            for editor, column in ((self._ed_left, left), (self._ed_right, right),
                                   (self._ed_inline, inline)):
                editor.set_language(self._language)
                editor.set_text(column.text)
        self._finish_rebuild()

    def _retranslate(self):
        # 只改视图文字，保留当前位置、回滚记录和三份文档。
        labels = [tr(self, "diff.side"), tr(self, "diff.inline"), tr(self, "diff.auto")]
        self._seg.set_items(labels, emit=False)
        index = {_VIEW_SIDE: 0, _VIEW_INLINE: 1, "auto": 2}[self._mode]
        self._seg.set_current(index, animate=False, emit=False)
        self._update_titles()
        self._update_hunk_label()

    def _update_titles(self):
        self._title_left.setText(resolve(self, self._old_title))
        self._title_right.setText(resolve(self, self._new_title))
        self._badge_left.setText(tr(self, "diff.removed", count=self._dels))
        self._badge_right.setText(tr(self, "diff.added", count=self._adds))
        self._stats_label.setText(tr(self, "diff.stats", added=self._adds, removed=self._dels))

    def _finish_rebuild(self):
        self._update_titles()

        self._view_versions = self._document_versions()
        self._refresh_backgrounds()
        self._apply_char_highlights()

        self._current = 0 if self._hunks else -1
        self._update_hunk_label()
        self._apply_effective_mode(scroll=False)
        if self._hunks:
            self._scroll_to_hunk(self._current)
        self._slot.update()
        self._ruler.update()

    # ------------------------------------------------------------------
    # hunk 回滚（VS Code 中央槽箭头）
    # ------------------------------------------------------------------
    def set_revert_enabled(self, on: bool) -> None:
        """是否启用中央槽回滚箭头（默认 True；仅并排模式有中央槽）。"""
        self._revert_enabled = bool(on)
        self._slot.setVisible(self._revert_enabled)
        self._slot.update()

    def revert_enabled(self) -> bool:
        return self._revert_enabled

    def revert_hunk(self, index: int) -> bool:
        """将右侧（新）文档第 ``index`` 个 hunk 恢复为左侧（旧）内容。

        重建 diff 视图并发射 ``hunk_reverted(index)``；index 越界返回
        ``False`` 且不发射信号。
        """
        if not (0 <= index < len(self._hunks)):
            return False
        self.cancel_load()
        hunk = self._hunks[index]
        ops = self._opcodes_after_revert(index)
        self._new_lines[hunk.new_start:hunk.new_end] = \
            self._old_lines[hunk.old_start:hunk.old_end]
        self._rebuild(reverted=index, ops=ops)
        self.hunk_reverted.emit(index)
        return True

    def _alignment_is_stable(self):
        """唯一行且全部共有行已匹配时，任一回滚只会按原顺序增加共有行。"""
        if len(set(self._old_lines)) != len(self._old_lines):
            return False
        new = set(self._new_lines)
        if len(new) != len(self._new_lines):
            return False
        # 已对齐的行在两份文档里都唯一，余下旧行若也出现在新文档，则有移动或歧义。
        return all(self._old_lines[i] not in new
                   for hunk in self._hunks for tag, a0, a1, _, _ in hunk.ops
                   if tag != "equal" for i in range(a0, a1))

    def _opcodes_after_revert(self, index):
        """匹配稳定时只平移后续操作。重复行或跨区移动交回完整匹配。"""
        count = len(self._old_lines)
        if len(self._hunks) == 1:
            return [("equal", 0, count, 0, count)]
        if self._stable_alignment is None:
            # 首次回滚才检查，后续只保留判定结果，不长期持有整份行索引。
            self._stable_alignment = self._alignment_is_stable()
        if not self._stable_alignment:
            return None
        undone = self._hunks[index]
        delta = undone.old_count - undone.new_count
        ops = []
        old, new = 0, 0
        for i, hunk in enumerate(self._hunks):
            if i == index:
                continue
            shift = delta if i > index else 0
            if old < hunk.old_start:
                ops.append(("equal", old, hunk.old_start, new, hunk.new_start + shift))
            ops.extend((tag, a0, a1, b0 + shift, b1 + shift)
                       for tag, a0, a1, b0, b1 in hunk.ops)
            old, new = hunk.old_end, hunk.new_end + shift
        if old < count:
            ops.append(("equal", old, count, new, new + count - old))
        return ops

    def _document_versions(self):
        """若调用方直接替换或编辑了任意只读视图，不能再按旧块号局部替换。"""
        versions = []
        for ed in (self._ed_left, self._ed_right, self._ed_inline):
            doc = ed.text_area().document()
            versions.append((doc, doc.revision()))
        return versions

    def _patch_reverted_rows(self, index, hunks) -> bool:
        """其余差异仍按原顺序配对时，仅将回滚块替换成一组相同行。"""
        if len(hunks) != len(self._hunks) - 1 or self._view_versions != self._document_versions():
            return False
        hunk = self._hunks[index]
        delta = hunk.old_count - hunk.new_count
        side = self._hunk_rows(index, False)
        inline = self._hunk_rows(index, True)
        if not side or not inline:
            return False
        # 重复行可能在回滚后重新配对。先核对每个原始操作，再改任何视图。
        for i, current in enumerate(hunks):
            after = i >= index
            previous = self._hunks[i + int(after)]
            shift = delta if after else 0
            if current.ops != [(tag, a0, a1, b0 + shift, b1 + shift)
                               for tag, a0, a1, b0, b1 in previous.ops]:
                return False
            current.side_line = previous.side_line + (hunk.old_count - len(side) if after else 0)
            current.inline_line = previous.inline_line + (hunk.old_count - len(inline) if after else 0)
        lines = self._old_lines[hunk.old_start:hunk.old_end]
        if any("\r" in line or "\u2029" in line for line in lines):
            return False
        views = ((self._ed_left, side, self._side_left_kinds),
                 (self._ed_right, side, self._side_right_kinds),
                 (self._ed_inline, inline, self._inline_kinds))
        for ed, _, kinds in views:
            area = ed.text_area()
            if (not area.isReadOnly() or area.blockCount() != len(kinds)
                    or ed.folded_lines() or ed.language() != self._language):
                return False

        self._hunks = hunks
        # 原地调整真实行号。左侧文件没有变化，后续仅新文件的行号需要平移。
        for rows, labels, right in ((side, self._side_left_labels, False),
                                    (side, self._side_right_labels, True),
                                    (inline, self._inline_labels, False),
                                    (inline, self._inline_right_labels, True)):
            first = hunk.new_start if right else hunk.old_start
            labels[rows.start:rows.stop] = range(first + 1, first + len(lines) + 1)
            if delta and right:
                tail = rows.start + len(lines)
                labels[tail:] = [n + delta if n is not None else None for n in labels[tail:]]
        for ed, rows, kinds in views:
            kinds[rows.start:rows.stop] = ["equal"] * len(lines)
            shift = len(lines) - len(rows)
            self._char_ranges[ed] = {
                (bn if bn < rows.start else bn + shift): segments
                for bn, segments in self._char_ranges[ed].items() if bn not in rows}
        if delta:
            # 内联单列行号只有插入行采用新文件列。
            for i in range(index, len(hunks)):
                for row in self._hunk_rows(i, True):
                    if self._inline_kinds[row] == "insert":
                        self._inline_labels[row] = self._inline_right_labels[row]
        self._bind_side_labels()
        self._bind_inline_labels()
        for ed, rows, _ in views:
            ed._replace_readonly_rows(rows, lines)
        self._prefix_overlay.update()
        return True

    def set_view_mode(self, mode: str) -> None:
        """设置视图模式：``"side-by-side"`` / ``"inline"`` / ``"auto"``。"""
        if mode not in (_VIEW_SIDE, _VIEW_INLINE, "auto"):
            raise ValueError(f"未知视图模式: {mode!r}")
        if mode == self._mode:
            return
        self._mode = mode
        seg_index = {_VIEW_SIDE: 0, _VIEW_INLINE: 1, "auto": 2}[mode]
        if self._seg.current() != seg_index:
            self._seg.set_current(seg_index, animate=False)
        self._apply_effective_mode(scroll=True)

    def view_mode(self) -> str:
        """实际生效的视图模式（auto 下按当前宽度求值）。"""
        if self._mode == "auto":
            return (_VIEW_INLINE if self.width() < self._auto_breakpoint
                    else _VIEW_SIDE)
        return self._mode

    def set_auto_breakpoint(self, px: int) -> None:
        """auto 模式宽度断点（px）：容器宽小于该值时切换为内联。"""
        self._auto_breakpoint = max(1, int(px))
        if self._mode == "auto":
            self._apply_effective_mode(scroll=True)

    def auto_breakpoint(self) -> int:
        return self._auto_breakpoint

    def hunk_count(self) -> int:
        return len(self._hunks)

    def current_hunk(self) -> int:
        """当前 hunk 下标（0-based；无 hunk 时 -1）。"""
        return self._current

    def next_hunk(self) -> None:
        """跳到下一个 hunk（循环回绕）。"""
        if self._hunks:
            self._scroll_to_hunk((self._current + 1) % len(self._hunks),
                                 emit=True)

    def prev_hunk(self) -> None:
        """跳到上一个 hunk（循环回绕）。"""
        if self._hunks:
            self._scroll_to_hunk((self._current - 1) % len(self._hunks),
                                 emit=True)

    # ------------------------------------------------------------------
    # 测试 / 调试辅助
    # ------------------------------------------------------------------
    def side_editors(self):
        """并排模式左右 ``(旧, 新)`` 两个 CodeEditor。"""
        return self._ed_left, self._ed_right

    def inline_editor(self) -> CodeEditor:
        return self._ed_inline

    def side_line_kinds(self):
        """并排两侧每视图行类型：equal/delete/insert/replace/placeholder。"""
        return list(self._side_left_kinds), list(self._side_right_kinds)

    def inline_line_kinds(self) -> list:
        """内联视图每行类型：equal/delete/insert。"""
        return list(self._inline_kinds)

    def inline_prefixes(self) -> list:
        """内联视图每行前缀字符（``"-"`` / ``"+"`` / ``" "``）。"""
        return [{"delete": "-", "insert": "+"}.get(k, " ")
                for k in self._inline_kinds]

    def side_line_labels(self):
        """并排两侧每视图行真实文件行号（1-based；占位行为 None）。"""
        return list(self._side_left_labels), list(self._side_right_labels)

    def inline_line_labels(self) -> list:
        """内联视图每行行号：删除 / equal 行=旧文件行号，插入行=新文件行号。"""
        return list(self._inline_labels)

    def inline_dual_labels(self) -> list:
        """内联视图双列行号：每行 ``(left, right, marker)``。

        equal 行 ``("旧号", "新号", None)``；删除行 ``("旧号−", None, "−")``；
        插入行 ``(None, "新号+", "+")``（VS Code 内联 diff 双列样式）。
        """
        return [self._dual_label(kind, label, right)
                for kind, label, right in zip(self._inline_kinds,
                                              self._inline_labels,
                                              self._inline_right_labels)]

    def set_char_diff_enabled(self, on: bool) -> None:
        """字符级 diff 高亮盒（replace 行对内变更字符段）开关，默认 True。"""
        self._char_diff_enabled = bool(on)
        self._apply_char_highlights()

    def char_diff_enabled(self) -> bool:
        return self._char_diff_enabled

    def set_overview_ruler_visible(self, on: bool) -> None:
        """右缘 overview ruler（变更刻度条）开关，默认 True。"""
        self._ruler.setVisible(bool(on))
        self._ruler.update()

    def overview_ruler_visible(self) -> bool:
        return self._ruler.isVisibleTo(self)

    def revert_slot(self) -> QWidget:
        """并排模式中央槽控件（回滚箭头列；测试 / 调试用）。"""
        return self._slot

    # ------------------------------------------------------------------
    # 渲染
    # ------------------------------------------------------------------
    @staticmethod
    def _labels_provider(labels):
        """由标签表构造行号 provider（越界返回 None，即不绘制）。"""
        def provider(display_line):
            if 1 <= display_line <= len(labels):
                return labels[display_line - 1]
            return None
        return provider

    @staticmethod
    def _marker_provider(kinds, mark_kinds, marker):
        """由行类型表构造行标记 provider（VS Code 并排符号列）。

        行类型属于 ``mark_kinds`` 时返回 ``marker``，否则 None。
        """
        def provider(display_line):
            if 1 <= display_line <= len(kinds) \
                    and kinds[display_line - 1] in mark_kinds:
                return marker
            return None
        return provider

    @staticmethod
    def _dual_label(kind, label, right):
        if kind == "delete":
            return (f"{label}−", None, "−")
        if kind == "insert":
            return (None, f"{label}+", "+")
        return (str(label), str(right), None)

    @staticmethod
    def _dual_provider(kinds, labels, right_labels):
        """只格式化 gutter 请求的行，越界返回 None。"""
        def provider(display_line):
            i = display_line - 1
            if 0 <= i < len(kinds):
                return DiffEditor._dual_label(kinds[i], labels[i], right_labels[i])
            return None
        return provider

    # ------------------------------------------------------------------
    # 占位区斜线阴影（hatch）
    # ------------------------------------------------------------------
    def _hatch_texture(self) -> QBrush:
        """hatch 纹理画刷：方向 / 的对角斜线，主题令牌色 ≈40% alpha。

        按主题缓存（theme_changed 时置 None 重建）。
        """
        if self._hatch_brush is None:
            s = _HATCH_TILE
            pm = QPixmap(s, s)
            pm.fill(Qt.transparent)
            pp = QPainter(pm)
            pp.setRenderHint(QPainter.Antialiasing, False)
            c = QColor(T("color.border.strong"))
            c.setAlpha(_HATCH_ALPHA)
            pp.setPen(QPen(c, 1))
            pp.drawLine(0, s - 1, s - 1, 0)   # "/" 方向
            pp.end()
            self._hatch_brush = QBrush(pm)
        return self._hatch_brush

    def _paint_hatch(self, p: QPainter, ta, kinds) -> None:
        """文本区视口叠加绘制：连续 placeholder 行合并为一块 hatch。

        在文本区同一 paint pass 内执行；画刷纹理锚定在文档坐标系
        （painter 平移 contentOffset），滚动时斜线与文本严格同步。
        占位行本身无文本、无行号（label provider 返回 None）。
        """
        if "placeholder" not in kinds:
            return
        offset = ta.contentOffset()
        vh = ta.viewport().height()
        width = ta.viewport().width() - offset.x()
        p.save()
        p.translate(offset.x(), offset.y())
        p.setPen(Qt.NoPen)
        p.setBrush(self._hatch_texture())
        block = ta.firstVisibleBlock()
        run_top = None
        run_bottom = 0.0
        while block.isValid():
            geo = ta.blockBoundingGeometry(block)  # 文档坐标
            top, height = geo.top(), geo.height()
            if top + offset.y() > vh:
                break
            bn = block.blockNumber()
            is_ph = block.isVisible() and 0 <= bn < len(kinds) \
                and kinds[bn] == "placeholder"
            if is_ph:
                if run_top is not None and abs(top - run_bottom) <= 1.0:
                    run_bottom = top + height
                else:
                    if run_top is not None:
                        p.drawRect(QRect(0, int(run_top), width,
                                         int(run_bottom - run_top)))
                    run_top, run_bottom = top, top + height
            elif run_top is not None:
                p.drawRect(QRect(0, int(run_top), width,
                                 int(run_bottom - run_top)))
                run_top = None
            block = block.next()
        if run_top is not None:
            p.drawRect(QRect(0, int(run_top), width,
                             int(run_bottom - run_top)))
        p.restore()

    # ------------------------------------------------------------------
    # 字符级 diff 高亮盒（加深底 + TextOutlineProperty 细边框）
    # ------------------------------------------------------------------
    @staticmethod
    def _char_format(family: str) -> QTextCharFormat:
        """变更字符段格式：背景比行底色加深一档 + 1px 细边框。

        颜色随行类型：删除侧 danger 系、插入侧 success 系。
        """
        token = "color.danger" if family == "delete" else "color.success"
        base = QColor(T(token))
        bg = QColor(base)
        bg.setAlpha(_CHAR_BG_ALPHA)
        fmt = QTextCharFormat()
        fmt.setBackground(QBrush(bg))
        fmt.setProperty(_TEXT_OUTLINE, QPen(base, 1))
        return fmt

    def _apply_char_highlights(self) -> None:
        """把缓存的字符级变更段写为 ``diff_char`` 自定义格式层。

        主题切换 / set_documents / 回滚后重刷；关闭开关时清空各层。
        """
        for editor, per_block in list(self._char_ranges.items()):
            try:
                rm = editor.region_manager()
            except RuntimeError:
                continue
            if not self._char_diff_enabled or not per_block:
                rm.set_region_formats("diff_char", [])
                continue
            doc = editor.text_area().document()
            items = []
            fmt_cache = {}
            for bn, segs in per_block.items():
                block = doc.findBlockByNumber(bn)
                if not block.isValid():
                    continue
                for c1, c2, family in segs:
                    if c2 <= c1:
                        continue
                    fmt = fmt_cache.get(family)
                    if fmt is None:
                        fmt = fmt_cache[family] = self._char_format(family)
                    items.append((block.position() + c1,
                                  block.position() + c2, fmt))
            rm.set_region_formats("diff_char", items)

    def _bind_side_labels(self) -> None:
        self._ed_left.set_line_label_provider(self._labels_provider(self._side_left_labels))
        self._ed_right.set_line_label_provider(self._labels_provider(self._side_right_labels))
        self._ed_left.set_line_marker_provider(
            self._marker_provider(self._side_left_kinds, ("delete", "replace"), "−"))
        self._ed_right.set_line_marker_provider(
            self._marker_provider(self._side_right_kinds, ("insert", "replace"), "+"))

    def _bind_inline_labels(self) -> None:
        self._ed_inline.set_line_label_provider(self._labels_provider(self._inline_labels))
        self._ed_inline.set_dual_line_labels(
            self._dual_provider(self._inline_kinds, self._inline_labels, self._inline_right_labels))

    @staticmethod
    def _build_side(old, new, hunks):
        """构建并排两侧文本（含占位空行）并填充行类型表 / 行号表。

        行号对齐 VS Code：左栏显示旧文件真实行号、右栏显示新文件
        真实行号，占位空行无行号。
        """
        left_lines, right_lines = [], []
        left_kinds, right_kinds = [], []
        left_labels, right_labels = [], []
        char_left, char_right = {}, {}   # bn -> [(c1, c2)] 字符级变更段
        prev_old = prev_new = 0

        def emit_equal(a0, a1, b0):
            count = a1 - a0
            left_lines.extend(old[a0:a1])
            right_lines.extend(new[b0:b0 + count])
            left_kinds.extend(["equal"] * count)
            right_kinds.extend(["equal"] * count)
            left_labels.extend(range(a0 + 1, a1 + 1))
            right_labels.extend(range(b0 + 1, b0 + count + 1))

        for i, hunk in enumerate(hunks):
            if i and i % 128 == 0:
                yield
            emit_equal(prev_old, hunk.old_start, prev_new)
            hunk.side_line = len(left_lines)
            for tag, a0, a1, b0, b1 in hunk.ops:
                if tag == "equal":  # 被合并吸收的小间隔
                    emit_equal(a0, a1, b0)
                elif tag == "delete":
                    for k in range(a1 - a0):
                        if k and k % 8192 == 0:
                            yield
                        left_lines.append(old[a0 + k])
                        right_lines.append("")
                        left_kinds.append("delete")
                        right_kinds.append("placeholder")
                        left_labels.append(a0 + k + 1)
                        right_labels.append(None)
                elif tag == "insert":
                    for k in range(b1 - b0):
                        if k and k % 8192 == 0:
                            yield
                        left_lines.append("")
                        right_lines.append(new[b0 + k])
                        left_kinds.append("placeholder")
                        right_kinds.append("insert")
                        left_labels.append(None)
                        right_labels.append(b0 + k + 1)
                else:  # replace：按相似度配对，余量补 delete / insert 占位
                    pairs = yield from _align_replace_rows(old[a0:a1], new[b0:b1], steps=True)
                    for k, (old_i, new_i) in enumerate(pairs):
                        if k and k % 128 == 0:
                            yield
                        bn = len(left_lines)
                        if old_i is not None:
                            left_lines.append(old[a0 + old_i])
                            left_kinds.append(
                                "replace" if new_i is not None else "delete")
                            left_labels.append(a0 + old_i + 1)
                        else:
                            left_lines.append("")
                            left_kinds.append("placeholder")
                            left_labels.append(None)
                        if new_i is not None:
                            right_lines.append(new[b0 + new_i])
                            right_kinds.append(
                                "replace" if old_i is not None else "insert")
                            right_labels.append(b0 + new_i + 1)
                        else:
                            right_lines.append("")
                            right_kinds.append("placeholder")
                            right_labels.append(None)
                        # 字符级 diff：只有真正配对的行才比较字符
                        if old_i is not None and new_i is not None:
                            segs_old, segs_new = _char_segments(
                                old[a0 + old_i], new[b0 + new_i])
                            if segs_old:
                                char_left[bn] = [(a, b, "delete") for a, b in segs_old]
                            if segs_new:
                                char_right[bn] = [(a, b, "insert") for a, b in segs_new]
            prev_old, prev_new = hunk.old_end, hunk.new_end
        emit_equal(prev_old, len(old), prev_new)

        return (_DiffColumn("\n".join(left_lines), left_kinds, left_labels, char_left),
                _DiffColumn("\n".join(right_lines), right_kinds, right_labels, char_right))

    @staticmethod
    def _build_inline(old, new, hunks, left_column, right_column):
        """构建内联视图文本（删除 / 插入按 diff 序穿插）与行类型表。

        行号对齐 VS Code 内联 diff：**双列行号**——左列 = 原始文件行号、
        右列 = 修改文件行号；插入行 = 左列空 + 右列 ``"N+"``（success 绿），
        删除行 = 左列 ``"N−"``（danger 红）+ 右列空，equal 行两列数字。
        ``_inline_labels``（单列，删除 / equal 取旧号、插入取新号）保留
        作兼容 API 与双列被清除时的回退。
        """
        lines, kinds, labels, right_labels = [], [], [], []
        # 并排视图已经确定了配对、占位和字符区间。内联视图只重排同一批行，
        # 不再进行第二次相似度匹配，也无需长期保存额外的差异模型。
        char_inline = {}
        left, right = left_column.labels, right_column.labels
        left_chars = left_column.chars
        right_chars = right_column.chars

        def emit_equal(a0, a1, b0):
            lines.extend(old[a0:a1])
            kinds.extend(["equal"] * (a1 - a0))
            labels.extend(range(a0 + 1, a1 + 1))
            right_labels.extend(range(b0 + 1, b0 + a1 - a0 + 1))

        prev_old = prev_new = 0
        for i, hunk in enumerate(hunks):
            if i and i % 4096 == 0:
                yield
            emit_equal(prev_old, hunk.old_start, prev_new)
            hunk.inline_line = len(lines)
            row = hunk.side_line
            prev_old, prev_new = hunk.old_start, hunk.new_start
            while prev_old < hunk.old_end or prev_new < hunk.new_end:
                if row > hunk.side_line and row % 8192 == 0:
                    yield
                a, b = left[row], right[row]
                if left_column.kinds[row] == "equal":
                    # 合并相邻差异块时夹在中间的未修改行只输出一次。
                    lines.append(old[a - 1])
                    kinds.append("equal")
                    labels.append(a)
                    right_labels.append(b)
                else:
                    if a is not None:
                        if row in left_chars:
                            char_inline[len(lines)] = left_chars[row]
                        lines.append(old[a - 1])
                        kinds.append("delete")
                        labels.append(a)
                        right_labels.append(None)
                    if b is not None:
                        if row in right_chars:
                            char_inline[len(lines)] = right_chars[row]
                        lines.append(new[b - 1])
                        kinds.append("insert")
                        labels.append(b)
                        right_labels.append(b)
                if a is not None:
                    prev_old = a
                if b is not None:
                    prev_new = b
                row += 1
        emit_equal(prev_old, len(old), prev_new)

        return _DiffColumn("\n".join(lines), kinds, labels, char_inline, right_labels)

    def _render_side(self, left, right) -> None:
        self._side_left_kinds = left.kinds
        self._side_right_kinds = right.kinds
        self._side_left_labels = left.labels
        self._side_right_labels = right.labels
        self._char_ranges[self._ed_left] = left.chars
        self._char_ranges[self._ed_right] = right.chars
        self._bind_side_labels()

    def _render_inline(self, inline) -> None:
        self._inline_kinds = inline.kinds
        self._inline_labels = inline.labels
        self._inline_right_labels = inline.right_labels
        self._char_ranges[self._ed_inline] = inline.chars
        self._bind_inline_labels()
        self._prefix_overlay.update()

    # ------------------------------------------------------------------
    # 行底色（RegionManager 自定义 ExtraSelections 层）
    # ------------------------------------------------------------------
    def _kind_color(self, kind: str):
        token = {
            "delete": "color.danger",
            "insert": "color.success",
            "replace": "color.warning",
        }.get(kind)
        if token is None:
            return None
        c = QColor(T(token))
        c.setAlpha(_BG_ALPHA)
        return c

    def _hunk_rows(self, index, inline):
        """以后一块起点和中间相同行数反推当前块的视图行区间，包含占位行。"""
        hunk = self._hunks[index]
        start = hunk.inline_line if inline else hunk.side_line
        if index + 1 < len(self._hunks):
            after = self._hunks[index + 1]
            end = after.inline_line if inline else after.side_line
            gap = after.old_start - hunk.old_end
        else:
            end = len(self._inline_kinds if inline else self._side_left_kinds)
            gap = len(self._old_lines) - hunk.old_end
        return range(start, end - gap)

    def _refresh_backgrounds(self) -> None:
        self._set_line_backgrounds(self._ed_left, self._side_left_kinds, "danger")
        self._set_line_backgrounds(self._ed_right, self._side_right_kinds, "success")
        self._set_line_backgrounds(self._ed_inline, self._inline_kinds)

    def _set_line_backgrounds(self, editor: CodeEditor, kinds,
                              replace_family: str = None) -> None:
        """按行类型表着行底色（ExtraSelections 自定义层）。

        ``replace_family``：并排模式 replace 配对行的用色家族——VS Code
        中左栏（旧）用 danger 系、右栏（新）用 success 系；缺省
        ``None`` 保持 warning（内联视图不产生 replace 行，不受影响）。

        为什么不用 QTextBlockFormat：大 diff 下一次 setBlockFormat 覆盖
        上万行会触发整篇重排（实测 5k 对行约 1.8 s）；ExtraSelections
        10k 条约 100 ms，且不会改动文档内容。
        """
        doc = editor.text_area().document()
        fmt_cache = {}

        def fmt_for(color) -> QTextCharFormat:
            key = color.rgba()
            fmt = fmt_cache.get(key)
            if fmt is None:
                fmt = QTextCharFormat()
                fmt.setBackground(QBrush(color))
                fmt.setProperty(QTextFormat.FullWidthSelection, True)
                fmt_cache[key] = fmt
            return fmt

        items = []

        def flush(run_start: int, run_end: int, color) -> None:
            first = doc.findBlockByNumber(run_start)
            last = doc.findBlockByNumber(run_end)
            if not first.isValid() or not last.isValid():
                return
            if run_start == run_end:
                # 单行必须用空光标选区：跨行文本选区在 Qt 中只覆盖文字，
                # 不会铺满整行。
                items.append((first.position(), first.position(),
                              fmt_for(color)))
            else:
                # 多行同色 run 用一个跨行选区；FullWidthSelection 会逐行
                # 铺满，减少大 diff 的 ExtraSelection 数量。
                items.append((first.position(),
                              last.position() + last.length() - 1,
                              fmt_for(color)))

        colors = {kind: self._kind_color(kind) for kind in ("delete", "insert", "replace")}
        if replace_family:
            color = QColor(T(f"color.{replace_family}"))
            color.setAlpha(_BG_ALPHA)
            colors["replace"] = color
        run_start = run_end = None
        run_color = None
        # 块外都是未修改行。块内仍需跳过合并进来的相同行与占位行。
        inline = editor is self._ed_inline
        rows = (row for i in range(len(self._hunks)) for row in self._hunk_rows(i, inline))
        for bn in rows:
            color = colors.get(kinds[bn])
            if color is None:
                if run_start is not None:
                    flush(run_start, run_end, run_color)
                    run_start = run_end = None
                continue
            if run_start is None:
                run_start = run_end = bn
                run_color = color
            elif bn == run_end + 1 and color.rgba() == run_color.rgba():
                run_end = bn
            else:
                flush(run_start, run_end, run_color)
                run_start = run_end = bn
                run_color = color
        if run_start is not None:
            flush(run_start, run_end, run_color)
        editor.region_manager().set_region_formats("diff_bg", items)

    # ------------------------------------------------------------------
    # 滚动同步 / hunk 导航
    # ------------------------------------------------------------------
    def _sync_scroll(self, src: CodeEditor, dst: CodeEditor,
                     value: int) -> None:
        if self._syncing_scroll:
            return
        self._syncing_scroll = True
        try:
            dst.text_area().verticalScrollBar().setValue(value)
        finally:
            self._syncing_scroll = False

    def _scroll_editor_to_line(self, editor: CodeEditor, line0: int) -> None:
        ta = editor.text_area()
        block = ta.document().findBlockByNumber(max(0, line0))
        if not block.isValid():
            return
        cur = ta.textCursor()
        cur.setPosition(block.position())
        ta.setTextCursor(cur)
        ta.centerCursor()

    def _scroll_to_hunk(self, index: int, emit: bool = False) -> None:
        if not (0 <= index < len(self._hunks)):
            return
        self._current = index
        hunk = self._hunks[index]
        if self._effective == _VIEW_SIDE:
            self._scroll_editor_to_line(self._ed_left, hunk.side_line)
            self._scroll_editor_to_line(self._ed_right, hunk.side_line)
        else:
            self._scroll_editor_to_line(self._ed_inline, hunk.inline_line)
        self._update_hunk_label()
        if emit:
            self.hunk_changed.emit(index, len(self._hunks))

    def _update_hunk_label(self) -> None:
        total = len(self._hunks)
        self._hunk_label.setText(tr(self, "diff.count", current=self._current + 1 if total else 0,
                                    total=total))

    # ------------------------------------------------------------------
    # 模式切换
    # ------------------------------------------------------------------
    def _on_seg_changed(self, index: int) -> None:
        inv = {0: _VIEW_SIDE, 1: _VIEW_INLINE, 2: "auto"}
        self.set_view_mode(inv.get(index, _VIEW_SIDE))

    def _apply_effective_mode(self, scroll: bool) -> None:
        eff = self.view_mode()
        changed = eff != self._effective
        self._effective = eff
        self._stack.setCurrentWidget(
            self._side_page if eff == _VIEW_SIDE else self._inline_page)
        if scroll and self._hunks and self._current >= 0:
            # 平滑切换：保持当前 hunk 定位
            self._scroll_to_hunk(self._current)
        elif changed and self._hunks and self._current >= 0:
            self._scroll_to_hunk(self._current)

    def resizeEvent(self, event):  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        if self._mode == "auto":
            # 只在模式真正切换时滚动到当前 hunk；纯 resize 不打断用户滚动。
            self._apply_effective_mode(scroll=False)

    # ------------------------------------------------------------------
    # 主题
    # ------------------------------------------------------------------
    def _on_theme_changed(self, _mode: str) -> None:
        if defer_update(self._on_theme_changed, _mode):
            return
        try:
            self._refresh_style()
        except RuntimeError:
            return  # 控件已销毁
        # 行底色按新令牌重刷
        self._refresh_backgrounds()
        # hatch 纹理 / 字符级高亮盒 / 中央槽 / ruler 按新令牌重绘
        self._hatch_brush = None
        self._apply_char_highlights()
        self._prefix_overlay.update()
        self._slot.update()
        self._ruler.update()
        for ed in (self._ed_left, self._ed_right, self._ed_inline):
            ed.text_area().viewport().update()
            ed.gutter().update()

    def _refresh_style(self) -> None:
        self.setStyleSheet(
            "#DiffEditor {"
            f"background: {T('color.bg.elevated')};"
            "}"
            "#DiffColumnTitle {"
            f"color: {T('color.text.primary')};"
            "font-weight: 600;"
            "background: transparent;"
            "}"
            "#DiffColumnBadge {"
            f"color: {T('color.text.secondary')};"
            "background: transparent;"
            "}"
        )
        self._badge_left.setStyleSheet(
            f"color: {T('color.danger')}; background: transparent;")
        self._badge_right.setStyleSheet(
            f"color: {T('color.success')}; background: transparent;")
        self._hunk_label.setStyleSheet(
            f"color: {T('color.text.primary')}; background: transparent;")
        self._stats_label.setStyleSheet(
            f"color: {T('color.text.secondary')}; background: transparent;")
