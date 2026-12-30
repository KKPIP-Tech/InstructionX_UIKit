# -*- coding: utf-8 -*-
"""按使用场景组织媒体手册。文案只供 Demo 检索和阅读。"""

from . import picture, analysis, channels, delivery, grading, captions, assets, timing


def _collect(parts):
    result = {}
    for group in parts:
        overlap = result.keys() & group.keys()
        if overlap:
            raise ValueError(f"媒体手册重复声明 {sorted(overlap)}")
        result.update(group)
    return result


_SECTIONS = (picture, analysis, channels, delivery, grading, captions, assets, timing,)
NOTES = _collect(page.NOTES for page in _SECTIONS)
FIELDS = _collect(page.FIELDS for page in _SECTIONS)
DETAILS = _collect(page.DETAILS for page in _SECTIONS)
