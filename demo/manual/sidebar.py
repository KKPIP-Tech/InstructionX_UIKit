# -*- coding: utf-8 -*-
"""手册导航，检索不创建示例，折叠状态在搜索前后保留。"""

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QSizePolicy,
    QWidget,
)

from InstructionX_UIKit.theme import T, ThemeManager, set_property
from InstructionX_UIKit.tokens import TokenState

from ..pages import EXP_SUFFIX, NAV, NEW_COMPONENTS
from ..instruments.catalog import INSTRUMENT_ALIASES
from .catalog import groups, sections
from .search import find_symbols, normalized
from .primitives import Link, Rule, column, icon, ink, label


_NEW = ("新增", "本轮新增", "新增组件")
_ALIASES = {
    "export_panel": ("AV24", "输出预设", "任务队列", "导出视频",),
    "channel_matrix": ("AV11", "声道发送", "通道路由", "混音",),
    "loudness_history": ("AV10", "LUFS", "真峰值", "响度范围", "响度复测",),
    "spectrum_analyzer": ("AV09", "FFT", "频谱分析", "瀑布图",),
    "spatial_audio_panner": ("AV07", "7.1.4", "空间点位", "扬声器", "声对象",),
    "effect_browser": ("AV21", "转场", "特效",),
    "color_inspector": ("AV23", "色轮", "LUT", "亮度曲线", "曝光",),
    "video_scopes": ("AV05", "亮度波形", "矢量示波", "直方图", "RGB",),
    "media_workbench": ("媒体工作台", "综合工作台", "海岸短片", "剪辑", "MediaWorkbench"),
    "caption_editor": ("AV18", "AV22", "字幕", "双语校对", "转写",),
    "keyframe_editor": ("AV16", "曲线", "贝塞尔", "关键帧",),
    "audio_level_meter": ("AV06", "峰值", "RMS", "电平", "削波",),
    "media_bin": ("AV19", "素材", "分箱", "取段", "导入", "代理",),
    "filmstrip": ("AV12", "取段", "缩略图", "胶片",),
    "audio_waveform": ("AV08", "过零", "波形选区",),
    "media_timeline": ("AV13", "AV14", "AV17", "时间标尺", "轨道", "标记", "标记审阅", "批注",),
    "media_transport": ("AV15", "播放", "定位", "逐帧",),
    "clip_inspector": ("AV20", "参数", "属性检查器", "混合值", "批量修改",),
    "video_viewer": ("AV01", "AV02", "AV03", "AV04", "双帧对比", "划像", "构图", "裁切变换", "蒙版", "钢笔", "MaskEditor", "实时视频预览", "VideoPreview", "取点", "像素", "媒体组件"),
    **INSTRUMENT_ALIASES,
    "showcase_workbench": ("宣传片", "00:33", "组件预览", "Workspace", "ComponentWorkbench"),
    "medical_waveform": ("W01", "多通道", "生理波形", "滚动", "扫线"),
    "medical_ecg": ("W02", "ECG", "心电图", "十二导联", "心电纸"),
    "medical_caliper": ("W03", "双游标", "卡尺", "幅值差",),
    "medical_elements": ("X01", "DICOM", "标签树", "元素",),
    "medical_series": ("I02", "序列", "缩略图",),
    "medical_image": ("I01", "DenPAR", "高清牙片", "ImSURE", "鲨鱼", "全身 CT", "医学影像", "调窗", "探针",),
    "medical_orientation": ("A02", "镜像", "标尺", "方向",),
    "medical_window_level": ("I03", "窗宽", "窗位", "灰阶", "直方图",),
    "medical_annotations": ("A03", "ROI", "标注", "测距", "角度", "椭圆",),
    "medical_mpr": ("V01", "MPR", "重建", "斜切", "正交", "厚层",),
    "medical_crosshair": ("A01", "十字线", "定位", "联动", "体素",),
    "medical_volume": ("V02", "动物", "鲨鱼全身", "三维", "体绘制", "MIP", "MinIP", "投影", "裁剪",),
    "medical_mesh": ("D02", "L04", "STL", "PLY", "OBJ", "网格", "口扫", "点云",),
    "medical_surface_measure": ("D03", "曲面距离", "表面路径", "锚点", "剖面", "口扫", "STL",),
    "medical_odontogram": ("D01", "FDI", "牙列", "牙面", "乳牙", "恒牙", "DenPAR",),
    "medical_patient_banner": ("H01", "遮蔽", "就诊摘要", "MIMIC-IV",),
    "medical_call_tile": ("H06", "L06", "呼叫", "通话", "失联", "远呼",),
    "medical_frame_navigator": ("I04", "轴位视频", "高清", "0.1 mm", "100 微米", "空间层", "MP4", "DICOM 视频", "动态序列", "区间循环", "逐帧", "多回波",),
    "medical_dimension_selector": ("I05", "回波", "时相", "扩散", "维度组合",),
    "medical_transfer_function": ("V03", "颜色", "不透明度", "直方图",),
    "medical_fusion": ("V04", "局部透镜", "配准", "棋盘格", "叠色",),
    "medical_segmentation": ("A04", "DICOM SEG", "标签", "笔刷", "掩膜",),
    "medical_landmarks": ("A05", "残差", "映射", "配准",),
    "medical_report": ("A06", "DICOM SR", "TID 1500", "SEG", "测量组", "源图像", "跟踪标识",),
    "medical_dental_grid": ("D04", "牙位", "口内片", "全景片", "DX", "CR", "投照",),
    "medical_electrodes": ("W04", "电极", "阻抗", "EEG", "接触质量",),
    "medical_metric": ("W05", "监护", "读数", "趋势", "生命体征",),
    "medical_clinical_edit": ("H02", "原文", "比较符", "单位", "精度", "定性",),
    "medical_results": ("H03", "检验", "旗标", "结果表", "结果",),
    "medical_reference_band": ("H04", "标尺", "参考区间", "开闭端点",),
    "medical_bed": ("H05", "床位", "关联", "占用", "跳号",),
    "medical_web_parts": ("X02", "QIDO-RS", "WADO-RS", "STOW-RS", "分段", "回执", "帧",),
    "medical_hl7": ("X03", "ER7", "Z 段", "HL7 v2", "ORU", "ACK", "分量",),
    "medical_fhir": ("X04", "R4", "Bundle", "JSON", "XML", "本地引用",),
    "medical_wst": ("X05", "分册", "WS/T 846", "XML", "本地扩展",),
    "medical_vendor": ("X06", "厂商", "映射", "Private Creator", "授权", "固件",),
    "medical_curved": ("V05", "牙弓", "CBCT", "曲面展开", "横断面", "CPR",),
    "medical_periodontal": ("D05", "双期对照", "位点", "牙周探诊", "PD",),
    "medical_body_site": ("H07", "表面", "患者左右", "部位", "侧别", "标记",),
    "medical_sources": ("PTB-XL", "PhysioNet", "WFDB", "示例数据", "数据下载"),
    "hold_to_button": ("hold to", "hold to delete", "007", "长按确认", "长按删除"),
    "trace_waterfall": ("009", "调用链", "瀑布图"),
    "attachment_composer": ("010", "附件输入", "附件编辑器"),
    "dot_flow": ("006", "点阵进度", "步骤流"),
    "line_primitive": ("QRhi 折线图元", "图表与图元", "折线原型"),
    "charts": ("图表与图元", "图表图鉴", "图鉴", "Chart Atlas",),
    "blueprint": ("蓝图", "蓝图编辑器", "节点编辑器"),
    "i18n": ("翻译", "界面文字", "本地化", "internationalization", "localization"),
    "tooltip": ("Tooltip",),
}


