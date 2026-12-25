# -*- coding: utf-8 -*-
"""固定种子的离线回波纹理，供手册量测演示。"""

from __future__ import annotations

import numpy as np


def weather():
    """两片不规则降水和一个遮蔽扇区，仅演示显示等级。"""
    rng = np.random.default_rng(209)
    a, d = np.ogrid[-60:60:161j, 0:80:104j]
    field = np.zeros((len(a), d.size))
    bend_a, bend_d = 2*np.sin(d*.24), 2*np.sin(a*.31)
    for center, distance, width, depth, level in (
        (-41, 54, 21, 14, 3.1), (-27, 62, 13, 12, 2.2), (-2, 69, 9, 7, 2.8),
        (12, 42, 19, 9, 2.3), (36, 34, 18, 10, 3.6), (54, 52, 12, 11, 1.9)
    ):
        da = (a - center + bend_a) / width
        dr = (d - distance + bend_d) / depth
        field += level * np.exp(-(da*da + dr*dr))
    intensity = np.clip(field + rng.normal(0, .22, field.shape) + .17, 0, 4).astype(np.uint8)
    mask = ~((a > 22) & (a < 34) & (d > 56))
    return dict(scan_id="WX · 161 × 104", range=80, sector=(-60, 60),
                intensity=intensity, valid=mask, reason=np.where(mask, "", "blocked").tolist(),
                tilt=1.5, gain="AUTO", mode="WX")


def marine():
    """全周扫描，弧形近岸散射和几处小面积回波。"""
    rng = np.random.default_rng(210)
    # 方位和距离各自只计算一条轴，再广播到完整的扫描矩阵。
    a, d = np.ogrid[:720, :192]
    angle = a / 2
    arc = 132 + 16*np.sin(np.radians(angle*3)) + 10*np.cos(np.radians(angle*11))
    strength = np.zeros((len(a), d.size), dtype=np.uint8)
    coast = (angle > 100) & (angle < 237) & (d > arc) & (d < arc+42)
    strength[coast & (rng.random(strength.shape) < .23)] = 1
    for bearing, radius in ((-42, 114), (47, 119), (212, 93), (102, 86), (326, 75), (292, 151)):
        island = np.square((angle - bearing % 360)/3) + np.square((d - radius)/5)
        strength[island < rng.random(strength.shape) * 2] = 1
        strength[island < .24] = 2
    return dict(scan_id="PPI · 720 × 192", range=6, own=(37.806, -122.377), heading=84, reference="T",
                intensity=strength, valid=np.ones_like(strength, dtype=bool))
