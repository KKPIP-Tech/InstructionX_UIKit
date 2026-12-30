# -*- coding: utf-8 -*-
"""将类名、方法与信号映射到手册的稳定页键和页内位置。"""

from dataclasses import dataclass
from functools import lru_cache

from .catalog import topics
from .examples import lessons
from .reference import reference
from .showcase import examples


def normalized(text: str) -> str:
    return "".join(ch for ch in text.casefold() if ch.isalnum())


@dataclass(frozen=True)
class Match:
    """供导航显示的命中项。位置由相应页面解析，无需预加载示例。"""

    location: str
    caption: str
    score: int


@lru_cache(maxsize=1)
def _symbols():
    table = {}
    for key in topics():
        if key not in lessons():
            continue
        records = []
        if topics()[key].group == "flight_instruments":
            from ..instruments.overlays import attached
            for code, name, title, lesson in attached(key):
                names = tuple(normalized(x) for x in (code, name, title, lesson.build.__name__))
                records.append((names, "instrument/" + name, name + " · " + title))
        for entry in examples(key):
            prefix = {"charts": "charts.", "basic_widgets": "QtWidgets."}.get(key, "anim.")
            names = tuple(normalized(value) for value in
                          (entry.name, entry.title, entry.label, prefix + entry.name))
            records.append((names, "example/" + entry.name, entry.label))
        if key=="charts":
            from ..chart_lab.atlas.catalog import ENTRIES
            from ..chart_lab.atlas.browse import TOPICS, aliases
            from ..chart_lab.window import SCENES
            for kind, title, words in (
                ("massive", "巨量数据与实时流", ("巨量", "巨量数据", "海量数据", "百万点", "500 万点", "图表实时流", "性能演示")),
                ("wall", "16 图同屏", ("16 图", "十六图同屏", "多图同屏", "图表墙")),
            ):
                names = tuple(normalized(s) for s in (title, *words))
                records.append((names, "performance/"+kind, "性能演示 · "+title))
            for name, (group, title, _) in SCENES.items():
                names = tuple(normalized(s) for s in (title, group+"工作台", "图表工作台"+group))
                records.append((names, "scene/"+name, "图表工作台 · "+title))
            # 标识与标题优先。例如 scatter 是二维系列，也是 scatter3D 的检索词。
            for item in ENTRIES:
                names = tuple(normalized(s) for s in (item.key,item.title,"charts."+item.key,
                              "图鉴"+item.key,"图鉴"+item.title,"图鉴"+f"{item.number:03d}"))
                records.append((names,"atlas/"+item.key,"图鉴 · "+item.title))
            for section in TOPICS:
                names = (normalized(section.title), normalized("图鉴" + section.title))
                records.append((names, "category/" + section.key, "图表分类 · " + section.title))
            for item in ENTRIES:
                words = aliases(item)
                if words:
                    names = tuple(normalized(s) for word in words for s in (word, "图鉴"+word))
                    records.append((names, "atlas/"+item.key, "图鉴 · "+item.title))
        for member in reference(key):
            name = member.name
            caption = f"{member.kind} · {name}"
            names = (normalized(name), normalized(member.anchor))
            records.append((names, "api/" + member.anchor, caption))
        table[key] = tuple(records)
    return table


@lru_cache(maxsize=64)
def find_symbols(query: str) -> dict[str, Match]:
    """精确标识符优先，也允许省略下划线、点号和括号。"""
    if len(query) < 2:
        return {}
    matches = {}
    for key, records in _symbols().items():
        for names, location, caption in records:
            if len(query) < 3 and query not in names:
                continue
            if query in names:
                score = 0
            elif any(s.startswith(query) for s in names):
                score = 1
            elif any(query in s for s in names):
                score = 2
            else:
                continue
            if key not in matches or score < matches[key].score:
                matches[key] = Match(location, caption, score)
                if not score:
                    break
    # “脉冲”等图鉴别名与既有示例同名时，回车仍应打开原示例。
    # 保留图表结果，输入“图鉴脉冲”或图鉴编号可直接定位图表。
    chart = matches.get("charts")
    if (chart and chart.location.startswith(("atlas/", "category/")) and chart.score == 0
            and any(hit.score == 0 and hit.location.startswith("example/") for hit in matches.values())):
        matches["charts"] = Match(chart.location, chart.caption, 1)
    return matches
