# -*- coding: utf-8 -*-
"""显式图表预设。缺省和插件参数不进入新样式解析。"""

from collections.abc import Mapping
from math import isfinite
from numbers import Real

from PySide6.QtGui import QColor

from ..theme import T
from ._utils import warn_once

PRESETS = ("analysis", "monitor", "report")
_STYLES = ("itemStyle", "lineStyle", "areaStyle", "upperLineStyle", "lowerLineStyle")
_STATES = ("emphasis", "select", "blur")


def preset(option):
    style = option.get("chartStyle")
    if not isinstance(style, Mapping):
        return None
    name = style.get("preset")
    if name in PRESETS:
        return name
    if name is not None:
        warn_once("unknown-chart-preset", f"未知图表预设 {name!r}，使用原有样式")
    return None


def colors(option, base):
    if not preset(option):
        return base
    palette = option["chartStyle"].get("palette")
    if palette == "semantic":
        return [T("color.primary"), T("color.success"), T("color.warning"), T("color.danger")]
    if palette == "distinct":
        return base[::2] + base[1::2]
    return base


def grid_color(option):
    result = QColor(T("color.border"))
    if preset(option) == "monitor":
        result.setAlphaF(.45)
    return result


def _number(value, path, maximum=None):
    if (isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value)
            or value < 0 or maximum is not None and value > maximum):
        raise ValueError(f"{path} 数值超出范围")
    return value


def _color(value, path):
    if not isinstance(value, (QColor, str)) or not QColor(value).isValid():
        raise ValueError(f"{path} 需要有效颜色")


def _check(obj, path, kind):
    if not isinstance(obj, Mapping):
        raise TypeError(f"{path} 需要样式映射")
    for name, value in obj.items():
        key = f"{path}.{name}"
        if name == "opacity":
            _number(value, key, 1)
        elif name in ("width", "borderWidth", "radius"):
            _number(value, key)
        elif name in ("color", "borderColor","positiveColor","negativeColor") and value is not None:
            _color(value, key)
        elif name == "cap" and value not in ("butt", "round", "square"):
            raise ValueError(f"{key} 线帽不受支持")
        elif name == "join" and value not in ("bevel", "round", "miter"):
            raise ValueError(f"{key} 连接方式不受支持")
        elif name=="thresholds" and kind=="line":
            if not isinstance(value,(list,tuple)) or len(value)>64:
                raise ValueError(f"{key} 需要不超过 64 个有序阈值")
            previous = -float("inf")
            for j,pair in enumerate(value):
                if (not isinstance(pair,(list,tuple)) or len(pair)!=2 or not isinstance(pair[0],Real)
                        or isinstance(pair[0],bool) or not isfinite(pair[0]) or pair[0]<=previous):
                    raise ValueError(f"{key}[{j}] 需要严格递增的有限数与颜色")
                _color(pair[1],f"{key}[{j}]")
                previous = pair[0]
        elif name == "gradient":
            if kind not in ("rangeArea", "rangeBar", "histogram", "waterfall", "profile","bar","pictorialBar") and not (kind=="line" and path.endswith("areaStyle")):
                raise ValueError(f"{key} 当前系列不支持该渐变")
            if not isinstance(value, (list, tuple)) or not 2 <= len(value) <= 32:
                raise ValueError(f"{key} 需要 2 至 32 个渐变停靠点")
            last = -1
            for i, stop in enumerate(value):
                if not isinstance(stop, (list, tuple)) or len(stop) != 2:
                    raise ValueError(f"{key}[{i}] 需要位置与颜色")
                offset = _number(stop[0], f"{key}[{i}]", 1)
                if offset <= last:
                    raise ValueError(f"{key}[{i}] 位置没有严格递增")
                _color(stop[1], f"{key}[{i}]")
                last = offset


