# -*- coding: utf-8 -*-
"""帧级图元编辑、撤销重做和有界异步统计。"""

from collections import deque
from dataclasses import replace
from math import hypot
from uuid import uuid4

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from shiboken6 import isValid

from ._annotation_scene import AnnotationScene
from ._layer import Layer
from .annotations import decode_annotations, encode_annotations
from .measurement import (
    _COUNTS, _ROI, image_annotation, measure_image, migrate_image_annotation,
    mismatch, validate_image,
)
from .source import CancelToken, MedicalError


class _Results(QObject):
    done = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.cancel = None

    def stop(self):
        if self.cancel is not None:
            self.cancel.cancel()


class _Statistic(QRunnable):
    def __init__(self, channel, frame, item):
        super().__init__()
        self.channel, self.frame, self.item = channel, frame, item
        self.token = channel.cancel

    def run(self):
        try:
            data = measure_image(self.frame, self.item, cancel=self.token)
        except Exception:
            data = None
        if isValid(self.channel):
            self.channel.done.emit(self.item, data)


class AnnotationLayer(AnnotationScene, Layer):
    """把几何和标注列表装入 ImageViewport。每个图元引用确切帧和标定。"""

    annotations_changed = Signal(object)
    selection_changed = Signal(object)
    statistics_ready = Signal(object)
    text_requested = Signal(object)
    edit_rejected = Signal(str)

    def __init__(self, view=None, *, panel=True, capacity=4096, history=96):
        super().__init__()
        if not 1 <= capacity <= 65536 or not 1 <= history <= 1024:
            raise ValueError("annotation.capacity")
        self._limit = capacity
        self._panel, self._labels, self._readonly = bool(panel), True, False
        self._mode = "line"
        self._chosen = None
        self._pending = []
        self._drag = self._hover = None
        self._before = deque(maxlen=history)
        self._after = deque(maxlen=history)
        self._items = {}
        self._numbers = {}
        self._all_values = {}
        self._offset = 0
        self._page_size = 1
        self._results = _Results()
        self._results.done.connect(self._finish, Qt.QueuedConnection)
        self.destroyed.connect(self._results.stop)
        self._waiting = {}
        self._job = self._origin = None
        self._invalid = {}
        self._labels_at = {}
        if view is not None:
            view.add_layer(self)

    def _attach(self, view):
        if getattr(view, "_markup", False) is not None:
            raise ValueError("annotation.host")
        super()._attach(view)
        self._connect(view.frame_changed, self._frame)
        self._connect(view.view_changed, self._invalidate_labels)
        view._markup = self
        self._frame()

    def _invalidate_labels(self, *_):
        self._labels_at.clear()

    def _detach(self, view):
        self._results.stop()
        self._waiting.clear()
        self._origin = None
        self._invalid = {key: "annotation.empty" for key in self._items}
        self._all_values.clear()
        view._markup = None
        view._buttons.clear()
        super()._detach(view)
        view._changed()

    def set_visible(self, enabled):
        """切换标注和侧栏显示，隐藏时不截获输入。"""
        self.cancel()
        super().set_visible(enabled)
        if (view := self.parent()) is not None:
            view._buttons.clear()
            view._changed()

    def set_read_only(self, enabled=True):
        """只读时允许选中和查看，不允许创建、移动、删除、撤销或改锁。"""
        self._readonly = bool(enabled)
        self.cancel()

    def set_labels_visible(self, enabled):
        """控制图像上的测量标签，不影响右侧列表。"""
        self._labels = bool(enabled)
        self._refresh()

    def set_tool(self, kind):
        """选择 select、point、line、polyline、angle、arrow、text、ellipse、polygon 或 rectangle。"""
        if kind not in _COUNTS and kind != "select":
            raise ValueError("annotation.tool")
        self._mode = kind
        self.cancel()

    def _frame(self, *_):
        self.cancel()
        self._origin = self.parent().frame
        self._offset = 0
        self._chosen = None
        self._before.clear()
        self._after.clear()
        self._results.stop()
        self._waiting.clear()
        self._invalid = {}
        self._all_values.clear()
        self._labels_at.clear()
        for item in self._items.values():
            self._evaluate(item)
        self._numbers = {key: i for i, key in enumerate(self._all_values, 1)}
        self._notify("frame", None)

    def _evaluate(self, item):
        if reason := mismatch(self._origin, item):
            self._invalid[item.key] = reason
            return
        try:
            value = measure_image(self._origin, item, statistics=False)
        except MedicalError as exc:
            self._invalid[item.key] = exc.code
            return
        self._all_values[item.key] = value
        if item.kind in _ROI:
            self._waiting[item.key] = item
            self._schedule()

    def _schedule(self):
        if self._job or not self._waiting:
            return
        key = self._chosen if self._chosen in self._waiting else next(iter(self._waiting))
        self._job = self._waiting.pop(key)
        self._results.cancel = CancelToken(30000)
        QThreadPool.globalInstance().start(_Statistic(self._results, self._origin, self._job))

    def _finish(self, item, result):
        try:
            self._results.cancel.check()
            current = (self._items.get(item.key) is item and self._origin is not None
                       and item.key in self._all_values)
        except MedicalError:
            current = False
        self._job = self._results.cancel = None
        if current and result is not None:
            self._all_values[item.key] = result
            self.statistics_ready.emit(self.measurement(item.key))
            self._refresh()
        elif current:
            self.edit_rejected.emit("annotation.statistics")
        self._schedule()

    def items(self, *, include_unresolved=False):
        """当前帧已解析的图元。指定 include_unresolved 时同时保留待核对的其他来源。"""
        return tuple(item for k, item in self._items.items() if include_unresolved or k not in self._invalid)

    def unresolved(self):
        """返回不能附着的图元标识和原因，不向新来源贴附原结果。"""
        return self._invalid.copy()

    def measurement(self, key):
        """读取源几何测量及已就绪的区域统计。未解析时返回 None。"""
        if key not in self._all_values:
            return None
        result = self._all_values[key].copy()
        if "statistics" in result:
            result["statistics"] = result["statistics"].copy()
        return result

    def selection(self):
        """选中图元的标识，空选区返回 None。"""
        return self._chosen

    def select(self, key=None):
        """选择当前帧的图元，传 None 取消选择。"""
        if key is not None and key not in self._all_values:
            raise MedicalError("annotation.source")
        self._chosen = key
        if key is not None:
            index = self._numbers[key]-1
            self._offset = min(index, max(self._offset, index-self._page_size+1))
        self.selection_changed.emit(key)
        self._refresh()

    def set_annotations(self, items):
        """整体替换图元并清空编辑历史。来源失配时只保留未解析记录。"""
        collection = {}
        for item in items:
            if len(collection) >= self._limit:
                raise MedicalError("limit")
            validate_image(item)
            if item.key in collection:
                raise MedicalError("annotation.duplicate")
            collection[item.key] = item
        self._items = collection
        if self.parent() is not None:
            self._frame()
        else:
            self._all_values.clear()
            self._invalid = {key: "annotation.empty" for key in self._items}

    def export_json(self, *, include_unresolved=False):
        """独立写出结构化 JSON。含未解析记录时必须显式选择保留，禁止静默丢弃。"""
        if self._invalid and not include_unresolved:
            raise MedicalError("annotation.unresolved")
        return encode_annotations(self._items.values())

    def import_json(self, data, *, asset_version=None):
        """读取版本化 JSON。仅传入明确资产版本后尝试迁移单线旧记录。"""
        items = (decode_annotations(data) if asset_version is None else (
            migrate_image_annotation(data, self._origin, asset_version=asset_version),))
        self.set_annotations(items)

    def _editable(self):
        return self.parent() is not None and not (self._readonly or self.parent()._readonly)

    def _allow(self):
        if not self._origin or not self._editable():
            raise MedicalError("annotation.readonly")

    def add(self, kind, points, *, key=None, text=""):
        """以源坐标新增图元，返回稳定标识。"""
        self._allow()
        if len(self._items) >= self._limit:
            raise MedicalError("limit")
        key = uuid4().hex if key is None else key
        if key in self._items:
            raise MedicalError("annotation.duplicate")
        item = image_annotation(self._origin, key, kind, points, text=text)
        self._commit(None, item)
        return key

    def edit(self, key, *, points=None, text=None, locked=None):
        """修改手柄、标签或锁状态。锁定后只允许单独解锁。"""
        self._allow()
        before = self._items[key]
        if key not in self._all_values:
            raise MedicalError("annotation.source")
        if before.metadata["locked"] and (locked is not False or points is not None or text is not None):
            raise MedicalError("annotation.locked")
        item = image_annotation(self._origin, key, before.kind, before.anchors if points is None else points,
                                text=before.metadata["text"] if text is None else text,
                                revision=before.revision+1,
                                locked=before.metadata["locked"] if locked is None else locked)
        item = replace(item, metadata=dict(before.metadata) | dict(item.metadata))
        self._commit(before, item)

    def remove(self, key):
        """删除当前帧未锁定图元。"""
        self._allow()
        if key not in self._all_values:
            raise MedicalError("annotation.source")
        before = self._items[key]
        if before.metadata["locked"]:
            raise MedicalError("annotation.locked")
        self._commit(before, None)

    def _notify(self, op, item):
        key = item.key if item else None
        self.annotations_changed.emit(dict(operation=op, item=item, measurement=self.measurement(key),
                                           unresolved=self.unresolved()))
        self._refresh()

    def _commit(self, old, new, action=None):
        key = (new or old).key
        if not action:
            self._before.append((old, new))
            self._after.clear()
        if self._job and self._job.key == key:
            self._results.stop()
        self._waiting.pop(key, None)
        self._all_values.pop(key, None)
        if new is not None:
            self._items[key] = new
            self._evaluate(new)
        else:
            del self._items[key]
        self._numbers = {k: i for i, k in enumerate((k for k in self._items if k not in self._invalid), 1)}
        self.select(key if new else None)
        self._notify(action or ("remove" if not new else "edit" if old else "add"), new or old)

    def undo(self):
        """撤销本帧上一步编辑，返回是否成功。"""
        if self._editable() and self._before:
            old, new = self._before.pop()
            self._after.append((old, new))
            self._commit(new, old, "undo")
            return True
        return False

    def redo(self):
        """重做本帧上一次撤销。"""
        if self._editable() and self._after:
            old, new = self._after.pop()
            self._before.append((old, new))
            self._commit(old, new, "redo")
            return True
        return False

    def cancel(self):
        """丢弃尚未确认的顶点和拖动预览。"""
        self._pending = []
        self._hover = self._drag = None
        self._refresh()

    def finish(self):
        """结束多边形或折线。"""
        if self._pending and self._mode in ("polygon", "polyline"):
            anchors = self._pending
            self.cancel()
            return self.add(self._mode, anchors)
        return None

    def hit_test(self, point, tolerance=7.):
        """按逻辑像素容差从最上层查找，返回稳定标识和手柄下标。"""
        if not self.visible or not self._origin:
            return None
        t = self.parent()._mapping()
        for key in reversed(self._items):
            if key not in self._all_values:
                continue
            item = self._items[key]
            pts = self._to_view(t, item.anchors)
            for i, pos in enumerate(pts):
                if hypot(*(pos-point).toTuple()) <= tolerance:
                    return key, i
            if self._labels and key in self._labels_at and self._labels_at[key].contains(point):
                return key, None
            if item.kind == "ellipse":
                pts = self._ellipse(t, item.anchors)
            elif item.kind == "rectangle":
                pts = self._rectangle(t, item.anchors)
            if item.kind in _ROI:
                if pts.containsPoint(point, Qt.OddEvenFill):
                    return key, None
                pts.append(pts[0])
            for i in range(1, len(pts)):
                a = pts[i-1]
                delta = pts[i]-a
                length = delta.dotProduct(delta, delta)
                k = max(0., min(1., delta.dotProduct(point-a, delta)/length)) if length else 0.
                if hypot(*(a+k*delta-point).toTuple()) <= tolerance:
                    return key, None
        return None

    def _handle(self, kind, event):
        try:
            return self._event(kind, event)
        except MedicalError as error:
            self.edit_rejected.emit(error.code)
            self.cancel()
            return True

    def _event(self, kind, event):
        view = self.parent()
        if kind == "wheel":
            if self._panel and event.position().x() > self._region().right():
                change = -1 if event.angleDelta().y() > 0 else 1
                self._offset = max(0, min(len(self._all_values)-self._page_size, self._offset+change))
                self._refresh()
                return True
            return False
        if kind == "key":
            key = event.key()
            if event.modifiers() & Qt.ControlModifier and key in (Qt.Key_Z, Qt.Key_Y):
                self.undo() if key == Qt.Key_Z else self.redo()
            elif key in (Qt.Key_Delete, Qt.Key_Backspace) and self._chosen:
                self.remove(self._chosen)
            elif key == Qt.Key_Escape:
                self.cancel()
                self.select()
            elif key in (Qt.Key_Return, Qt.Key_Enter) and self._pending:
                self.finish()
            else:
                return False
            return True
        if not self._origin:
            return False
        pos = event.position()
        pt = view.view_to_image(pos)
        if kind == "press":
            if event.button() == Qt.RightButton and self._pending:
                self.finish()
                return True
            if event.button() != Qt.LeftButton or event.modifiers() & Qt.AltModifier:
                return False
            target = self.hit_test(pos)
            if (self._mode == "select" or not self._editable() or
                    target and target[0] == self._chosen and target[1] is not None and not self._pending):
                if target is None:
                    self.select()
                    return True
                key, index = target
                self.select(key)
                item = self._items[key]
                if self._editable() and not item.metadata["locked"]:
                    self._drag = key, index, view.view_to_image(pos, bounded=False), item.anchors
                return True
            if pt is None:
                return True
            if self._mode == "text":
                self.text_requested.emit(dict(ref=self._origin.ref, point=pt.toTuple()))
            elif self._mode == "point":
                self.add("point", [pt.toTuple()])
            elif self._mode in ("angle", "polygon", "polyline"):
                if self._mode == "polygon" and len(self._pending) >= 3 and (
                        view.image_to_view(*self._pending[0])-pos).manhattanLength() < 9:
                    self.finish()
                elif len(self._pending) < 16384:
                    self._pending.append(pt.toTuple())
                    if self._mode == "angle" and len(self._pending) == 3:
                        self.add("angle", self._pending)
                        self.cancel()
            else:
                self._pending = [pt.toTuple()]
                self._drag = (None, 1, pt, (pt.toTuple(), pt.toTuple()))
            self._refresh()
            return True
        if self._drag:
            key, index, origin, start = self._drag
            if pt is not None:
                delta = pt-origin
                self._hover = tuple((x+delta.x(), y+delta.y()) if index is None or i == index
                                    else (x, y) for i, (x, y) in enumerate(start))
            self._refresh()
            if kind == "release":
                anchors = self._hover
                self.cancel()
                if anchors and anchors != tuple(start):
                    if key:
                        self.edit(key, points=anchors)
                    else:
                        self.add(self._mode, anchors)
            return True
        if kind == "move" and self._pending:
            self._hover = (*self._pending, pt.toTuple()) if pt else tuple(self._pending)
            self._refresh()
            return True
        return False
