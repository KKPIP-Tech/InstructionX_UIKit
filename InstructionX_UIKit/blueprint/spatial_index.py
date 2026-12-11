# -*- coding: utf-8 -*-
"""蓝图节点矩形空间索引。

索引只保存宿主提供的稳定 ID 与场景矩形，用于画布的粗筛查询。
它不保存节点业务内容，也不改变查询结果的几何精度。
"""

from __future__ import annotations

import math

from PySide6.QtCore import QRectF

__all__ = ["SpatialIndex"]


class SpatialIndex:
    """基于固定网格的二维矩形索引。"""

    def __init__(self, cell_size: float = 256.0):
        if float(cell_size) <= 0:
            raise ValueError("cell_size 必须为正数")
        self._cell_size = float(cell_size)
        self._cells = {}
        self._rects = {}
        self._order = {}
        self._next_order = 0

    @property
    def cell_size(self) -> float:
        """网格单元边长。"""
        return self._cell_size

    def _cell_range(self, rect: QRectF):
        rect = QRectF(rect).normalized()
        left = math.floor(rect.left() / self._cell_size)
        right = math.floor(rect.right() / self._cell_size)
        top = math.floor(rect.top() / self._cell_size)
        bottom = math.floor(rect.bottom() / self._cell_size)
        for row in range(top, bottom + 1):
            for column in range(left, right + 1):
                yield column, row

    def _keys_for(self, rect: QRectF):
        return set(self._cell_range(rect))

    def insert(self, item_id: str, rect: QRectF) -> None:
        """插入或更新一个矩形。"""
        key = str(item_id)
        if key in self._rects:
            self.update(key, rect)
            return
        normalized = QRectF(rect).normalized()
        self._rects[key] = normalized
        self._order[key] = self._next_order
        self._next_order += 1
        for cell in self._keys_for(normalized):
            self._cells.setdefault(cell, set()).add(key)

    def update(self, item_id: str, rect: QRectF) -> None:
        """更新一个已存在的矩形，未知 ID 按插入处理。"""
        key = str(item_id)
        if key not in self._rects:
            self.insert(key, rect)
            return
        old_rect = self._rects[key]
        normalized = QRectF(rect).normalized()
        if old_rect == normalized:
            return
        for cell in self._keys_for(old_rect) - self._keys_for(normalized):
            members = self._cells.get(cell)
            if members is None:
                continue
            members.discard(key)
            if not members:
                self._cells.pop(cell, None)
        self._rects[key] = normalized
        for cell in self._keys_for(normalized):
            self._cells.setdefault(cell, set()).add(key)

    def remove(self, item_id: str) -> bool:
        """移除矩形，返回是否存在。"""
        key = str(item_id)
        rect = self._rects.pop(key, None)
        if rect is None:
            return False
        self._order.pop(key, None)
        for cell in self._keys_for(rect):
            members = self._cells.get(cell)
            if members is None:
                continue
            members.discard(key)
            if not members:
                self._cells.pop(cell, None)
        return True

    def clear(self) -> None:
        """清空索引。"""
        self._cells.clear()
        self._rects.clear()
        self._order.clear()
        self._next_order = 0

    def query(self, rect: QRectF) -> list:
        """返回与查询矩形相交的 ID，按插入顺序排列。"""
        candidates = set()
        for cell in self._keys_for(QRectF(rect).normalized()):
            candidates.update(self._cells.get(cell, ()))
        query_rect = QRectF(rect).normalized()
        return [
            item_id for item_id in sorted(
                candidates, key=lambda value: self._order[value])
            if self._rects[item_id].intersects(query_rect)
        ]

    def rect(self, item_id: str):
        """返回 ID 的矩形副本，未知 ID 返回 None。"""
        value = self._rects.get(str(item_id))
        return QRectF(value) if value is not None else None

    def __len__(self) -> int:
        return len(self._rects)