def validate(opt, path):
    if opt.get("type","line") in ("line","lines") and "endLabel" in opt:
        if not isinstance(opt["endLabel"],Mapping):
            raise TypeError(f"{path}.endLabel 需要映射")
        for k in ("color","background"):
            if k in opt["endLabel"]:
                _color(opt["endLabel"][k],f"{path}.endLabel.{k}")
    if opt.get("type") in ("heatmap","map") and not opt.get("chartMode") and opt.get("colorScale") is not None:
        from .cells import validate as validate_cells
        validate_cells(opt,path)
    if opt.get("type")=="boxplot" and not opt.get("chartMode"):
        from .boxes import validate as validate_boxes
        validate_boxes(opt,path)
    if opt.get("type")=="candlestick" or opt.get("chartMode")=="volume":
        if "minBandWidth" in opt and _number(opt["minBandWidth"],f"{path}.minBandWidth")<1.:
            raise ValueError(f"{path}.minBandWidth 需要至少一个逻辑像素")
        if opt.get("type")=="candlestick":
            if not opt.get("chartMode"):
                from .quotes import ohlc
                try:
                    for _ in ohlc(opt.get("data",[])):
                        pass
                except (TypeError,ValueError,KeyError) as exc:
                    raise ValueError(f"{path}.candlestick {exc}") from exc
            for key in ("wickWidth","upperWickWidth","lowerWickWidth","barWidth"):
                if key in opt:
                    _number(opt[key],f"{path}.{key}")
            if opt.get("hollow",False) not in (False,True,"both","up","down"):
                raise ValueError(f"{path}.hollow 需要布尔值、both、up 或 down")
        for key in ("colorUp","colorDown"):
            if opt.get(key) is not None:
                _color(opt[key],f"{path}.{key}")
    if opt.get("type") in ("lines","effectScatter"):
        key = "trailEffect" if opt["type"]=="lines" else "rippleEffect"
        effect = opt.get(key, opt.get("effect") if key=="trailEffect" else None)
        if isinstance(effect,Mapping) and effect.get("clock","timer") not in ("data","timer"):
            raise ValueError(f"{path}.{key}.clock 需要 data 或 timer")
    if opt.get("type") in ("scatter","effectScatter"):
        if opt.get("colorScale") is not None:
            from .intensity import Scale
            import numpy as np
            scale = opt["colorScale"]
            if not isinstance(scale,Mapping) or scale.get("dimension",1) not in (1,2):
                raise ValueError(f"{path}.colorScale.dimension 需要 1 或 2")
            try:
                Scale(opt,np.array([1.]),np.array([True]),[T("color.primary")])
            except (ValueError,TypeError) as error:
                raise ValueError(f"{path}.colorScale {error}") from error
        if opt.get("rippleEffect") is not None and not isinstance(opt["rippleEffect"],Mapping):
            raise TypeError(f"{path}.rippleEffect 需要映射")
        ripple = opt.get("rippleEffect") or {}
        if "strength" in ripple:
            _number(ripple["strength"],f"{path}.rippleEffect.strength",1.)
        if "static" in ripple and type(ripple["static"]) is not bool:
            raise TypeError(f"{path}.rippleEffect.static 需要布尔值")
        indices = ripple.get("indices")
        if indices is not None and (not isinstance(indices,(list,tuple))
                                    or any(type(i) is not int or i<0 for i in indices)):
            raise ValueError(f"{path}.rippleEffect.indices 需要非负整数列表")
    if opt.get("type") in ("bar","pictorialBar") and opt.get("label") is not None:
        label = opt["label"]
        if not isinstance(label,Mapping):
            raise TypeError(f"{path}.label 需要映射")
        if "minPercent" in label:
            _number(label["minPercent"],f"{path}.label.minPercent",100)
    for state in (None, *_STATES):
        current = opt if state is None else opt.get(state)
        if not isinstance(current, Mapping):
            continue
        prefix = path if state is None else f"{path}.{state}"
        if opt.get("type")=="lines":
            from .template_layers import check_symbol
            for key in ("symbol","symbolSize"):
                if key not in current:
                    continue
                value = current[key]
                pair = value if isinstance(value,(list,tuple)) else (value,value)
                if len(pair)!=2:
                    raise ValueError(f"{prefix}.{key} 需要单个值或一对起止值")
                for v in pair:
                    if key=="symbolSize":
                        _number(v,f"{prefix}.{key}")
                    elif v not in ("none","arrow"):
                        check_symbol(v)
        if opt.get("type","line")=="line" and not opt.get("chartMode") and "symbolSize" in current:
            _number(current["symbolSize"],f"{prefix}.symbolSize")
        if opt.get("type","line") in ("line","scatter","effectScatter") and "symbol" in current and not opt.get("chartMode"):
            from .template_layers import check_symbol
            try:
                check_symbol(current["symbol"])
            except ValueError as error:
                raise ValueError(f"{prefix}.{error}") from error
        if opt.get("type")=="boxplot":
            for field in ("whiskerStyle","medianLineStyle"):
                if field in current:
                    _check(current[field],f"{prefix}.{field}","boxplot")
        for key in _STYLES:
            if key in current and current[key] is not None:
                kind = "profile" if opt.get("chartMode") == "profile" else opt.get("type", "line")
                _check(current[key], f"{prefix}.{key}", kind)


