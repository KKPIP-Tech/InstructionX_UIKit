# -*- coding: utf-8 -*-
"""只在图鉴中解释示例的单位、对照组与业务含义。数据来自本次命中或当前图的公开快照。"""

from collections import Counter, defaultdict
from numbers import Real


def group_selection(key, items):
    """统计原始观测。重叠分布中的密度和箱体不是额外的测量样本。"""
    if not items:
        return "已清除选区"
    if key == "eventRaster":
        counts = Counter(int(item["lane"])+1 for item in items if "lane" in item)
        return "    ·    ".join([f"{sum(counts.values())} 个事件",
                             *(f"通道 {k}  {counts[k]}" for k in sorted(counts))])
    if key in {"beeswarm", "raincloud", "scatter", "brush", "line"}:
        groups = defaultdict(list)
        for item in items:
            if key == "raincloud" and item.get("series") != "样本":
                continue
            group = item.get("group") or item.get("series", "")
            if isinstance(item.get("value"), Real):
                groups[group].append(item["value"])
        if not groups:
            return "框内没有原始测点"
        unit = {"scatter":" s", "beeswarm":" s", "raincloud":" ms", "brush":" 分", "line":" MW"}[key]
        rows = [f"已选 {sum(len(v) for v in groups.values())} 点"]
        for name, values in sorted(groups.items()):
            extent = f"{min(values):.4g}–{max(values):.4g}" if len(values)>1 else f"{values[0]:.4g}"
            rows.append(f"{name}  {len(values)} 点  {extent}{unit}")
        return "    ·    ".join(rows)
    return f"已选择  {len(items)}  项"


def _label(config, index):
    for axis in ("xAxis", "yAxis"):
        spec = config.get(axis)
        if isinstance(spec, dict) and spec.get("type") == "category":
            labels = spec.get("data", ())
            if 0 <= index < len(labels):
                return str(labels[index])
    return str(index)


def _compare(chart, kind, index):
    config = chart.option()
    name = _label(config, index)
    first, second = [layer["data"][index] for layer in config["series"][:2]]
    if kind == "bar":
        return [name, f"一季度 {first:g}", f"二季度 {second:g}", f"二季度较一季度 {second-first:+.2f} 万元"]
    if kind == "population":
        left, right = first["rawValue"], second["rawValue"]
        return [name+" 岁", f"男 {left:g}", f"女 {right:g}", f"女减男 {right-left:+.3f} 万人"]
    planned, actual = (end-start for _,start,end in (first, second))
    return [name, f"计划 {planned:g} 天", f"实际 {actual:g} 天", f"工期差 {actual-planned:+.3f} 天"]


def _heatmap(chart, hit):
    opt = chart.option()
    data = opt["series"][0]["data"]
    x = hit.get("x")
    if x is None:
        # visualMap 沿用基础热力图的命中协议，只带原始行号。缺测格不占渲染位置。
        index = hit.get("dataIndex")
        if not isinstance(index, int) or not 0 <= index < len(data):
            return None
        x = data[index][0]
    x = int(x)
    days = opt["yAxis"]["data"]
    values = {y:v for i, y, v in data if i == x}
    missing = opt["series"][0].get("valueFormat", {}).get("missingText", "未上报")
    return [opt["xAxis"]["data"][x]+" 时客流量", *(day+" "+(f"{values[i]:g}" if values.get(i) is not None else missing)
                                                for i,day in enumerate(days))]


def _reference(chart, hit):
    layer = chart.option()["series"][0]
    ref = next(iter(layer["markLine"]["data"]), {})
    target = ref.get("yAxis")
    kind = ref.get("type")
    if kind in ("average", "min", "max"):
        data = layer["data"]
        target = {"average": sum(data)/len(data), "min": min(data), "max": max(data)}[kind]
    fields = [hit["name"], f"产量 {hit['value']:g} 件"]
    if target is not None:
        fields.extend([f"{ref.get('name') or '参考值'} {target:g} 件", f"差额 {hit['value']-target:+.2f} 件"])
    return fields


