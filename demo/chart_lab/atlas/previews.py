# -*- coding: utf-8 -*-
"""图鉴缩略图分批读取。索引按稳定编号映射，换肤后不复用另一套颜色。"""

from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QImage


_ASSETS = Path(__file__).resolve().parents[2] / "assets" / "charts"


@lru_cache(maxsize=2)
def _sheet(theme, start):
    return QImage(str(_ASSETS / f"{theme}-{start:03d}.png"))


@lru_cache(maxsize=32)
def preview(entry, theme):
    """获取离屏生成的样例图；点击时才会构建交互控件。"""
    sheet, i = divmod(entry.number-1, 12)
    source = _sheet(theme, 1 + sheet*12)
    if source.isNull():
        return source
    w, h = source.width()//3, source.height()//4
    return source.copy((i%3)*w, (i//3)*h, w, h)
