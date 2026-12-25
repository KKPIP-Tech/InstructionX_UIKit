# -*- coding: utf-8 -*-
"""检验结果的稳定行键、同版本字段投影和虚拟化表格委托。"""

from collections.abc import Mapping
from heapq import heappop, heappush
from time import monotonic_ns

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QTableView

from ..i18n import tr, watch
from ..theme import T, ThemeManager
from ._render.controls import box
from ._render.view import ink, label, pen
from .documents import DisplayEvent
from .models import DocumentRef
from .source import MedicalError


_EVENT = int(Qt.UserRole)
_STATE = _EVENT+1
_FIELDS = ("name", "code", "value", "unit", "flag", "status", "source", "stamp")
_STATES = {"gap":"eventGap", "offline":"eventOffline", "expired":"eventExpired",
           "missing":"rdMissing", "invalid":"rdInvalid", "unknown":"rdUnknown"}
_TONES = {"plain":"medical.ink", "accent":"primary", "caution":"warning.hover",
          "critical":"danger", "muted":"medical.muted"}


def _check(event, full=True):
    if (not isinstance(event, DisplayEvent) or not isinstance(event.ref, DocumentRef)
            or not isinstance(event.ref.key, str) or type(event.ref.revision) is not int
            or not isinstance(event.values, Mapping) or type(event.full) is not bool
            or full and not event.full or event.quality not in ("valid","missing","unknown","invalid","offline")
            or any(v is not None and (type(v) is not int or v < 0)
                   for v in (event.timestamp_ns,event.expires_ns))):
        raise MedicalError("result.event")
    fields = event.values
    if (any(key not in (*_FIELDS, "tone") or (not isinstance(val, str) and val is not None)
            or isinstance(val, str) and len(val)>4096 for key,val in fields.items())
            or fields.get("tone", "plain") not in _TONES):
        raise MedicalError("result.fields")


def _state(event, now):
    if event.quality == "offline":
        return "offline"
    if event.expires_ns is not None and now >= event.expires_ns:
        return "expired"
    return event.quality


def _shown(event, key, state, local_text):
    restricted = state in _STATES
    if restricted and key in ("value", "status"):
        return local_text(_STATES[state])
    if restricted and key in ("unit", "flag"):
        return ""
    v = event.values.get(key)
    if v is None or v == "":
        return local_text("rdNoValue") if key in ("value", "flag") else ""
    return v


