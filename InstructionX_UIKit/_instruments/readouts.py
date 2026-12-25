# -*- coding: utf-8 -*-
"""仪表的读数栏。宽屏并排，紧凑时将数值移至图形下方。"""

from PySide6.QtCore import QRectF, Qt

from ..theme import T
from .drawing import ink, label, pen


def split(area: QRectF, count: int, *, side=168, breakpoint=400):
    """返回图形区、读数格和排布方向，按容器实际宽度自适应。"""
    gap = T("layout.inline.gap")
    if area.width() >= breakpoint and area.height() >= count * 38:
        width = min(side, area.width() * .4)
        face = area.adjusted(0, 0, -width - gap * 2, 0)
        step = min(96.0, area.height() / count)
        y = area.center().y() - count * step / 2
        cells = [QRectF(area.right() - width, y + i * step, width, step) for i in range(count)]
        return face, cells, True
    height = min(58, area.height() * .36)
    face = area.adjusted(0, 0, 0, -height - gap)
    step = area.width() / count
    cells = [QRectF(area.x() + i * step, area.bottom() - height, step, height) for i in range(count)]
    return face, cells, False


def readout(view, p, box, field, *, wide=True, value=None, role="text.primary", caption=None,
            selected=False):
    """标题加读数。可疑与失效同时保留符号和文字，不依赖颜色。"""
    state = view.quality(field)
    title = view._name(field) if caption is None else caption
    gap = T("layout.icon.gap")
    if selected:
        p.setPen(pen("focus"))
        p.setBrush(ink("primary.subtle"))
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), T("radius.sm"), T("radius.sm"))
    data = view._format(field) if value is None else value
    if state not in ("valid", "suspect"):
        data = view._text(state)
        role = "text.secondary" if state == "missing" else "text.primary"
        if state != "missing":
            p.fillRect(box.adjusted(2, 2, -2, -2), ink("warning.subtle"))
    elif state == "suspect":
        title += " · " + view._text(state)
    align = Qt.AlignLeft if wide else Qt.AlignCenter
    h = min(60, box.height())
    row = QRectF(box.left() + gap, box.center().y() - h / 2, box.width() - gap * 2, h * .41)
    label(p, row, title, "text.secondary", "sm", align=align, weight="medium")
    scale = "display" if wide and row.width() >= 132 and h > 54 else "title.sm"
    if len(str(data)) > 10 or row.width() < 88 or h < 40:
        scale = "title.md" if h >= 50 and row.width() >= 148 else "md"
    label(p, QRectF(row.left(), row.bottom(), row.width(), h * .59), data,
          role, scale, align=align, weight="medium")
