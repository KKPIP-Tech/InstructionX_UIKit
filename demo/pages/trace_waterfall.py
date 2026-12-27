# -*- coding: utf-8 -*-
"""调用链示例。全部名称、模拟耗时、用量、故障和回放章节均在演示层定义。"""

from PySide6.QtCore import Qt, QTimer
from shiboken6 import isValid

from InstructionX_UIKit._viewport_activity import ViewportActivity
from InstructionX_UIKit.components.button import Button
from InstructionX_UIKit.components.checkbox import CheckBox
from InstructionX_UIKit.components.trace_waterfall import TraceSpan, TraceWaterfall
from InstructionX_UIKit.theme import T

from .common import Card, flow_row, hint_label, make_page


def _example():
    return [
        TraceSpan("guide", "生成城市导览", 0, 42, kind="agent", subtitle="主流程"),
        TraceSpan("outline", "规划路线", 0, 3.4, "guide", kind="model", subtitle="规划模型",
                  tokens_in=3020, tokens_out=610, cost=0.024,
                  input_text="半日步行线路，沿途须有无障碍入口", output_text="滨海步道与三座展馆"),
        TraceSpan("collect", "资料收集", 3.6, 15.1, "guide", "调研", "agent", "地点服务", "search"),
        TraceSpan("map", "检索地图", 3.6, 7.8, "collect", "调研", "tool", "路线", "search",
                  cost=0.002, output_text="共找到 12 个候选地点"),
        TraceSpan("hours", "核对开放时段", 8, 10.8, "collect", "调研", "tool", "场馆", "clock",
                  cost=0.003, note="排除两处闭馆地点"),
        TraceSpan("rank", "筛选候选地点", 11, 15.1, "collect", "调研", "model", "排序模型",
                  tokens_in=6400, tokens_out=1320, cost=0.045, output_text="保留 5 个地点"),
        TraceSpan("write", "撰写导览", 15.3, 30.8, "guide", "撰写", "agent", "内容服务", "page"),
        TraceSpan("draft", "生成导览初稿", 15.3, 19.2, "write", "撰写", "model", "文本模型",
                  status="failed", tokens_in=8200, tokens_out=260, cost=0.013, note="输出超时"),
        TraceSpan("retry", "重新生成初稿", 19.6, 28.2, "write", "撰写", "model", "重试",
                  status="retry", tokens_in=8300, tokens_out=2440, cost=0.067,
                  output_text="生成 5 段语音讲解词", note="缩短单段长度后成功"),
        TraceSpan("save", "保存草稿", 28.4, 30.8, "write", "撰写", "tool", "本地草稿", "folder"),
        TraceSpan("review", "内容校对", 31.1, 37, "guide", "校对", "agent", "质检", "check"),
        TraceSpan("proofread", "统一地名", 31.1, 34.8, "review", "校对", "model", "文本模型",
                  tokens_in=3400, tokens_out=980, cost=0.018),
        TraceSpan("links", "检查引用", 35, 37, "review", "校对", "tool", "链接", "network"),
        TraceSpan("export", "导出预览", 37.2, 42, "guide", "导出", "agent", "资源包", "send"),
        TraceSpan("render", "排版", 37.2, 40, "export", "导出", "tool", "图文", "multiple-pages"),
        TraceSpan("package", "封装预览", 40.2, 42, "export", "导出", "tool", "文档", "folder"),
    ]


