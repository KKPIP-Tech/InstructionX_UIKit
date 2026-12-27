# -*- coding: utf-8 -*-
"""牙位与六个位点的双期对照。宿主提供数量、量纲、标尺和全部原值。"""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from math import isfinite

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtWidgets import QWidget

from ._perio_scene import PeriodontalScene
from ._render.controls import ActionView
from ._teeth import convert, quadrant
from .clinical_edit import ClinicalValueEdit, _digits
from .models import DocumentRef
from .source import MedicalError


def _reading(value, locale):
    if value is None or value == "":
        return "", None
    if isinstance(value, bool) or not isinstance(value,(int,float,Decimal,str)):
        raise MedicalError("perio.value")
    raw = str(value)
    if len(raw) > 1024:
        raise MedicalError("perio.value")
    try:
        number = Decimal(_digits(raw.strip(), locale) if isinstance(value, str) else raw)
        if (not number.is_finite() or not isfinite(float(number)) or abs(number.as_tuple().exponent) > 1024):
            raise MedicalError("perio.value")
    except (ValueError, InvalidOperation, OverflowError):
        raise MedicalError("perio.value") from None
    if not isinstance(value,str):
        raw = format(number, "f").replace(".",locale.decimalPoint())
    return raw, number


def _labels(values, minimum, maximum):
    if isinstance(values, (str,bytes)):
        raise MedicalError("perio.labels")
    values = tuple(values)
    if (not minimum <= len(values) <= maximum or
            any(not isinstance(v,str) or not v.strip() for v in values) or len(set(values)) != len(values)):
        raise MedicalError("perio.labels")
    return values


