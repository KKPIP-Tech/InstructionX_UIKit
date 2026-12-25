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

    # 横跨很远的连线单独登记，避免给整个外接矩形分配大量空网格。
    _MAX_CELLS = 1024

    def __init__(self, cell_size: float = 256.0):
        if not math.isfinite(float(cell_size)) or float(cell_size) <= 0:
            raise ValueError("cell_size 必须为正数")
        self._cell_size = float(cell_size)
        self._cells = {}
        self._large = set()
        self._rects = {}
        self._order = {}
        self._next_order = 0

    @property
    def cell_size(self) -> float:
        """网格单元边长。"""
        return self._cell_size

    def _keys_for(self, rect: QRectF):
        rect = QRectF(rect).normalized()
        if not all(math.isfinite(v) for v in (rect.left(), rect.right(),
                                                rect.top(), rect.bottom())):
            raise ValueError("空间索引只接受有限坐标")
        left = math.floor(rect.left() / self._cell_size)
        right = math.floor(rect.right() / self._cell_size)
        top = math.floor(rect.top() / self._cell_size)
        bottom = math.floor(rect.bottom() / self._cell_size)
        if (right - left + 1) * (bottom - top + 1) > self._MAX_CELLS:
            return None
        return {(column, row) for row in range(top, bottom + 1)
                for column in range(left, right + 1)}

    def insert(self, item_id: str, rect: QRectF) -> None:
        """插入或更新一个矩形。"""
        key = str(item_id)
        if key in self._rects:
            self.update(key, rect)
            return
        normalized = QRectF(rect).normalized()
        cells = self._keys_for(normalized)
        self._rects[key] = normalized
        self._order[key] = self._next_order
        self._next_order += 1
        if cells is None:
            self._large.add(key)
            return
        for cell in cells:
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
        old_cells = self._keys_for(old_rect) or set()
        new_cells = self._keys_for(normalized)
        if new_cells is None:
            self._large.add(key)
            new_cells = set()
        else:
            self._large.discard(key)
        for cell in old_cells - new_cells:
            members = self._cells.get(cell)
            if members is None:
                continue
            members.discard(key)
            if not members:
                self._cells.pop(cell, None)
        self._rects[key] = normalized
        for cell in new_cells - old_cells:
            self._cells.setdefault(cell, set()).add(key)

    def remove(self, item_id: str) -> bool:
        """移除矩形，返回是否存在。"""
        key = str(item_id)
        rect = self._rects.pop(key, None)
        if rect is None:
            return False
        self._order.pop(key, None)
        self._large.discard(key)
        for cell in self._keys_for(rect) or ():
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
        self._large.clear()
        self._rects.clear()
        self._order.clear()
        self._next_order = 0

    def query(self, rect: QRectF) -> list:
        """返回与查询矩形相交的 ID，按插入顺序排列。"""
        return self._query_including(rect, ())

    def _query_including(self, rect: QRectF, include) -> list:
        """按同一插入次序合并可见项和可能在手势中移入视口的项。"""
        query_rect = QRectF(rect).normalized()
        cells = self._keys_for(query_rect)
        if cells is not None:
            candidates = self._large.copy()
            limit = len(self._rects) // 4
            for cell in cells:
                candidates.update(self._cells.get(cell, ()))
                if len(candidates) > limit:
                    break
            else:
                found = {key for key in candidates if self._rects[key].intersects(query_rect)}
                if include:
                    found.update(key for key in include if key in self._rects)
                return sorted(found, key=self._order.__getitem__)
        # 范围很大或候选密集时，直接按字典插入次序精确求交。
        # 更新已有矩形不改变次序，删除再插入的项移到末尾。
        return [key for key, bounds in self._rects.items()
                if key in include or bounds.intersects(query_rect)]

    def rect(self, item_id: str):
        """返回 ID 的矩形副本，未知 ID 返回 None。"""
        value = self._rects.get(str(item_id))
        return QRectF(value) if value is not None else None

    def _matches(self, item_id: str, bounds: QRectF) -> bool:
        """画布已持有正尺寸场景矩形时直接比较，不复制或修改索引内容。"""
        return self._rects.get(item_id) == bounds

    def __len__(self) -> int:
        return len(self._rects)