class _TraceTools(Card):
    """一次最多模拟八批新记录，切页或最小化时暂停产生数据。"""

    def __init__(self, trace):
        super().__init__("回放与实时追加", "在末尾自动跟随。回看或固定详情时保留当前位置，点击「查看全程」跳到最新时刻。")
        self._trace = trace
        self._count = 0
        self._timer = QTimer(self)
        self._timer.setInterval(1100)
        self._timer.timeout.connect(self.append)
        self._activity = ViewportActivity(self)
        self.single = Button("追加一步", parent=self)
        self.live = Button("连续追加", parent=self)
        self.live.setCheckable(True)
        reset = Button("恢复示例", parent=self)
        self._status = hint_label("")
        self._status.setAccessibleName("实时记录数量")
        self.layout().addWidget(flow_row(self.single, self.live, reset, self._status))
        self.single.clicked.connect(self.append)
        self.live.toggled.connect(self._toggle)
        reset.clicked.connect(self.reset)
        self._refresh()

    def _refresh(self):
        self._status.setText(f"{len(self._trace.spans())} 个步骤 · 已追加 {self._count} / 8 批")
        self.single.setEnabled(self._count < 8 and not self.live.isChecked())
        self.live.setEnabled(self._count < 8)

    def append(self):
        if self._count >= 8:
            return
        i = self._count
        self._count += 1
        start = self._trace.duration()
        key = f"sync-{i}"
        if i % 2 == 0:
            self._trace.append_span(TraceSpan(key, "同步索引", start, start + 1.6,
                                              group="发布", kind="tool", icon="database"))
        else:
            self._trace.append_spans([
                TraceSpan(key, "验证预览", start, start + 3.2, group="发布", kind="agent"),
                TraceSpan(key + "-read", "读取导览", start, start + 1.2, key, "发布", "tool"),
                TraceSpan(key + "-check", "比对资源", start + 1.3, start + 3.2, key, "发布", "tool"),
            ])
        if self._count == 8:
            self.live.setChecked(False)
        self._refresh()

    def reset(self):
        self.live.setChecked(False)
        self._count = 0
        self._trace.clear_highlights()
        self._trace.set_spans(_example())
        self._refresh()

    def _toggle(self, enabled):
        self.live.setText("停止追加" if enabled else "连续追加")
        if enabled:
            self.append()
            self._restore()
        else:
            self._suspend()
        self._refresh()

    def _restore(self):
        if self.live.isChecked() and self.isVisible() and not self.window().isMinimized():
            self._timer.start()

    def _suspend(self):
        self._timer.stop()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):  # noqa: N802
        activity = getattr(self, "_activity", None)
        if activity is not None and isValid(activity):
            if not self.isVisible():
                activity.detach()
            self._suspend()
        super().hideEvent(event)


def create_page():
    spans = _example()
    trace = TraceWaterfall(spans, title="城市导览 · 调用记录", cost_unit="¥", speed=1.5)
    trace.setMinimumHeight(T("space.16") * 8)
    tools = _TraceTools(trace)
    reduced = CheckBox("减少动效", parent=tools)
    reduced.toggled.connect(trace.set_reduced_motion)
    stats = CheckBox("显示统计", parent=tools)
    stats.setChecked(True)
    stats.toggled.connect(trace.set_stats_visible)
    jump = Button("定位失败步骤", parent=tools)
    jump.setCheckable(True)
    all_steps = Button("查看全程", parent=tools)
    summary = hint_label("点击一行固定详情，也可以用方向键选择并按回车打开。")
    summary.setTextFormat(Qt.PlainText)
    summary.setAccessibleName("调用摘要")

    def locate_failure(checked):
        if not checked:
            trace.clear_highlights()
            return
        span = next(s for s in trace.spans() if s.status == "failed")
        if trace.reveal_span(span.span_id, highlight=True):
            jump.setChecked(True)
            jump.setText("取消定位")
            jump.set_variant("primary")
            trace.setFocus(Qt.OtherFocusReason)
            describe(span.span_id)

    def detail_closed(_key):
        jump.setChecked(False)
        jump.setText("定位失败步骤")
        jump.set_variant("default")
        summary.setText("已关闭详情。点击一行可再次查看。")

    def show_all():
        trace.pause()
        trace.clear_highlights()
        for span in trace.spans():
            if span.kind == "agent":
                trace.set_collapsed(span.span_id, False)
        trace.seek(trace.duration())
        summary.setText("已显示全程。点击左下角播放键，从第一步开始回放。")

    def describe(key):
        span = trace.span(key)
        message = " · ".join(x for x in (span.name, span.subtitle, span.note) if x)
        summary.setText(message)

    trace.span_activated.connect(describe)
    trace.detail_closed.connect(detail_closed)
    jump.clicked.connect(locate_failure)
    all_steps.clicked.connect(show_all)
    tools.layout().addWidget(flow_row(jump, all_steps, stats, reduced))
    tools.layout().addWidget(summary)
    return make_page(
        "TraceWaterfall 调用链瀑布图",
        "展开步骤查看分段，拖动标尺定位，点击图例突出分组，空格播放或暂停。所有记录均由本页模拟。",
        [trace, tools],
    )
