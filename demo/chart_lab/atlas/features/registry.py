# -*- coding: utf-8 -*-
"""按图表条目加载图下特性。目录浏览不创建其他条目的选项控件。"""

from .lines import line


def options(entry):
    from .common import common
    result = _specific(entry)
    for key, item in common(entry).items():
        if key in result:
            raise ValueError(f"特性路径冲突 {entry.key} / {key}")
        result[key] = item
    return result


def _specific(entry):
    if entry.key == "line":
        return line()
    if 63 <= entry.number <= 71:
        from . import cartesian
        return getattr(cartesian, entry.key)()
    if 72 <= entry.number <= 75:
        from . import shares
        return getattr(shares, entry.key)()
    if 76 <= entry.number <= 82:
        from . import networks
        return getattr(networks, entry.key)()
    if 83 <= entry.number <= 94:
        from . import combos
        return getattr(combos, entry.key)()
    if 95 <= entry.number <= 104:
        from . import engineering
        return getattr(engineering, entry.key)()
    if 105 <= entry.number <= 120:
        from . import accessories
        return getattr(accessories, entry.key)()
    if 25 <= entry.number <= 37:
        from . import fields2d
        return getattr(fields2d, entry.key)()
    if 38 <= entry.number <= 54:
        from . import analysis
        return getattr(analysis, entry.key)()
    if 55 <= entry.number <= 61:
        from . import special
        return getattr(special, entry.key)()
    if 1 <= entry.number <= 12:
        from . import space
        return getattr(space, entry.key)() | space.navigation(entry.key)
    if 13 <= entry.number <= 24:
        from . import space, volume
        return getattr(volume, entry.key)() | space.navigation(entry.key)
    raise ValueError(f"缺少图表特性 {entry.key}")