class ResultTableModel(QAbstractTableModel):
    """可选的只读数据模型。一行持有一个 DisplayEvent，不为单元格创建窗口或独立计时器。"""

    snapshot_requested = Signal(object)

    def __init__(self, parent=None, *, clock=None, capacity=250000):
        super().__init__(parent)
        if type(capacity) is not int or capacity < 1:
            raise MedicalError("result.capacity")
        self._capacity = capacity
        self._clock = clock or monotonic_ns
        self._records = {}
        self._order = []
        self._rows = {}
        self._token = None
        self._columns = ()
        self._texts = {}
        self._waiting = {}
        self._offline = set()
        self._deadlines = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._expire)
        watch(self, "_translated")

    def set_columns(self, columns):
        """按顺序提供 (字段键, 显示标题)。字段键独立于表头顺序。"""
        cols = tuple(columns)
        if (not cols or any(not isinstance(c,(list,tuple)) or len(c)!=2 or c[0] not in _FIELDS
                            or not isinstance(c[1],str) for c in cols) or len(dict(cols))!=len(cols)):
            raise MedicalError("result.columns")
        self.beginResetModel()
        self._columns = tuple((k,title) for k,title in cols)
        self.endResetModel()

    def set_texts(self, texts):
        self._texts = dict(texts or {})
        self._translated()

    def _translated(self):
        if self._order and self._columns:
            self.dataChanged.emit(self.index(0,0), self.index(len(self._order)-1,len(self._columns)-1))

    def _text(self, key):
        return self._texts[key] if key in self._texts else tr(self, "medical."+key)

    def set_document(self, token, events):
        """检验新快照后再整批换源。每个行键在一批记录中只能出现一次。"""
        records = {}
        for event in events:
            _check(event)
            if len(records) >= self._capacity:
                raise MedicalError("result.capacity")
            if event.ref.token != token or event.ref.key in records:
                raise MedicalError("result.key")
            records[event.ref.key] = event
        self.beginResetModel()
        self._timer.stop()
        self._token, self._records = token, records
        self._order = list(records)
        self._rows = {k:i for i,k in enumerate(self._order)}
        self._waiting.clear()
        self._offline.clear()
        self._rebuild_times()
        self.endResetModel()

    def clear(self):
        self.set_document(None, ())

    def _rebuild_times(self):
        self._deadlines.clear()
        now = self._clock()
        for k, event in self._records.items():
            if event.expires_ns is not None and event.expires_ns > now:
                heappush(self._deadlines, (event.expires_ns, k, event.ref.revision))
        self._schedule(now)

    def _schedule(self, now):
        self._timer.stop()
        while self._deadlines:
            stamp, key, rev = self._deadlines[0]
            if self._records[key].ref.revision != rev:
                heappop(self._deadlines)
                continue
            self._timer.start(min(2000000000, max(0, (stamp-now+999999)//1000000)))
            break

    def _expire(self):
        now = self._clock()
        changed = []
        while self._deadlines and self._deadlines[0][0] <= now:
            _, key, rev = heappop(self._deadlines)
            if self._records[key].ref.revision == rev:
                changed.append(key)
        self._schedule(now)
        self._changed(changed)

    def _changed(self, keys):
        if not keys or not self._columns:
            return
        ids = sorted(self._rows[k] for k in keys)
        ranges = []
        for i in ids:
            if ranges and ranges[-1][1]+1 == i:
                ranges[-1][1] = i
            else:
                ranges.append([i,i])
        if len(ranges) > 64:
            ranges = [[ids[0],ids[-1]]]
        for a,b in ranges:
            self.dataChanged.emit(self.index(a,0), self.index(b,len(self._columns)-1))

    def status(self, key):
        event = self._records.get(key)
        if event is None:
            return None
        state = ("offline" if key in self._offline else "gap" if key in self._waiting
                 else _state(event, self._clock()))
        return dict(ref=event.ref, state=state, awaiting=self._waiting.get(key))

    def set_disconnected(self, key=None):
        keys = tuple(self._order) if key is None else (key,)
        if key is not None and key not in self._records:
            raise MedicalError("result.key")
        self._offline.update(keys)
        self._translated() if key is None else self._changed(keys)

    def apply_event(self, event):
        """按来源和行键更新同一结果。增量跳号或失联后只接受不早于缺口的全量。"""
        _check(event, full=False)
        key, rev = event.ref.key, event.ref.revision
        old = self._records.get(key)
        if (not old or event.ref.token != self._token or rev <= old.ref.revision
                or rev < self._waiting.get(key,0)):
            return False
        if not event.full and (rev != old.ref.revision+1 or self.status(key)["state"]
                               in ("gap", "offline", "expired")):
            if self._waiting.get(key) != rev:
                self._waiting[key] = rev
                self._offline.discard(key)
                self._changed([key])
                if self._records.get(key) is old and self._waiting.get(key)==rev:
                    self.snapshot_requested.emit(self.status(key))
            return False
        merged = event.merge(old)
        _check(merged)
        self._records[key] = merged
        self._waiting.pop(key,None)
        self._offline.discard(key)
        if merged.expires_ns is not None:
            heappush(self._deadlines, (merged.expires_ns, key, rev))
        if len(self._deadlines) > len(self._records)*2+128:
            self._rebuild_times()
        else:
            self._schedule(self._clock())
        self._changed([key])
        return True

    def index_for(self, row_key, column_key):
        row = self._rows.get(row_key)
        col = next((i for i,c in enumerate(self._columns) if c[0]==column_key), None)
        return self.index(row,col) if row is not None and col is not None else QModelIndex()

    def sort(self, column, order=Qt.AscendingOrder):
        """按宿主原文的字符串顺序重排，不比较医学意义。保留选中键与当前索引。"""
        if not 0<=column<len(self._columns):
            return
        field = self._columns[column][0]
        ordered = sorted(self._order, key=lambda k:self._records[k].values.get(field) or "",
                         reverse=order==Qt.DescendingOrder)
        self.layoutAboutToBeChanged.emit()
        before = self.persistentIndexList()
        keys = [(self._order[idx.row()], idx.column()) for idx in before]
        self._order = ordered
        self._rows = {k:i for i,k in enumerate(ordered)}
        self.changePersistentIndexList(before,[self.index(self._rows[k],col) for k,col in keys])
        self.layoutChanged.emit()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._order)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation==Qt.Horizontal and 0<=section<len(self._columns):
            key,title = self._columns[section]
            return title if role==Qt.DisplayRole else key if role==_EVENT else None
        return super().headerData(section, orientation, role)

    def data(self, index, role=Qt.DisplayRole):
        if (not index.isValid() or index.row() >= len(self._order)
                or index.column() >= len(self._columns)):
            return None
        key = self._order[index.row()]
        event = self._records[key]
        if role == _EVENT:
            return event
        if role == _STATE:
            return self.status(key)["state"]
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole, Qt.ToolTipRole):
            return _shown(event, self._columns[index.column()][0], self.status(key)["state"], self._text)
        return None

class ResultCellDelegate(QStyledItemDelegate):
    """安装到现有表格。只按当前索引查询来源事件和稳定列键，不缓存可复用行号。"""

    cell_activated = Signal(object)

    def __init__(self, view, *, event_role=_EVENT, state_role=_STATE, column_role=_EVENT):
        if not isinstance(view, QTableView):
            raise TypeError("result.view")
        super().__init__(view)
        self._roles = event_role, state_role, column_role
        self._texts = {}
        self._view = view
        view.setItemDelegate(self)
        view.clicked.connect(self.activate)
        view.installEventFilter(self)
        ThemeManager.instance().theme_changed.connect(self._refresh)
        watch(self, "_refresh")

    def _refresh(self):
        self._view.viewport().update()

    def set_texts(self, texts):
        self._texts = dict(texts or {})
        self._refresh()

    def _text(self, key):
        return self._texts[key] if key in self._texts else tr(self._view, "medical."+key)

    def _item(self, index):
        if not index.isValid() or index.model() is not self._view.model():
            return
        event = index.data(self._roles[0])
        if not isinstance(event, DisplayEvent):
            return
        key = index.model().headerData(index.column(), Qt.Horizontal, self._roles[2])
        if key not in _FIELDS:
            return
        try:
            _check(event)
        except MedicalError:
            return
        state = index.data(self._roles[1]) if self._roles[1] is not None else None
        if state is None:
            state = _state(event, monotonic_ns())
        if state not in ("valid", *_STATES):
            state = "unknown"
        return event,key,state

    def eventFilter(self, obj, event):
        if (obj is self._view and event.type() == QEvent.KeyPress and not event.isAutoRepeat()
                and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space)):
            idx = self._view.currentIndex()
            if self._item(idx) and self._view.itemDelegateForIndex(idx) is self:
                self.activate(idx)
                return True
        return super().eventFilter(obj, event)

    def activate(self, index):
        """按传入的当前模型索引发送宿主可再次核验的稳定行键、列键与修订。"""
        item = self._item(index)
        if item and self._view.itemDelegateForIndex(index) is self:
            event, field, state = item
            self.cell_activated.emit(dict(row_key=event.ref.key, column_key=field, ref=event.ref,
                                          state=state, value=_shown(event, field, state, self._text)))

    def sizeHint(self, option, index):
        return QSize(112, max(T("space.8"), option.fontMetrics.height()+T("space.3")))

    def paint(self, p, option, index):
        item = self._item(index)
        if not item:
            super().paint(p,option,index)
            return
        event, key, state = item
        text = _shown(event, key, state, self._text)
        tone = event.values.get("tone", "plain") if state=="valid" else "muted"
        selected = option.state & QStyle.State_Selected
        p.save()
        try:
            area = QRectF(option.rect)
            p.setClipRect(area, Qt.IntersectClip)
            p.setRenderHint(p.RenderHint.Antialiasing)
            if selected:
                p.fillRect(area, ink("primary.subtle"))
                if self._view.horizontalHeader().visualIndex(index.column())==0:
                    p.fillRect(QRectF(area.left(),area.top(),3,area.height()),ink("primary"))
            elif option.state & QStyle.State_MouseOver:
                p.fillRect(area,ink("primary",.06))
            p.fillRect(QRectF(area.left(),area.bottom()-1,area.width(),1),ink("border.subtle"))
            pad = T("layout.inline.gap")
            rect = area.adjusted(pad,0,-pad,0)
            if key == "flag" and event.values.get(key) and state=="valid":
                height = min(24,rect.height()-6)
                width = min(rect.width(),max(38,option.fontMetrics.horizontalAdvance(text)+16))
                flag = QRectF(rect.x(),rect.center().y()-height/2,width,height)
                box(p,flag,_TONES[tone],alpha=.11)
                label(p,flag,text,_TONES[tone],"sm",weight="medium")
            elif key == "value":
                if self._view.currentIndex()==index:
                    box(p,area.adjusted(2,2,-2,-3),None,"primary")
                role = _TONES[tone]
                if label(p,QRectF(),text,role,"lg",weight="semibold") > rect.width():
                    text = self._text("rdNoValue")
                label(p,rect,text,role,"lg",weight="semibold",align=Qt.AlignRight)
            else:
                role = "medical.ink" if key=="name" else "medical.muted"
                if key=="status" and state in ("offline","gap","expired"):
                    role = "warning.hover"
                label(p,rect,text,role,"md" if key=="name" else "sm",align=Qt.AlignLeft)
        finally:
            p.restore()
