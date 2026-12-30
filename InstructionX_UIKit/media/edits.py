# -*- coding: utf-8 -*-
"""面向宿主的编辑请求。快照归宿主持有，组件只保留当前手势、草稿和回执。"""

from dataclasses import dataclass, field
from types import MappingProxyType
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal


def identity():
    return uuid4().hex


@dataclass(frozen=True, slots=True)
class MediaEdit:
    """一次请求和它的所有草稿共享操作标识。成功后由调用方广播新修订。"""

    kind: str
    base_revision: int
    targets: tuple
    before: object
    after: object
    operation_id: str = field(default_factory=identity)
    context: object = None

    def __post_init__(self):
        if type(self.base_revision) is not int or self.base_revision < 0 or not self.operation_id:
            raise ValueError("无效的编辑版本")
        object.__setattr__(self, "targets", tuple(self.targets))
        if isinstance(self.context, dict):
            object.__setattr__(self, "context", MappingProxyType(dict(self.context)))

    @property
    def gesture_id(self):
        return self.operation_id


class EditSession(QObject):
    """受控编辑通道。预览按显示周期合并，最终请求同步派发，不能自动重发。"""

    previewed = Signal(object)
    requested = Signal(object)
    rejected = Signal(object, str)
    cancelled = Signal(object)

    def __init__(self, owner):
        super().__init__(owner)
        self.revision = 0
        self.pending = self.draft = self.last_rejected = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._flush)

    def _flush(self):
        if self.draft:
            self.previewed.emit(self.draft)

    def preview(self, edit):
        if self.pending or edit.base_revision != self.revision:
            return False
        self.draft = edit
        if not self.timer.isActive():
            self.timer.start(16)
        return True

    def cancel(self):
        self.timer.stop()
        draft, self.draft = self.draft, None
        if draft:
            self.cancelled.emit(draft)

    def submit(self, edit):
        if self.pending or edit.base_revision != self.revision:
            return False
        if edit.before == edit.after:
            self.cancel()
            return False
        self.timer.stop()
        self.draft = None
        self.pending = edit
        self.requested.emit(edit)
        return True

    def reject(self, operation_id, reason):
        if not self.pending or self.pending.operation_id != operation_id:
            return False
        edit, self.pending = self.pending, None
        self.last_rejected = edit
        self.rejected.emit(edit, reason)
        return True

    def sync(self, revision, *, operation_id=None, reset=False):
        """校验回填身份。切换独立文档时可以从较低的修订重新开始。"""
        if type(revision) is not int or revision < 0:
            raise ValueError("无效的修订号")
        if not reset and revision < self.revision:
            return False
        if operation_id is not None and (not self.pending or self.pending.operation_id != operation_id
                                         or revision <= self.revision):
            return False
        if reset or revision != self.revision:
            self.cancel()
            self.pending = None
            self.last_rejected = None
            self.revision = revision
        return True
