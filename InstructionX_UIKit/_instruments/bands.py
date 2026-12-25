# -*- coding: utf-8 -*-
"""外部标定区间的验证与显示。控件不推算安全阈值。"""

from collections.abc import Mapping

from .channels import finite


def check_bands(bands):
    """接受一组有序、不交叠的具名分段。空集合表示无标定。"""
    if not isinstance(bands, tuple) or len(bands) > 32:
        raise ValueError("最多支持 32 个标定区间")
    last = None
    for band in bands:
        if (not isinstance(band, Mapping) or not finite(band.get("low"))
                or not finite(band.get("high")) or band["low"] >= band["high"]
                or (last is not None and last > band["low"])
                or not isinstance(band.get("name", ""), str)
                or band.get("role", "instrument.actual") not in
                ("success", "warning", "danger", "instrument.actual", "instrument.selected", "text.primary")):
            raise ValueError("请提供严格递增、不交叠的标定区间与语义角色")
        last = band["high"]


def band_text(band, unit=""):
    return (band.get("name", "") + f" {band['low']:g}–{band['high']:g}" + unit).strip()