def compare_item(player, hit):
    """返回适用于当前示例的对照，其他项沿用原有通用读数。"""
    key, chart = player.entry.key, player.widget
    index = hit.get("dataIndex")
    if key in ("bar", "rangeBar", "population") and isinstance(index, int):
        values = _compare(chart, key, index)
        if key == "bar" and player.edits.get("@signed"):
            values.insert(1, f"较季度目标 {player.edits.get('@target', 78)} 万元的差额")
        return values
    if key in ("heatmap", "visualMap"):
        return _heatmap(chart, hit)
    if key == "markLine" and hit.get("name") and isinstance(hit.get("value"), Real):
        return _reference(chart, hit)
    if key == "percentBar" and "percent" in hit:
        return [hit["name"], hit["series"], f"{hit['rawValue']:g} / {hit['denominator']:g}",
                f"占比 {hit['percent']:.2f}%"]
    if key == "progressRing" and "target" in hit:
        ratio = "完成率未定义" if hit["percent"] is None else f"完成 {hit['percent']:.1f}%"
        return [hit["series"], f"实绩 {hit['value']:g}", f"目标 {hit['target']:g}", ratio]
    if key == "windBarb" and "speedKnots" in hit:
        from math import hypot
        speed = hypot(*hit["value"])
        info = [f"测站 {hit['id']}", "静风" if hit["calm"] else f"{speed:.4g} {hit['unit']}"]
        if not hit["calm"] and hit["unit"] != "kt":
            info.append(f"{hit['speedKnots']:.4g} kt")
        if hit.get("time") is not None:
            age = player.config["series"][0]["now"] - hit["time"]
            info.extend((f"{age:g} 分钟前", "过期" if hit["stale"] else "有效"))
        return info
    if key == "particleTrace" and "particleId" in hit:
        return [f"粒子 {hit['particleId']}", f"时刻 {hit['time']:.3f} s", f"距当前 {hit['age']:.3f} s",
                "最新点" if hit["head"] else "轨迹", f"({hit['value'][0]:.4g}, {hit['value'][1]:.4g})"]
    if key == "windRose" and "direction" in hit:
        return [hit["direction"], hit["band"], f"{hit['value']:.2f}%", f"该方向合计 {hit['total']:.2f}%",
                f"静风 {hit['calm']:g}%"]
    if key == "histogram" and "bounds" in hit:
        right = "]" if hit["rightClosed"] else ")"
        return [f"[{hit['left']:g}, {hit['right']:g}{right} ms", f"频数 {hit['count']:g}", f"柱高 {hit['height']:.5g}"]
    if key == "errorBar" and "center" in hit:
        return [_label(player.config, index), f"中心 {hit['center']:g} MPa", hit["definition"],
                f"{hit['low']:g}–{hit['high']:g} MPa", f"样本量 {hit['sampleCount']}"]
    if key == "spectrogram" and "frequency" in hit:
        return [f"{hit['time']:.4g} {hit['timeUnit']}", f"{hit['frequency']:.4g} {hit['frequencyUnit']}",
                f"{hit['value']:.4g} {hit['unit']}"]
    if key == "statusTimeline" and "duration" in hit:
        return [hit["lane"], hit["state"], f"[{hit['start']:.4g}, {hit['end']:.4g})", f"持续 {hit['duration']:.4g} h"]
    if key == "volumeProfile" and "share" in hit:
        return [f"{hit['low']:g}–{hit['high']:g} 元", f"买入 {hit['buy']:g} 万股", f"卖出 {hit['sell']:g} 万股",
                f"占比 {hit['share']:.1%}"]
    if key == "bullet" and "target" in hit:
        return [_label(player.config, hit["category"]), f"实绩 {hit['value']:g}%", f"目标 {hit['target']:g}%",
                f"差额 {hit['difference']:+.2f} 个百分点"]
    if key == "waterfall" and "before" in hit:
        return [_label(player.config, index), f"期初 {hit['before']:g} 万元", f"期末 {hit['after']:g} 万元",
                f"变化 {hit['after']-hit['before']:+g} 万元"]
    if key == "eventRaster" and "lane" in hit:
        return [f"通道 {hit['lane']+1}", f"时刻 {hit['x']:.5g} s", f"事件数 {hit['count']}", f"编号 {hit['id']}"]
    if key == "hexbin" and "weight" in hit:
        return [f"样本量 {hit['count']}", f"权重 {hit['weight']:.5g}"]
    if key in ("violin", "ridgeline") and "peers" in hit:
        return [f"{hit['value']:.4g} {hit.get('unit') or ''}", "密度",
                *(f"{p['name']} {p['density']:.4g}" for p in hit["peers"] if p["density"] is not None)]
    if key == "footprint" and "bid" in hit:
        return [f"买价成交 {hit['bid']:g}", f"卖价成交 {hit['ask']:g}", f"卖价减买价 {hit['value']:+g}"]
    if key == "chord" and hit.get("kind") == "link":
        return [hit["source"]+" → "+hit["target"], f"货运量 {hit['value']:g}"]
    if key == "horizon" and "band" in hit:
        return [f"室温 {hit['value']:.4g}", f"基线 {hit['baseline']:g}", f"带级 {hit['band']}"]
    if key == "beeswarm" and "values" in hit:
        return [hit["group"], f"{hit['count']} 个样本", "、".join(f"{v:g}" for v in hit["values"][:8])+" s"]
    if key == "upset" and "included" in hit:
        return [f"{hit['value']:g} 人", "包含 "+("、".join(hit["included"]) or "无"),
                "排除 "+("、".join(hit["excluded"]) or "无")]
    if key == "marimekko" and "columnShare" in hit:
        return [hit["column"], hit["category"], f"{hit['value']:g} 户", f"列内 {hit['columnShare']:.1%}",
                f"总体 {hit['share']:.1%}"]
    if key == "renko" and "brickIndex" in hit:
        return [f"砖 {hit['brickIndex']}", "完成" if hit["complete"] else "未完成",
                f"时刻 {hit['time']:g}", f"收盘价 {hit['rawValue']:.4f} 元"]
    if key == "gantt" and "taskName" in hit:
        return [hit["taskName"], "里程碑" if hit["milestone"] else f"进度 {hit['progress']:.0%}",
                "前置 "+("、".join(hit["predecessors"]) or "无"), "后续 "+("、".join(hit["successors"]) or "无")]
    if key in ("icicle","flame") and "selfValue" in hit:
        return [" / ".join(hit["path"]), f"自身 {hit['selfValue']:g}", f"占比 {hit['share']:.1%}"]
    if key == "dendrogram" and "members" in hit:
        return [f"分组 {hit['group']}", "叶序号 "+"、".join(map(str,hit["members"]))]
    if key == "qqPlot" and "probability" in hit:
        return [f"分位 {hit['probability']:.2%}", f"样本 {hit['value']:.4g}", f"偏差 {hit['difference']:+.4g}"]
    if key == "depthBook" and "quantity" in hit:
        return [hit["series"], f"报价 {hit['x']:g}", f"单档 {hit['quantity']:g}", f"累计 {hit['total']:g}"]
    if key == "ecdf" and "cumulativeCount" in hit:
        return [f"时延 {hit['x']:g} ms", f"该时延 {hit['count']} 次",
                f"累计 {hit['cumulativeCount']} / {hit['total']}", f"比例 {hit['value']:.2%}"]
    if key == "blandAltman" and "pair" in hit:
        a,b = hit["pair"]
        return [f"设备 A {a:.6g}", f"设备 B {b:.6g}", f"差值 {hit['difference']:+.4g} r/min",
                "界限外" if hit["outlier"] else "界限内"]
    if key == "raincloud" and "sampleIndex" in hit:
        return [hit["group"], f"样本 {hit['sampleIndex']}", f"时延 {hit['value']:.4g} ms"]
    if key == "smith" and "reference" in hit:
        unit = player.config["series"][0].get("frequencyUnit", "Hz")
        return [f"{hit['frequency']:.6g} {unit}", f"阻抗 {complex(*hit['value']):.4g} Ω",
                f"反射系数 {complex(*hit['reflection']):.4g}"]
    if key == "ternary" and "components" in hit:
        layer = player.config["series"][0]
        return [f"{label} {value/layer['total']:.2%}" for label, value in zip(layer["vertices"], hit["components"])]
    if key == "correlation" and "variables" in hit:
        name = " × ".join(hit["variables"])
        if hit["value"] is None:
            return [name, hit["display"], "无配对样本"]
        return [name, f"相关系数 {hit['value']:.5g}"]
    return None
