# -*- coding: utf-8 -*-
"""图鉴测试共用筛选规则。无匹配项或拼写错误时不得通过空循环。"""

import os

from demo.chart_lab.atlas.catalog import ENTRIES


def selected_keys(default="all", *, variable="IX_CHART_KEYS"):
    catalog = tuple(entry.key for entry in ENTRIES)
    if not catalog or len(set(catalog)) != len(catalog):
        raise ValueError("图鉴目录为空或含有重复键")
    keys = tuple(os.environ.get(variable, default).split())
    if keys == ("all",):
        return catalog
    if not keys:
        raise ValueError(f"{variable} 为空。请移除此变量、指定图名或单独使用 all")
    unknown = set(keys).difference(catalog)
    if unknown:
        raise ValueError(f"{variable} 含未知图名或混用了 all 和图名 {sorted(unknown)}")
    if len(set(keys)) != len(keys):
        raise ValueError(f"{variable} 含重复图名 {keys}")
    return keys


def expected_views(key):
    """这三项示例必须同时保留两个视口，单独核对每个视口。"""
    return 2 if key in ("fieldSlice", "bode", "priceVolume") else 1