_MEDIA_CODES = {"m" + term[2:]: term.casefold() for aliases in _ALIASES.values()
                for term in aliases if term.startswith("AV") and term[2:].isdigit()}


class _Entry(QAbstractButton):
    """保留完整的可访问名称，首选在一行里并列类名与中文释义。"""

    requested = Signal(str)

    def __init__(self, parent, item, original):
        super().__init__(parent)
        self._page_key = item.key
        self.match = None
        self.topic = item
        self._name = item.title if item.group == "layouts" or not item.name else item.name
        self._subtitle = item.title if item.title != self._name else ""
        self._stacked = False
        self._active = False
        self.setText(item.label)
        self.setToolTip(item.label + "\n" + item.summary)
        self.setAccessibleName(item.label)
        self.setAccessibleDescription(item.summary)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(T("layout.nav.row_h"))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._aliases = tuple(normalized(s) for s in (
            item.name, item.title, item.key, original, item.label, *_ALIASES.get(item.key, ()),
        ) if s)
        self.clicked.connect(self._choose)

    def show_match(self, match):
        if self.match == match:
            return
        self.match = match
        text = self.topic.label
        if match:
            text += " · " + match.caption
        self.setAccessibleName(text)
        self.setToolTip(text + "\n" + self.topic.summary)
        self._sync_height()
        self.update()

    def _sync_height(self):
        # 一律按选中时的字重预留空间，切换选中项不会推动相邻条目。
        lines = 1 + self._stacked + bool(self.match)
        height = T(("layout.nav.row_h", "space.12", "space.16")[lines - 1])
        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._subtitle and event.oldSize().width() != self.width():
            ts = TokenState.instance()
            needed = (QFontMetrics(ts.font("md", "semibold"), self).horizontalAdvance(self._name)
                      + T("space.2") + QFontMetrics(ts.font("sm"), self).horizontalAdvance(self._subtitle))
            self._stacked = needed > self.width() - T("layout.nav.pad_x") - T("space.2")
            self._sync_height()

    def _choose(self):
        self.requested.emit(self._page_key)

    def set_active(self, active):
        if self._active != active:
            self._active = active
            self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        selected = self._active or self.isDown()
        if selected or self.underMouse() or self.hasFocus():
            p.setPen(QPen(ink("focus")) if self.hasFocus() else Qt.NoPen)
            p.setBrush(ink("primary.subtle" if selected else "bg.muted"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1),
                              T("radius.md"), T("radius.md"))
        rect = self.rect().adjusted(T("layout.nav.pad_x"), 0, -T("space.2"), 0)
        lines = 1 + self._stacked + bool(self.match)
        rect.setHeight(self.height() // lines)
        ts = TokenState.instance()
        align = Qt.AlignVCenter | Qt.AlignLeft
        p.setFont(ts.font("md", "semibold" if selected else "regular"))
        p.setPen(ink("primary" if selected else "text.primary"))
        p.drawText(rect, align, p.fontMetrics().elidedText(self._name, Qt.ElideRight, rect.width()))
        if self._subtitle:
            subtitle = (rect.translated(0, rect.height()) if self._stacked else
                        rect.adjusted(p.fontMetrics().horizontalAdvance(self._name) + T("space.2"), 0, 0, 0))
            p.setPen(ink("primary" if selected else "text.tertiary"))
            p.setFont(ts.font("sm"))
            p.drawText(subtitle, align, p.fontMetrics().elidedText(self._subtitle, Qt.ElideRight, subtitle.width()))
        if self.match:
            p.setPen(ink("primary"))
            p.setFont(ts.font("sm", "medium"))
            hint = p.fontMetrics().elidedText(self.match.caption, Qt.ElideRight, rect.width())
            p.drawText(rect.translated(0, self.height() - rect.height()), align, hint)
        p.end()


class _Header(QWidget):
    """展开箭头和分类页入口互相独立。"""

    fold_requested = Signal(str)
    navigate_requested = Signal(str)

    def __init__(self, parent, group):
        super().__init__(parent)
        self.group = group
        row = QHBoxLayout(self)
        row.setSpacing(0)
        row.setContentsMargins(0, T("space.05"), 0, T("space.05"))
        wrap = ""
        if group.title.endswith(EXP_SUFFIX):
            wrap = "HIS" if group.key == "medical" else EXP_SUFFIX
        self.link = Link(group.title, group.route, self, symbol=group.icon, tone="text.primary",
                         pad="space.2", scale="md", weight="medium", wrap_before=wrap)
        self.link.setCheckable(True)
        self.link.requested.connect(self.navigate_requested)
        row.addWidget(self.link, 1)
        self.fold = Link("", group.key, self, symbol="nav-arrow-right", pad="space.2")
        self.fold.requested.connect(self.fold_requested)
        row.addWidget(self.fold)
        self.set_open(False)

    def set_open(self, expanded):
        self.fold.symbol = "nav-arrow-down" if expanded else "nav-arrow-right"
        verb = "收起" if expanded else "展开"
        name = f"{verb}{self.group.title}（{len(self.group.topics)}）"
        self.fold.setAccessibleName(name)
        self.fold.setToolTip(name)
        self.fold.update()


class _Entries(QWidget):
    """侧栏底色由一层绘制，换肤无需重设所有导航项的局部样式表。"""

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(event.rect(), ink("bg.subtle"))
        painter.end()


class Sidebar(QFrame):
    """分类树、按名称筛选和键盘定位。"""

    navigate_requested = Signal(str)
    location_requested = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(T("layout.sidebar.w"))
        set_property(self, "role", "sidebar")
        self._items = {}
        self._categories = []
        self._category_matches = {}
        self._headers = {}
        self._expanded = set()
        self._current = None
        self._pending = None
        self._reveal_timer = QTimer(self, singleShot=True)
        self._reveal_timer.timeout.connect(self._ensure_visible)
        self._results = []
        root = column(self, "space.0")
        root.addWidget(self._make_search())
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFocusPolicy(Qt.NoFocus)
        self._content = _Entries(self._scroll)
        self._list = column(self._content, "space.0")
        pad = T("layout.nav.pad_x")
        self._list.setContentsMargins(pad, T("space.1"), pad, T("space.5"))
        self._scroll.setWidget(self._content)
        self._scroll.viewport().setAutoFillBackground(False)
        self._content.setAutoFillBackground(False)
        root.addWidget(self._scroll, 1)
        self._shortcuts = {}
        for key, title, symbol in (("home", "手册首页", "open-book"), ("start", "快速开始", "play")):
            link = Link(title, key, self._content, symbol=symbol, tone="text.primary",
                        pad="space.2", scale="md", weight="medium")
            link.setCheckable(True)
            link.requested.connect(self.navigate_requested)
            self._shortcuts[key] = link
            self._list.addWidget(link)
        self._list.addSpacing(T("space.2"))
        self._rule = Rule(self._content)
        self._list.addWidget(self._rule)
        self._list.addSpacing(T("space.2"))
        titles = {key: title for _, _, pages in NAV for key, title, _ in pages}
        experimental = set()
        for group in groups().values():
            keys = frozenset(item.key for item in group.topics)
            # 单页分类有时与组件共用同一英文键，保留原有页名直达行为。
            terms = [group.title]
            if group.title.endswith(EXP_SUFFIX):
                terms.append(group.title.removesuffix(EXP_SUFFIX))
                experimental.update(keys)
            if group.key not in keys:
                terms.append(group.key)
            if group.key == "advanced":
                terms.append("Advanced Components")
            if group.key == "medical":
                terms.extend(("医疗", "HIS", "HIS系统", "医疗数据"))
            if group.key in {"advanced", "advanced_media", "flight_instruments"}:
                for key, title, items in sections(group):
                    match = (f"{group.route}#{key}", frozenset(item.key for item in items))
                    for term in (key, title):
                        self._category_matches[normalized(term)] = match
            for term in terms:
                self._category_matches[normalized(term)] = (group.route, keys)
            header = _Header(self._content, group)
            header.navigate_requested.connect(self._show_group)
            header.fold_requested.connect(self._toggle)
            self._list.addWidget(header)
            self._headers[group.key] = header
            items = []
            for topic in group.topics:
                entry = _Entry(self._content, topic, titles[topic.key])
                entry.requested.connect(self._open_topic)
                entry.installEventFilter(self)
                entry.hide()
                self._list.addWidget(entry)
                items.append(entry)
                self._items[topic.key] = entry
            self._categories.append((header, group.title, items))
        self._experimental = frozenset(experimental)
        self._empty = label(self._content, "没有匹配的条目", "md", role="tertiary")
        self._empty.hide()
        self._list.addWidget(self._empty)
        self._list.addStretch(1)
        ThemeManager.instance().theme_changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        self._search_icon.setIcon(icon("search", T("space.4"), "text.tertiary"))
        self._content.update()

    def _make_search(self):
        host = QWidget(self)
        layout = column(host, "space.2")
        pad = T("layout.gutter")
        layout.setContentsMargins(pad, T("space.4"), pad, T("space.1"))
        edit = self._search = QLineEdit(host)
        edit.setPlaceholderText("搜索分类、组件或接口")
        edit.setAccessibleName("搜索手册，回车打开结果")
        edit.setClearButtonEnabled(True)
        edit.setFocusPolicy(Qt.ClickFocus)
        edit.installEventFilter(self)
        self._search_icon = edit.addAction(icon("search", T("space.4")), QLineEdit.LeadingPosition)
        edit.textChanged.connect(self._filter)
        edit.returnPressed.connect(self.select_first)
        layout.addWidget(edit)
        # 共用一行，清空搜索时两个控件短暂同时可见也不会挤动目录。
        row = QHBoxLayout()
        row.setSpacing(T("space.1"))
        row.addStretch()
        self._fold_all = Link("全部展开", parent=host, scale="sm", height="layout.control.h.sm",
                              tone="text.secondary")
        self._fold_all.clicked.connect(self._toggle_all)
        row.addWidget(self._fold_all)
        self._count = label(host, "", "sm", role="tertiary")
        self._count.setMinimumHeight(self._fold_all.height())
        self._count.hide()
        row.addWidget(self._count)
        layout.addLayout(row)
        return host

    def _toggle_all(self):
        self._expanded = set() if self._expanded else set(groups())
        self._filter(self._search.text())

    def _toggle(self, group):
        self._expanded.symmetric_difference_update((group,))
        self._filter(self._search.text(), reset=False)
        self._scroll.ensureWidgetVisible(self._headers[group])

    def _show_group(self, route):
        self.expand(route.split("/", 1)[1])
        self.navigate_requested.emit(route)

    def expand(self, key):
        if key not in self._expanded:
            self._expanded.add(key)
            self._filter(self._search.text(), reset=False)

    def reveal(self, page):
        """从外部链接或键盘导航定位条目，保留可见的搜索上下文。"""
        item = self._items[page]
        if item.isHidden() and self._search.text():
            self._search.clear()
        self.expand(item.topic.group)
        self._scroll_to(item)

    def _scroll_to(self, item):
        self._pending = item
        self._list.activate()
        self._ensure_visible()
        self._reveal_timer.start(0)

    def _ensure_visible(self):
        if self._pending is not None and not self._pending.isHidden():
            self._scroll.ensureWidgetVisible(self._pending, 0, T("space.6"))

    def _search_key(self, query):
        value = normalized(query)
        # 航行仪表沿用全局 M 编号。媒体页内兼容 M 简写，AV 在任意页面直达媒体。
        current = self._items.get(self._current)
        if (self._current == "group/advanced_media" or
                current is not None and current.topic.group == "advanced_media"):
            return _MEDIA_CODES.get(value, value)
        return value

    def _filter(self, text, *, reset=True):
        query = text.strip().casefold()
        value = self._search_key(query)
        by_release = query in _NEW
        action = "全部收起" if self._expanded else "全部展开"
        self._fold_all.setText(action)
        self._fold_all.setAccessibleName(action)
        self._fold_all.setVisible(not query)
        self._count.setVisible(bool(query))
        self._rule.setVisible(not query)
        for link in self._shortcuts.values():
            link.setVisible(not query or query in link.text())
        # 分类名和分区名精确命中时不启动 API 索引，也不混入同名成员。
        _, category = self._category_matches.get(value, (None, None))
        if value in {"exp", "实验性", "experimental"}:
            category = self._experimental
        matches = find_symbols(value) if value and not by_release and category is None else {}
        exact_instrument = any(value in self._items[key]._aliases for key in INSTRUMENT_ALIASES)
        if any(value in item._aliases for item in self._items.values()):
            # 同时保留 Tree 与图表 tree 等同名的精确结果。
            matches = {key: hit for key, hit in matches.items()
                       if hit.score == 0 and hit.location.startswith("example/")}
        hits = []
        for header, title, items in self._categories:
            open_group = header.group.key in self._expanded
            group_hit = bool(query) and not by_release and query in title.casefold()
            matched = []
            for item in items:
                if not query:
                    show = open_group
                elif by_release:
                    show = item._page_key in NEW_COMPONENTS
                elif category is not None:
                    show = item._page_key in category
                else:
                    show = (value in item._aliases) if exact_instrument else (
                        group_hit or bool(value and any(value in a for a in item._aliases))
                    )
                match = matches.get(item._page_key) if not show else None
                item.show_match(match)
                show = show or match is not None
                item.setVisible(show)
                if show:
                    matched.append(item)
            hits.extend(matched)
            header.setVisible(not query or bool(matched))
            header.fold.setVisible(not query)
            header.set_open(open_group)
        self._results = hits
        self._empty.setVisible(bool(query) and not hits and all(
            shortcut.isHidden() for shortcut in self._shortcuts.values()))
        self._count.setText(f"{len(hits)} 个条目")
        if reset:
            self._reveal_timer.stop()
            self._pending = None
            self._scroll.verticalScrollBar().setValue(0)

    def set_active(self, page):
        self._current = page
        if page not in self._items:
            self._search.clear()
        for key, link in self._shortcuts.items():
            link.setChecked(page == key)
        for header in self._headers.values():
            header.link.setChecked(page == header.group.route)
        for key, item in self._items.items():
            item.set_active(key == page)
        if page in self._items:
            self.reveal(page)
        elif page.startswith("group/"):
            key = page.split("/", 1)[1]
            self.expand(key)
            self._scroll_to(self._headers[key])
        elif page in self._shortcuts:
            self._reveal_timer.stop()
            self._scroll.verticalScrollBar().setValue(0)

    def _open_topic(self, key):
        match = self._items[key].match
        if match is not None:
            self.location_requested.emit(key, match.location)
        else:
            self.navigate_requested.emit(key)

    def select_first(self):
        query = self._search.text().strip()
        if query:
            for key, link in self._shortcuts.items():
                if not link.isHidden():
                    self.navigate_requested.emit(key)
                    return
        if self._results:
            exact = self._search_key(query)
            if hit := self._category_matches.get(exact):
                self.navigate_requested.emit(hit[0])
                return
            item = min(self._results, key=lambda i: -2 if exact in i._aliases else (
                i.match.score if i.match else 0.5))
            self._open_topic(item._page_key)
        elif not query:
            self.navigate_requested.emit("home")

    def eventFilter(self, watched, event):
        if watched is self._search and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self._search.clear()
                if self._current in self._items:
                    self.reveal(self._current)
                return True
            if event.key() in (Qt.Key_Up, Qt.Key_Down) and self._results:
                item = self._results[0 if event.key() == Qt.Key_Down else -1]
                item.setFocus(Qt.TabFocusReason)
                self._scroll.ensureWidgetVisible(item)
                return True
        if isinstance(watched, _Entry) and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self._search.setFocus()
                self._search.selectAll()
                return True
            if event.key() in (Qt.Key_Up, Qt.Key_Down) and watched in self._results:
                index = self._results.index(watched) + (-1 if event.key() == Qt.Key_Up else 1)
                if 0 <= index < len(self._results):
                    item = self._results[index]
                    item.setFocus(Qt.TabFocusReason)
                    self._scroll_to(item)
                else:
                    self._search.setFocus()
                return True
        return super().eventFilter(watched, event)
