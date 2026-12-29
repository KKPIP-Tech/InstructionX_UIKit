# -*- coding: utf-8 -*-
"""巨量信号与滚动窗口的图下选项。局部观察只改变视窗，始终保留原始序列。"""

from .cartesian import alpha, width
from .fields import changes, choice, color, flag, form, number
from .lines import stroke
from .panel import FeatureBar


def _options(live):
    groups = []
    if not live:
        groups.append(("视窗", choice("范围", "@span", ("全部", None), ("2,048 点", 2048), ("512 点", 512),
                                      ("128 点", 128), ("8,192 点", 8192), ("16,384 点", 16384)),
                       number("中心 %", "@center", 50, 0, 100, 5, when=(("@span", 1, 2, 3, 4, 5),),
                              hint="视窗到达首尾时保持点数，向序列内侧平移。")))
    return form(*groups,
                ("采样", choice("阈值", "samplingSafety", ("2 倍", 2.), ("1 倍", 1.), ("3 倍", 3.), ("4 倍", 4.),
                            hint="可见点数超过绘图区宽度乘以阈值时，按列保留极值。比较局部视窗可看到变化。"),
                 choice("测点", "showSymbol", ("关闭", False), ("自动", "auto"),
                        hint="稀疏时自动显示符号，密集时隐藏。"+("" if live else "可切换至 128 点视窗查看。"))),
                ("线条", width("lineStyle.width", 1.2, high=5.), stroke("lineStyle.type"),
                 color("颜色", "lineStyle.color", "primary")),
                ("外观", flag("平滑", "smooth"), flag("填充面积", "@area"), alpha("@fill", .15, "面积", when=(("@area", True),))))


class SignalFeatures(FeatureBar):
    """两种数据源分别保留视窗和笔型。播放使用同一个 ChartStream。"""

    def __init__(self, parent):
        super().__init__(parent)
        self._saved = {}
        self._live = None

    def select(self, live):
        if self._live is not None:
            self._saved[self._live] = self.values.copy()
        self._live = live
        self.bind(_options(live))
        self.values.update(self._saved.get(live, {}))
        self._sync()

    def reset(self):
        self._saved.clear()
        self.restore_all()

    def style_patch(self):
        edits = changes(self.fields, self.values)
        return dict(samplingSafety=edits.get("samplingSafety", 2.),
                    smooth=edits.get("smooth", False), showSymbol=edits.get("showSymbol", False),
                    lineStyle=dict(width=edits.get("lineStyle.width", 1.2),
                                   type=edits.get("lineStyle.type", "solid"),
                                   color=edits.get("lineStyle.color")),
                    areaStyle={"opacity": edits.get("@fill", .15)} if edits.get("@area") else None)

    def interval(self, n):
        edits = changes(self.fields, self.values)
        count = min(n, edits.get("@span", n))
        center = round((n-1)*edits.get("@center", 50)/100.)
        first = max(0, min(n-count, center-count//2))
        return first, first+count-1