def effective(option, item, index, state=None):
    """不写入原始配置，只复制有差异的样式字段。显式零和 False 有效。"""
    mode = preset(option)
    kind = item.get("type", "line")
    from .extensions import adapter, native
    if not (adapter(item) or (mode and native(kind))):
        return item
    if not mode and state is None:
        return item
    result = dict(item)
    if mode and kind in ("line", "rangeArea", "lines"):
        width = {"analysis": 2., "monitor": 1.8, "report": 2.5}[mode]
        pattern = "solid" if mode == "monitor" else ("solid", "dashed", "dotted")[index % 3]
        result["lineStyle"] = {"width": width if kind != "rangeArea" else width * .6,
                               "type": pattern, **(item.get("lineStyle") or {})}
        if kind == "line":
            result.setdefault("showSymbol", False if mode == "monitor" else "auto")
        if kind == "rangeArea":
            result["areaStyle"] = {"opacity": .18 if mode == "monitor" else .25,
                                   **(item.get("areaStyle") or {})}
    if state is not None and isinstance(item.get(state), Mapping):
        for key, value in item[state].items():
            if (key in _STYLES or kind=="boxplot" and key in ("whiskerStyle","medianLineStyle")) and isinstance(value, Mapping):
                result[key] = {**(result.get(key) or {}), **value}
            elif key in ("color", "symbol", "symbolSize", "showSymbol"):
                result[key] = value
    return result


def _available(item):
    return {key for key in _STATES if isinstance(item.get(key), Mapping) and item[key]}


class Interaction:
    """只更新显式指定的系列样式。选择、悬停与源配置分开，键盘焦点独立。"""

    def __init__(self):
        self.selected = set()
        self.hovered = None
        self.states = {}
        self.active = {}
        self.hover = self.click = False

    def reset(self):
        self.selected.clear()
        self.hovered = None
        self.active.clear()

    def bind(self, chart):
        from .extensions import adapter, native
        mode = preset(chart._option)
        self.states = {}
        items = chart._option.get("series") or ()
        for r in chart._series:
            i = r._series_index
            item = items[i]
            flags = _available(item)
            if flags and (adapter(item) or mode and native(item.get("type","line"))):
                self.states[i] = flags
        self.hover = any(keys.intersection(("blur","emphasis")) for keys in self.states.values())
        self.click = any("select" in keys for keys in self.states.values())
        self.selected.intersection_update(i for i,k in self.states.items() if "select" in k)
        self.hovered = None
        self.active = {r._series_index:state for r in chart._series
                       if (state:=getattr(r,"_chart_visual_state",None))}
        self._apply(chart,initial=True)

    def move(self,chart,pos):
        if not self.hover:
            return
        current = None
        if pos is not None:
            for r in reversed(chart._series):
                if not r.visible or r._series_index not in self.states:
                    continue
                if r.hit_test(pos):
                    current = r._series_index
                    break
        if self.hovered!=current:
            self.hovered = current
            self._apply(chart)

    def choose(self,chart,i,selected):
        if "select" not in self.states.get(i,()):
            return False
        if selected is None:
            selected = i not in self.selected
        if selected:
            self.selected.add(i)
        else:
            self.selected.discard(i)
        self._apply(chart)
        return True

    def _apply(self,chart,initial=False):
        if not self.states and not self.active:
            return
        emphasis = self.hovered
        if emphasis is not None and not any(
                r.visible and r._series_index==emphasis for r in chart._series):
            emphasis = self.hovered = None
        focused = emphasis is not None or any(r.visible and r._series_index in self.selected
                                              for r in chart._series)
        changed = False
        for r in chart._series:
            i = r._series_index
            allowed = self.states.get(i,())
            if i in self.selected:
                state = "select"
            elif emphasis==i:
                state = "emphasis" if "emphasis" in allowed else None
            elif focused and "blur" in allowed:
                state = "blur"
            else:
                state = None
            if state==self.active.get(i):
                continue
            original = chart._option["series"][i]
            opt = effective(chart._option,original,i,state)
            # 保留渲染器身份、流式缓冲、源版本以及组件引用，退出状态要删掉临时字段。
            extra = ("medianLineStyle","whiskerStyle") if original.get("type")=="boxplot" else ()
            for name in (*_STYLES,*extra,"color","symbol","symbolSize","showSymbol"):
                if name in opt:
                    r.opt[name] = opt[name]
                else:
                    r.opt.pop(name,None)
            r._chart_visual_state = state
            self.active[i] = state
            changed = True
        if changed and not initial:
            chart._opt_version += 1
            chart.invalidate_layout()
            chart.invalidate_series_layer()
            chart.update()
