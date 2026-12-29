# -*- coding: utf-8 -*-
"""按需创建一个图例，数据时钟、重连和局部修订完全由 Demo 控制。"""

from time import monotonic_ns

from InstructionX_UIKit.charts import ChartWidget, templates

from .catalog import resolve
from .features import program
from .revisions import revision


def access(entry):
    """为预览与导出的脚本生成相同的逐图可访问说明。"""
    parts = {"priceVolume":("价格","成交量"),"bode":("幅值","相位"),"fieldSlice":("场","剖面")}
    return tuple(dict(keyboardNavigation=True, accessibleName=entry.title+part,
                      accessibleDescription="方向键逐点查看，Enter 固定读数，Esc 清除。")
                 for part in parts.get(entry.key,("",)))


class Player:
    """交互时保留原控件。只有用户切换条目或恢复初始设置才重新创建。"""

    def __init__(self, entry, parent=None, preset=None, *, frame=0):
        self.entry = resolve(entry)
        self.number = frame
        self.partial = False
        self.sequence = 0
        self.generation = 1
        self.source = self.entry.source
        self.preset = preset
        self.edits = {}
        self._inputs = {}
        self.presets = ()
        self.config = self.source(frame)
        self.initial_camera = dict(self.config.get("camera", {})) if self.entry.spatial else {}
        if preset and self.entry.mode in ("2d","linked"):
            for config in self.config if isinstance(self.config,tuple) else [self.config]:
                config["chartStyle"] = dict(preset=preset)
        if self.entry.mode in ("2d", "linked"):
            configs = self.config if self.entry.mode == "linked" else (self.config,)
            self.presets = tuple(opt["chartStyle"]["preset"] for opt in configs)
        settings = access(self.entry)
        if self.entry.mode=="2d":
            self.config.update(settings[0])
        if self.entry.mode=="linked":
            for cfg, opts in zip(self.config, settings):
                cfg.update(opts)
            ratio = program.ratio(self.entry, self.edits)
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

    def selected_series(self):
        """只保存显式开启选中态的系列，避免复制图表数据。"""
        if self.entry.mode != "2d":
            return ()
        return tuple(i for i, layer in enumerate(self.config["series"])
                     if layer.get("select") and self.widget.is_series_selected(i))

    def configure(self, edits, display=None):
        """只在手动调参时重新生成当前配置。继续使用同一个视口、播放时钟和相机。"""
        selected = self.selected_series()
        args = program.inputs(self.entry, edits)
        option = program.apply(self.source(self.number, **args), edits)
        settings = access(self.entry)
        if self.entry.mode == "section":
            view = self.widget
            section = view.section()
            if section is not None and self.edits.get("path") == edits.get("path"):
                option["path"] = section["path"]
            view.set_path(option["path"], step=option["step"])
            view.field_chart.update_series(0, {"colorScale": option["color_scale"]})
            # update_series 深合并样式。切回默认值时同时清除上一轮的线型和透明度。
            style = dict(width=2., type="solid", opacity=1.)
            style.update(option.get("line_style", {}))
            view.profile_chart.update_series(0, {"lineStyle": style})
        elif self.entry.spatial:
            camera = self.widget.camera
            option["camera"] = dict(camera.snapshot(), sensitivity=camera.sensitivity)
            option["viewNavigator"]["show"] = not self.widget.navigator.isHidden()
            self.widget.set_option(option)
        else:
            for cfg, opts in zip(option if self.entry.mode == "linked" else (option,), settings):
                cfg.update(opts)
                if self.preset:
                    cfg["chartStyle"]["preset"] = self.preset
            if self.entry.mode == "linked":
                self.widget.set_options(*option, preserve=True)
                self.widget.set_ratio(*program.ratio(self.entry, edits))
            elif self.entry.key == "timeline":
                # 修改样式和播放间隔时，沿用用户当前选中的季度。
                old = next(c for c in self.widget.components if c.option_key == "timeline")
                option["series"] = option["options"][old.current]["series"]
                self.widget.set_option(option)
                if edits.get("timeline.autoPlay") != self.edits.get("timeline.autoPlay"):
                    active = next(c for c in self.widget.components if c.option_key == "timeline")
                    if active.playing != option["timeline"]["autoPlay"]:
                        active.toggle_play()
            else:
                self.widget.set_option(option)
        if display:
            for view in self.views:
                view.update_option(display)
        for method, values in program.commands(edits, self.edits):
            getattr(self.widget, method)(*values)
        for index in selected:
            if index < len(option["series"]) and option["series"][index].get("select"):
                self.widget.set_series_selected(index)
        self._inputs = args
        self.config = option
        self.edits = edits
        self.partial = False

    def export_edits(self):
        """沿用手动拖动后的真实剖线。已恢复默认的样式不写入代码。"""
        if self.entry.mode == "section":
            section = self.widget.section()
            if section is not None:
                return dict(self.edits, path=section["path"].tolist())
        return self.edits

    def _submit(self, config, seq, local):
        key = self.entry.key
        if self.entry.mode=="section":
            if local:
                return self.widget.patch_data(revision(key,config),base_revision=self.sequence,revision=seq)
            return self.widget.set_data(config["data"],revision=seq)
        if self.entry.mode=="linked":
            series = [c["series"][0] for c in config]
            if local:
                base = self.widget.top.data_status()["revisions"].get(0, 0)
                return self.widget.patch_data(*(revision(key,s) for s in series),
                                              base_revision=base,revision=seq)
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
        config = self.source(number, **self._inputs)
        if not self._submit(config,seq,local):
            return False
        self.number,self.sequence = number,seq
        self.partial = local
        return True

    def reconnect(self):
        self.widget.reset_data_source()
        self.generation += 1
        self.sequence = 0
        return self.advance()
