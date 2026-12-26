# -*- coding: utf-8 -*-
"""附加到 MeshView 的三维锚点、源空间测量和沿面比较。"""

from collections import deque
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt, Signal

from ._layer import Layer
from ._surface_marks import COUNTS, SurfaceBinding, from_pick
from ._surface_scene import SurfaceScene
from ._surface_tasks import SurfaceTasks
from .annotations import decode_annotations, encode_annotations
from .source import MedicalError


@dataclass(slots=True)
class _AnchorDrag:
    """在按下时固定来源与相机版本，预览结果不作为最终落点。"""

    key: str
    index: int
    start: QPointF
    ticket: int
    generation: int
    hit: dict | None = None
    preview: dict | None = None

    def current(self, view):
        return self.ticket == view._ticket and self.generation == view._feed.generation


class SurfaceMeasureLayer(SurfaceScene, Layer):
    """在同一 MeshView 上编辑源面和重心，不将投影坐标作为量测依据。"""

    measurement_changed = Signal(object)
    annotations_changed = Signal(object)
    edit_rejected = Signal(str)

    def __init__(self, view=None, *, mode="path", history=64, capacity=1024,
                 max_bytes=768 << 20, show_direct=True):
        super().__init__()
        if (mode not in COUNTS or not 1 <= history <= 512 or not 1 <= capacity <= 16384
                or type(max_bytes) is not int or max_bytes < 1):
            raise ValueError("surface.options")
        self._tasks = SurfaceTasks(self, max_bytes)
        self._tasks.ready.connect(self._finish)
        self._before, self._after = deque(maxlen=history), deque(maxlen=history)
        self._limit, self._mode = capacity, mode
        self._compare = bool(show_direct)
        self._locked = False
        self._binding = None
        self._reset()
        if view is not None:
            view.add_layer(self)

    def _reset(self):
        self._tasks.clear(release=True)
        self._before.clear()
        self._after.clear()
        self._records, self._locations, self._issues = {}, {}, {}
        self._selected = self._drag = self._cursor = None
        self._pending = []
        self._reading = None
        self._message = ""

    def _attach(self, host):
        from .mesh import MeshView
        if not isinstance(host, MeshView):
            raise ValueError("surface.host")
        super()._attach(host)
        self._binding = SurfaceBinding(host)
        self._ensure_mode()
        self._connect(host.partition_changed, self._partition)

    def _detach(self, host):
        self._reset()
        self._binding = None
        super()._detach(host)

    def _ensure_mode(self):
        if self.parent().partitions() and self._mode not in self.modes():
            self._mode = "distance"

    def _partition(self, change):
        self._ensure_mode()
        self._binding.purge()
        self._pending.clear()
        self._drag = self._cursor = None
        self._message = ""
        self._before.clear()
        self._after.clear()
        self._tasks.clear(release=True)
        if change["reason"] == "source":
            self._reset()
            self.annotations_changed.emit(())
        self._revalidate()
        self._update_reading()

    def _revalidate(self):
        self._locations, self._issues = {}, {}
        for key, item in self._records.items():
            try:
                self._locations[key] = self._binding.verify(item)
            except MedicalError as err:
                self._issues[key] = err.code

    def _editable(self):
        return self.parent() is not None and not (self._locked or self.parent()._readonly)

    def _check(self):
        if not self._editable():
            raise MedicalError("surface.readonly")

    def set_read_only(self, enabled):
        """关闭交互编辑和修改接口。仍可从宿主装入、核对、选择及导出有效记录。"""
        self._locked = bool(enabled)
        if self._locked:
            self.cancel()
        self._refresh()

    def set_visible(self, enabled):
        """隐藏时撤销尚未提交的拖动，暂停当前后台计算。"""
        if not enabled:
            self.cancel()
            self._tasks.clear()
        super().set_visible(enabled)
        if enabled and self._binding:
            self._update_reading()

    def modes(self):
        """列出当前数据支持的工具。无面点云不提供沿面或剖面。"""
        view = self.parent()
        has_faces = view and any(m.faces is not None and m.faces.size for m in view.partitions().values())
        return tuple(k for k in COUNTS if has_faces or k not in ("path", "section"))

    def set_mode(self, mode):
        """选择 distance、path、angle、section 或 point 工具，清除未提交的锚点。"""
        if mode not in COUNTS:
            raise ValueError("surface.mode")
        if self.parent() and self.parent().partitions() and mode not in self.modes():
            raise MedicalError("surface.faces")
        self.cancel()
        self._mode = mode
        self._refresh()

    def set_show_direct(self, enabled):
        """沿面路径保留两种结果，单独控制画面内空间直线的显示。"""
        self._compare = bool(enabled)
        self._refresh()

    def annotations(self):
        """当前的完整标注清单，包括因网格变化需核对的标注。"""
        return tuple(self._records.values())

    def issues(self):
        """返回不允许参与显示、计算和直接写出的标注键及错误码。"""
        return dict(self._issues)

    def measurement(self):
        """选中标注的读数或限制。path 为局部路径，segments 为剖面交段。"""
        return dict(self._reading) if self._reading else None

    def _update_reading(self):
        self._tasks.clear()
        key = self._selected
        item = self._records.get(key)
        self._reading = None
        if item:
            try:
                value = self._binding.read(item)
                if value["reason"] == "surface.pending" and self.visible:
                    mesh = self.parent()._need(item.anchors[0]["partition"]).mesh
                    self._tasks.submit(mesh, value)
                self._reading = value
            except MedicalError as err:
                self._reading = dict(key=key, ref=item.ref, mode=item.kind[8:], revision=item.revision,
                                     value=None, reason=err.code, anchors=item.anchors)
        self._publish()

    def _finish(self, value):
        item = self._records.get(self._selected)
        if (not item or not self.visible or self._selected in self._issues or
                (value["key"], value["revision"], value["ref"]) != (item.key, item.revision, item.ref)):
            return
        self._reading = value
        self._publish()

    def _publish(self):
        self._refresh()
        self.measurement_changed.emit(self.measurement())

    def _save(self):
        self._before.append((self._records.copy(), self._selected))
        self._after.clear()

    def _changed(self):
        self._pending.clear()
        self._drag = self._cursor = None
        self._message = ""
        self._update_reading()
        self.annotations_changed.emit(self.annotations())

    def _store(self, item):
        if item.key not in self._records and len(self._records) >= self._limit:
            raise MedicalError("surface.capacity")
        local = self._binding.verify(item)
        self._save()
        self._records[item.key] = item
        self._locations[item.key] = local
        self._issues.pop(item.key, None)
        self._selected = item.key
        self._changed()
        return item

    def add(self, mode, anchors, *, key=None):
        """增加一组原始面和重心或顶点锚点，返回可保存的 Annotation。"""
        self._check()
        if key is not None and (not isinstance(key, str) or not key or key in self._records):
            raise MedicalError("surface.key")
        return self._store(self._binding.create(mode, anchors, key=key))

    def replace_anchor(self, key, index, anchor):
        """从同一条标注生成下一修订。不可把旧面号附着到新版网格。"""
        self._check()
        item = self._records[key]
        self._binding.verify(item)
        anchors = list(item.anchors)
        if type(index) is not int or not 0 <= index < len(anchors):
            raise MedicalError("surface.anchor")
        anchors[index] = anchor
        return self._store(self._binding.create(item.kind[8:], anchors, previous=item))

    def add_pick(self, hit):
        """接收当前相机的拾取结果，锚点齐全后提交。未齐全返回 None。"""
        self._check()
        view = self.parent()
        if (not hit or hit.get("ticket") != view._ticket or hit.get("generation") != view._feed.generation
                or view._need(hit["partition"]).mesh.ref != hit.get("ref")):
            raise MedicalError("surface.stale")
        anchors = [*self._pending, from_pick(hit)]
        self._binding.inspect(self._mode, anchors, partial=True)
        if len(anchors) == COUNTS[self._mode]:
            return self.add(self._mode, anchors)
        self._pending = anchors
        self._message = ""
        self._refresh()

    def cancel(self):
        """取消当前尚未提交的锚点与拖动。"""
        self._pending.clear()
        self._drag = None
        self._message = ""
        self._refresh()

    def select(self, key):
        """选择一条已有记录并重新求值，传 None 取消选择。"""
        if key is not None and key not in self._records:
            raise KeyError(key)
        self.cancel()
        self._selected = key
        self._update_reading()

    def remove(self, key):
        """删除指定标注，允许撤销。"""
        self._check()
        if key not in self._records:
            raise KeyError(key)
        self._save()
        del self._records[key]
        self._locations.pop(key, None)
        self._issues.pop(key, None)
        if self._selected == key:
            self._selected = next(reversed(self._records), None)
        self._changed()

    def _restore(self, origin, target):
        self._check()
        if origin:
            target.append((self._records, self._selected))
            self._records, self._selected = origin.pop()
            self._revalidate()
            self._changed()

    def undo(self):
        """先撤销未完成的点击，再回退一次完整编辑。"""
        self._check()
        if self._pending:
            self._pending.pop()
            self._refresh()
        else:
            self._restore(self._before, self._after)

    def redo(self):
        """重做一次标注编辑。"""
        self._restore(self._after, self._before)

    def set_annotations(self, items, *, recalibrate=False):
        """原子装入。只有显式指定 recalibrate 时才按新版已确认标尺重算。"""
        if not self._binding:
            raise MedicalError("surface.host")
        records = {}
        for item in items:
            if len(records) >= self._limit:
                raise MedicalError("surface.capacity")
            if recalibrate:
                item = self._binding.calibrated(item)
            else:
                self._binding.verify(item)
            if not isinstance(item.key, str) or item.key in records:
                raise MedicalError("surface.key")
            records[item.key] = item
        self._records = records
        self._before.clear()
        self._after.clear()
        self._selected = next(reversed(records), None)
        self._revalidate()
        self._changed()

    def import_json(self, data, *, recalibrate=False):
        """从独立 JSON 读入，并按分区核对网格、坐标、来源与标定。"""
        self.set_annotations(decode_annotations(data), recalibrate=recalibrate)

    def export_json(self):
        """返回独立 JSON 字节，不打开或覆盖原始文件。"""
        if self._issues:
            raise MedicalError(next(iter(self._issues.values())), candidates=tuple(self._issues))
        return encode_annotations(self.annotations())

    def _reject(self, exc):
        self._message = exc.code
        self._refresh()
        self.edit_rejected.emit(exc.code)

    def _press(self, pt):
        if not self._editable():
            return False
        if self.parent()._side and pt.x() >= self.parent().width()-264:
            return True
        if not self._pending and self._selected is not None:
            nearest = min((((pt-p).manhattanLength(), key, i)
                           for key, i, p in self._handles()), default=None)
            if nearest and nearest[0] < 14.:
                _, key, index = nearest
                if self._selected != key:
                    self.select(key)
                view = self.parent()
                self._drag = _AnchorDrag(key, index, pt, view._ticket, view._feed.generation)
                return True
        hit = self.parent().pick(pt)
        if not hit:
            return False
        self._cursor = None
        try:
            self.add_pick(hit)
        except MedicalError as exc:
            self._reject(exc)
        return True

    def _move(self, pt):
        if not self._drag or not self._editable():
            return
        drag = self._drag
        view = self.parent()
        if not drag.current(view):
            self._drag = None
            self._reject(MedicalError("surface.stale"))
            return
        hit = view.pick(pt)
        preview = None
        if hit:
            item = self._records[drag.key]
            anchors = list(item.anchors)
            anchors[drag.index] = from_pick(hit)
            try:
                preview = self._binding.read(self._binding.create(item.kind[8:], anchors, previous=item))
            except MedicalError as exc:
                self._message = exc.code
                hit = None
            else:
                self._message = ""
        drag.hit, drag.preview = hit, preview
        self._refresh()

    def _release(self, pt):
        if not self._drag:
            return
        drag = self._drag
        self._drag = None
        view = self.parent()
        if pt == drag.start or not self._editable():
            self._refresh()
            return
        # 移动事件可能被合并，或上一次预览在模型外。只在按下时的同一视图上重拾松手点。
        if not drag.current(view):
            self._reject(MedicalError("surface.stale"))
            return
        hit = view.pick(pt)
        if hit:
            try:
                self.replace_anchor(drag.key, drag.index, from_pick(hit))
            except MedicalError as exc:
                self._reject(exc)
        self._refresh()

    def _step(self, delta):
        keys = list(self._records)
        if keys:
            start = keys.index(self._selected) if self._selected in keys else -1
            self.select(keys[(start+delta) % len(keys)])

    def _action(self, key):
        if not key.startswith("surface."):
            return False
        action = key[8:]
        try:
            if action in COUNTS:
                self.set_mode(action)
            elif action == "mode":
                view = self.parent()
                choices = [(k, view._text(self._names[k])) for k in self.modes()]
                view._choice(key, choices, self._mode, self._choose)
            elif action == "compare":
                self.set_show_direct(not self._compare)
            elif action == "cancel":
                self.cancel()
                self.select(None)
            elif action == "undo":
                self.undo()
            elif action == "remove" and self._selected:
                self.remove(self._selected)
            elif action in ("prev", "next"):
                self._step(1 if action == "next" else -1)
        except MedicalError as exc:
            self._reject(exc)
        return True

    def _choose(self, mode):
        self._action("surface."+mode)

    def _key(self, event):
        key = event.key()
        delta = {Qt.Key_Left:(-1, 0), Qt.Key_Right:(1, 0), Qt.Key_Up:(0, -1), Qt.Key_Down:(0, 1)}
        ctrl = event.modifiers() & Qt.ControlModifier
        if key == Qt.Key_Escape and (self._pending or self._drag or self._cursor is not None):
            self.cancel()
            self._cursor = None
            return True
        if key in (Qt.Key_PageUp, Qt.Key_PageDown):
            self._step(1 if key == Qt.Key_PageDown else -1)
            return True
        if not self._editable():
            return False
        try:
            if key in delta and event.modifiers() & Qt.ShiftModifier:
                rect = self.parent()._region()
                p = (self._cursor or rect.center())+QPointF(*delta[key])*(10 if ctrl else 1)
                self._cursor = QPointF(max(rect.left(), min(p.x(), rect.right())),
                                       max(rect.top(), min(p.y(), rect.bottom())))
                self.parent()._focus = None
                self._refresh()
            elif key in (Qt.Key_Enter, Qt.Key_Return) and self._cursor is not None and not self.parent()._focus:
                if hit := self.parent().pick(self._cursor):
                    cursor = self._cursor
                    self.add_pick(hit)
                    self._cursor = cursor
                    self._refresh()
            elif ctrl and key in (Qt.Key_Z, Qt.Key_Y):
                self.redo() if key == Qt.Key_Y or event.modifiers() & Qt.ShiftModifier else self.undo()
            elif key == Qt.Key_Delete and self._selected is not None:
                self.remove(self._selected)
            elif key == Qt.Key_Backspace:
                self.undo()
            else:
                return False
        except MedicalError as exc:
            self._reject(exc)
        return True
