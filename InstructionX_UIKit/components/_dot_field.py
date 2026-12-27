# -*- coding: utf-8 -*-
"""点阵进度带。使用当前控件的物理像素网格，按明度分组批量绘制。"""

import math
from random import Random

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath

from ..theme import T
from ._motion import blend, unit


class DotField:
    """只缓存当前宽高与 DPR 的格点和噪声，不缓存持续变化的帧。"""

    def __init__(self):
        self._key = None
        self._cells = []
        self._noise = b""
        self._phase = ()
        self._rows = self._cols = 0

    def _prepare(self, width, height, dpr):
        key = (width, height, dpr)
        if self._key == key:
            return
        self._key = key
        pitch = max(3, round(3 * dpr))
        side = max(1, round(2 * dpr)) / dpr
        self._cols = cols = max(1, int(width * dpr // pitch))
        self._rows = rows = max(1, int(height * dpr // pitch))
        left = round((width * dpr - cols * pitch) / 2) / dpr
        top = round((height * dpr - rows * pitch) / 2) / dpr
        self._cells = [
            [QRectF(left + c * pitch / dpr, top + r * pitch / dpr, side, side)
             for r in range(rows)]
            for c in range(cols)
        ]
        self._noise = Random(619).randbytes(cols * rows + 256)
        self._phase = tuple((math.cos(r * math.tau * 0.148), math.sin(r * math.tau * 0.148))
                            for r in range(rows))

    def _groups(self, fraction, seconds, sweep, failure):
        # 一条横向波和两条反向斜波。将与行无关的正弦、余弦移到列循环。
        batches = [[] for _ in range(12)]
        front = self._cols * fraction
        glow = max(1, self._cols * 0.143)
        noise = self._noise
        offset_a, offset_b = int(seconds * 3) % 251, int(seconds * 5 + 31) % 251
        sweep_x = (self._cols + 10) * sweep - 5 if 0 <= sweep < 1 else -100
        live = 1 - failure
        a, b, c = (math.tau * freq * seconds for freq in (0.87, 0.66, 1.01))
        for col, dots in enumerate(self._cells):
            d = col - front
            index = col * self._rows
            distance = abs(col - sweep_x)
            if d >= 0:
                if distance < 5:
                    batches[8 if distance < 2.5 else 7].extend(dots)
                    continue
                level = 0 if front <= 0 or d >= glow else 9 + min(2, int(3 * d / glow))
                for r, dot in enumerate(dots):
                    spark = noise[index + r + offset_b] > 252
                    batches[6 if spark else level].append(dot)
                continue
            angle = col * math.tau * 0.03
            base = 0.205 * math.sin(angle - a)
            along = 0.15 * math.sin(angle - b) + 0.145 * math.sin(angle - c)
            across = 0.15 * math.cos(angle - b) - 0.145 * math.cos(angle - c)
            lead = unit((d + 16) / 7)
            boost = 0.25 * lead + 0.23 * unit((d + 3) / 3)
            for r, (cosine, sine) in enumerate(self._phase):
                wave = 0.5 + (base + along * cosine + across * sine) * (1 - lead)
                grain = (0.62 * noise[index + r] + 0.38 * noise[index + r + offset_a]) / 510
                v = (wave + grain) * (1 - failure * 0.15) + boost * live
                level = 1 if v < 0.607 else 2 if v < 0.779 else 3 if v < 0.955 else 4
                if d > -1.6 and noise[index + r] > 64:
                    level = 5
                elif distance < 5:
                    level = 4 if distance < 2.5 else min(4, level + 1)
                batches[level].append(dots[r])
        return batches

    @staticmethod
    def _wash(p, box, fraction, accent, failure):
        if fraction <= 0:
            return
        width = box.width()
        lead = width * fraction
        glow = width * 0.143
        run = QLinearGradient(0, 0, lead + glow, 0)
        for offset, strength in ((-width, 0.09), (-48, 0.09), (-27, 0.34), (0, 0.35),
                                 (glow * 0.35, 0.14), (glow, 0)):
            tint = QColor(accent)
            intensity = strength * (1 - failure) + failure * (0.12 if offset <= 0 else 0)
            tint.setAlphaF(intensity)
            run.setColorAt(unit((lead + offset) / (lead + glow)), tint)
        p.fillRect(QRectF(0, 0, min(width, lead + glow), box.height()), run)

    def paint(self, p, box, accent, fraction, *, seconds=0.0, sweep=1.0, failure=0.0):
        if box.width() < 3 or box.height() < 3:
            return
        dpr = p.device().devicePixelRatioF()
        self._prepare(box.width(), box.height(), dpr)
        batches = self._groups(unit(fraction), seconds, sweep, unit(failure))
        surface = QColor(T("color.bg.subtle"))
        surface = blend(surface, QColor(T("color.danger.subtle")), failure * 0.54)
        muted = blend(surface, QColor(T("color.border.strong")), 0.62)
        ink = blend(accent, QColor(T("color.danger")), failure)
        palette = [
            blend(muted, surface, failure * 0.72),
            *(blend(surface, ink, t) for t in (0.12, 0.37, 0.66, 0.94)),
            blend(ink, QColor(T("color.text.primary")), 0.17),
            blend(QColor(T("color.text.tertiary")), ink, 0.36),
            blend(surface, ink, 0.3), blend(surface, ink, 0.59),
            *(blend(muted, ink, t * (1 - failure)) for t in (0.26, 0.15, 0.07)),
        ]
        p.save()
        p.translate(box.topLeft())
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, box.width(), box.height()), T("radius.sm"), T("radius.sm"))
        p.setClipPath(clip, Qt.IntersectClip)
        p.fillPath(clip, surface)
        self._wash(p, box, fraction, ink, failure)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(Qt.NoPen)
        for level, cells in enumerate(batches):
            if cells:
                p.setBrush(palette[level])
                p.drawRects(cells)
        p.restore()