class PeriodontalChart(PeriodontalScene, ActionView):
    """按患者牙位排列六点。仅发出编辑意图，宿主确认后显式更新。"""

    site_edited = Signal(object)
    site_selected = Signal(object)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent, backend=backend)
        self._editor = ClinicalValueEdit(self, compact=True)
        self._editor.value_submitted.connect(self._accept_input)
        self._editor.value_edited.connect(self._preview)
        self._editor.edit_cancelled.connect(self._preview)
        self._draw_step = None
        self.clear()

    def grab(self, *args):
        """包含原生编辑框及其底部状态栏。"""
        return QWidget.grab(self,*args)

    @property
    def reference(self):
        """当前数据的完整引用。"""
        return self._ref

    @property
    def editor(self):
        """原生数值编辑器，可由调用方设置本地化文本。"""
        return self._editor

    def clear(self):
        """清除牙位、全部期次、草稿和交互命中区域。"""
        self._ref = None
        self._sites = self._periods = self._faces = ()
        self._teeth = self._short = {}
        self._rows, self._data = {}, {}
        self._cells = {}
        self._stroke = None
        self._plots = {}
        self._buttons.clear()
        self._focus = self._press = self._hover = None
        self._tooth = self._site = self._period = self._jaw = None
        self._compare = False
        self._editor.set_value("")
        self._editor.hide()
        self._refresh()

    def set_document(self, ref, teeth, *, sites, periods, values, metric, unit, ticks, faces,
                     short_labels=None, hint="", precision=None, locale=None, system="FDI", compare=True):
        """传入牙位顺序、两面各近中至远中三点、期次和按期次/牙位/位点索引的原值。"""
        self.clear()
        if not isinstance(ref, DocumentRef) or not isinstance(values, Mapping):
            raise MedicalError("perio.document")
        codes = _labels(tuple(map(str, teeth)),1,64)
        mapped = {code:convert(code, system) for code in codes}
        if len(set(mapped.values())) != len(codes):
            raise MedicalError("perio.teeth")
        keys = _labels(sites,6,6)
        labels = _labels(faces,2,2)
        ids = _labels(periods,1,2)
        if (not isinstance(metric,str) or not isinstance(unit,str) or set(values)-set(ids)
                or any(not isinstance(row, Mapping) or set(row)-set(codes) for row in values.values())):
            raise MedicalError("perio.labels")
        scale = tuple(map(float,ticks))
        if (not 2 <= len(scale) <= 32 or not all(map(isfinite,scale))
                or any(a >= b for a,b in zip(scale,scale[1:])) or not isfinite(scale[-1]-scale[0])):
            raise MedicalError("perio.ticks")
        region = QLocale(locale) if locale is not None else self.locale()
        data = {}
        for period,row in values.items():
            for code, col in row.items():
                if not isinstance(col, Mapping) or set(col)-set(keys):
                    raise MedicalError("perio.site")
                for site,value in col.items():
                    data[period,code,site] = _reading(value,region)
        short = dict(short_labels or {})
        if set(short)-set(keys) or not all(isinstance(v,str) for v in short.values()):
            raise MedicalError("perio.labels")
        self._short = {site:short.get(site,site) for site in keys}
        self._hint = str(hint)
        self._editor.configure(precision=precision,locale=region)
        self._data, self._ref, self._region = data, ref, region
        self._teeth, self._sites, self._periods, self._faces = mapped, keys, ids, labels
        self._metric, self._unit, self._ticks = metric, unit, scale
        self._rows = {key:tuple(c for c in codes if quadrant(mapped[c]) in quads)
                      for key,quads in (("upper",(1,2)), ("lower",(3,4)))}
        self._jaw = "upper" if self._rows["upper"] else "lower"
        self._compare = bool(compare and len(ids)>1)
        code = self._rows[self._jaw][0]
        self.select_site(code, self._order(code)[0], period=ids[0])

    def _order(self, tooth):
        if quadrant(self._teeth[tooth]) in (1,4):
            return self._sites[:3][::-1]+self._sites[3:][::-1]
        return self._sites

    def _get(self, period, tooth, site):
        return self._data.get((period,tooth,site), ("",None))

    def selection(self):
        """返回当前牙位、位点、所属面、期次、原文及原始数值。"""
        if not self._ref:
            return None
        raw, number = self._get(self._period,self._tooth,self._site)
        return dict(ref=self._ref, tooth=self._tooth, site=self._site, period=self._period,
                    face=self._faces[self._sites.index(self._site)//3], jaw=self._jaw,
                    metric=self._metric, unit=self._unit, raw=raw, number=number)

    def select_site(self, tooth, site, *, period=None):
        """选择牙位和位点。单独改变期次时保持同一牙位与位点。"""
        period = self._period if period is None else period
        if not self._ref or tooth not in self._teeth or period not in self._periods or site not in self._sites:
            return False
        self._jaw = "upper" if tooth in self._rows["upper"] else "lower"
        self._tooth, self._site, self._period = tooth, site, period
        state = self.selection()
        self._editor.set_value(state["raw"])
        self._position_editor()
        self.setAccessibleDescription(f"{tooth}  {site}  {period}  {state['raw']} {self._unit}")
        self._refresh()
        self.site_selected.emit(state)
        return True

    def set_period(self, period):
        """切换编辑期次，保持牙位、位点和颌位。"""
        return self.select_site(self._tooth,self._site,period=period)

    def set_comparison(self, active):
        """选择双期或当前单期展示，不用另一期填补空缺。"""
        self._compare = bool(self._ref and active and len(self._periods)>1)
        self._refresh()

    def set_measurement(self, ref, tooth, site, period, value):
        """应用宿主确认的原值。None 表示缺测；过期来源无效。"""
        if (not self._ref or ref != self._ref or tooth not in self._teeth
                or site not in self._sites or period not in self._periods):
            return False
        self._data[period,tooth,site] = reading = _reading(value,self._region)
        if (period,tooth,site) == (self._period,self._tooth,self._site):
            self._editor.set_value(reading[0])
        self._refresh()
        return True

    def set_read_only(self, value):
        super().set_read_only(value)
        if value:
            self._stroke = None
        self._editor.set_read_only(value)
        if self._ref:
            self._editor.set_value(self.selection()["raw"])

    def _preview(self, result):
        self._refresh()

    def _accept_input(self, result):
        if self._ref and not self._readonly:
            self.site_edited.emit(dict(self.selection(), raw=result["raw"], number=result["number"],
                                       state=result["state"], precision=result["precision"]))

    def submit_edit(self, *, missing=False):
        """发出原文、解析状态和数值，允许宿主拒绝。缺测须显式指定或提交空值。"""
        if self._readonly or not self._ref:
            return False
        if missing:
            self._editor.set_value("")
        result = self._editor.value()
        if result["state"] == "composing":
            return False
        self._accept_input(result)
        return result["state"] in ("empty","number")

    def _step(self, step):
        order = [(c,site) for side in (0,3) for c in self._rows[self._jaw]
                 for site in self._order(c)[side:side+3]]
        index = order.index((self._tooth,self._site))
        self.select_site(*order[(index+step)%len(order)])

    def _action(self, key):
        if not self._ref:
            return
        if key in self._rows and self._rows[key]:
            code = self._rows[key][0]
            self.select_site(code,self._order(code)[0])
        elif key == "compare":
            self.set_comparison(not self._compare)
        elif key in ("prev","next"):
            self._step(1 if key=="next" else -1)
        elif key in ("confirm","missing"):
            self.submit_edit(missing=key=="missing")
        elif isinstance(key,tuple):
            self.set_period(key[1])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_editor()

    def set_plot_editing(self, step=None):
        """设置宿主批准的描点步长。传 None 关闭，拖动过程不写源数据。"""
        if step is not None and (not isfinite(step) or step <= 0):
            raise MedicalError("perio.step")
        self._draw_step = Decimal(str(step)) if step is not None else None
        self._stroke = None

    def _draw_at(self, point, side):
        area = self._plots.get(side)
        if not area or not area.contains(point) or self._readonly or not self._draw_step:
            return False
        for key, rect in self._cells.items():
            if len(key) != 4 or key[3] != side or not rect.contains(point):
                continue
            code, site, period, _ = key
            value = self._ticks[0]+(point.y()-area.top())/area.height()*(self._ticks[-1]-self._ticks[0])
            delta = self._draw_step
            number = (Decimal(str(value))/delta).to_integral_value()*delta
            sample = (self._ref,code,site,period,side,number)
            if self._stroke == sample:
                return True
            self._stroke = sample
            self.select_site(code,site,period=period)
            if self._stroke == sample and self._ref == sample[0] and not self._readonly:
                self._editor.set_value(format(number,"f").replace(".",self._region.decimalPoint()))
                self.submit_edit()
            return True
        return False

    def mouseMoveEvent(self, event):
        if self._stroke and event.buttons() & Qt.LeftButton:
            self._draw_at(event.position(),self._stroke[4])
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._stroke:
            self._stroke = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mousePressEvent(self, event):
        if self._ref and event.button() == Qt.LeftButton:
            if self._draw_step and any(self._draw_at(event.position(),i) for i in (0,1)):
                event.accept()
                return
            for (code,site,period,*_),rect in self._cells.items():
                if rect.contains(event.position()):
                    self.select_site(code,site,period=period or None)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        k = event.key()
        if not self._ref:
            return super().keyPressEvent(event)
        if k in (Qt.Key_Left,Qt.Key_Right):
            self._step(1 if k == Qt.Key_Right else -1)
        elif k in (Qt.Key_Up,Qt.Key_Down):
            self.select_site(self._tooth,self._sites[(self._sites.index(self._site)+3)%6])
        elif k in (Qt.Key_PageUp,Qt.Key_PageDown):
            self._action("upper" if k==Qt.Key_PageUp else "lower")
        elif k == Qt.Key_Space and len(self._periods)>1:
            self.set_period(self._periods[1-self._periods.index(self._period)])
        elif k == Qt.Key_Delete and not self._readonly:
            self.submit_edit(missing=True)
        elif k in (Qt.Key_Return,Qt.Key_Enter) and self._focus is None and not self._readonly:
            self._editor.setFocus()
        else:
            return super().keyPressEvent(event)
        event.accept()
