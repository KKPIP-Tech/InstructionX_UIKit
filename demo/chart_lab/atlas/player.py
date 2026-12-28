# -*- coding: utf-8 -*-
"""按需创建一个图例，数据时钟、重连和局部修订完全由 Demo 控制。"""

from time import monotonic_ns

from InstructionX_UIKit.charts import ChartWidget, templates

from .catalog import resolve
from .revisions import revision


def access(entry):
    """为预览与导出的脚本生成相同的逐图可访问说明。"""
    parts = {"priceVolume":("价格","成交量"),"bode":("幅值","相位"),"fieldSlice":("场","剖面")}
    return tuple(dict(keyboardNavigation=True, accessibleName=entry.title+part,
                      accessibleDescription="方向键逐点查看，Enter 固定读数，Esc 清除。")
                 for part in parts.get(entry.key,("",)))


class Player:
    """交互时保留原控件。只有用户切换条目或恢复初始设置才重新创建。"""

    def __init__(self, entry, parent=None, preset=None):
        self.entry = resolve(entry)
        self.number = self.sequence = 0
        self.generation = 1
        self.source = self.entry.source
        self.preset = preset
        self.config = self.source(0)
        if preset and self.entry.mode in ("2d","linked"):
            for config in self.config if isinstance(self.config,tuple) else [self.config]:
                config["chartStyle"] = dict(preset=preset)
        settings = access(self.entry)
        if self.entry.mode=="2d":
            self.config.update(settings[0])
        if self.entry.mode=="linked":
            for cfg, opts in zip(self.config, settings):
                cfg.update(opts)
            ratio = (3,1) if self.entry.key=="priceVolume" else (1,1)
            self.widget = templates.linked_charts(*self.config,ratio=ratio,parent=parent)
            self.views = (self.widget.top,self.widget.bottom)
        elif self.entry.mode=="section":
            self.widget = templates.field_slice(parent=parent,**self.config)
            self.views = (self.widget.field_chart,self.widget.profile_chart)
            for view,opts in zip(self.views, settings):
                view.update_option(opts)
        else:
            if self.entry.spatial:
                from InstructionX_UIKit.charts.three import Chart3DWidget
                self.widget = Chart3DWidget(parent)
                self.widget.setAccessibleName(self.entry.title)
            else:
                self.widget = ChartWidget(parent)
            self.widget.set_option(self.config)
            self.views = (self.widget,)

    def _submit(self, config, seq, local):
        key = self.entry.key
        if self.entry.mode=="section":
            if local:
                return self.widget.patch_data(revision(key,config),base_revision=self.sequence,revision=seq)
            return self.widget.set_data(config["data"],revision=seq)
        if self.entry.mode=="linked":
            series = [c["series"][0] for c in config]
            if local:
                return self.widget.patch_data(*(revision(key,s) for s in series),
                                              base_revision=self.sequence,revision=seq)
            return self.widget.set_data(*(s["data"] for s in series),revision=seq)
        if key=="timeline":
            period = next(c.current for c in self.widget.components if c.option_key=="timeline")
            config = config["options"][period]
        series = [s for s in config["series"] if "data" in s]
        if local:
            patches = {s["name"]:revision(key,s) for s in series}
            # 原有时间轴的节点切换会更换完整配置，从当前视口读取基准版本。
            base = self.widget.data_status()["revisions"].get(0,0)
            return self.widget.patch_frame(patches,base_revision=base,revision=seq,sequence=seq,
                                           timestamp_ns=monotonic_ns())
        payload = {s["name"]:s["data"] for s in series}
        return self.widget.submit_frame(payload,sequence=seq,timestamp_ns=monotonic_ns())

    def advance(self, *, local=False, steps=1):
        if not isinstance(steps,int) or steps<1:
            raise ValueError("演示步长需要正整数")
        return self._advance(self.number+steps,local)

    def play(self, elapsed):
        """时间按经过的秒数推进。中间帧重算示例函数，原有每秒四步的变化速度不变。"""
        if not 0 < elapsed < float("inf"):
            raise ValueError("时间步长需要有限正数")
        return self._advance(self.number+elapsed*4,False)

    def _advance(self, number, local):
        seq = self.sequence+1
        config = self.source(number)
        if not self._submit(config,seq,local):
            return False
        self.number,self.sequence = number,seq
        return True

    def reconnect(self):
        self.widget.reset_data_source()
        self.generation += 1
        self.sequence = 0
        return self.advance()
