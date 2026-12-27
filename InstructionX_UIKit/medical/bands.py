# -*- coding: utf-8 -*-
"""参考标尺的原始字符串、单位、开闭端点和几何关系。"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .models import DocumentRef
from .source import MedicalError


def numeric(value):
    if value is None:
        return None
    if type(value) not in (float, int, str, Decimal):
        raise MedicalError("band.number")
    try:
        text = str(value)
        if len(text)>128 or "_" in text:
            raise MedicalError("band.number")
        num = Decimal(text)
    except (InvalidOperation, ValueError):
        raise MedicalError("band.number") from None
    if not num.is_finite() or abs(num.adjusted()) > 300:
        raise MedicalError("band.number")
    return num


def _words(*args):
    if not all(isinstance(v,str) and len(v) <= 512 for v in args):
        raise MedicalError("band.label")


@dataclass(frozen=True, slots=True)
class ReferenceInterval:
    """上下限的 None 表示该侧不设界限。是否包含端点由宿主逐侧给出。"""

    key: str
    low: str | None
    high: str | None
    unit: str
    low_closed: bool | None = None
    high_closed: bool | None = None

    def __post_init__(self):
        _words(self.key,self.unit)
        a,b = numeric(self.low),numeric(self.high)
        if (not self.key or a is None and b is None
                or any(type(v) not in (bool,type(None)) for v in (self.low_closed,self.high_closed))
                or a is None and self.low_closed is True or b is None and self.high_closed is True
                or a is not None and b is not None and (a>b or a==b and not (self.low_closed and self.high_closed))):
            raise MedicalError("band.interval")

    def includes(self, value):
        x = numeric(value)
        if x is None:
            return None
        a,b = numeric(self.low), numeric(self.high)
        if a is not None and x<a or b is not None and x>b:
            return False
        if a==x:
            return self.low_closed
        if b==x:
            return self.high_closed
        return True


@dataclass(frozen=True, slots=True)
class BandRow:
    """一行只关联一个测量点。原值和几何定位值分开，允许定性原文。"""

    ref: DocumentRef
    title: str
    raw: str
    unit: str
    intervals: tuple[ReferenceInterval, ...] = ()
    marker: str | None = None
    caption: str = ""
    domain: tuple | None = None

    def __post_init__(self):
        _words(self.title, self.raw, self.unit, self.caption)
        if not isinstance(self.ref,DocumentRef):
            raise MedicalError("band.reference")
        items = tuple(self.intervals)
        if (len(items)>64 or not all(isinstance(i,ReferenceInterval) for i in items)
                or len({i.key for i in items}) != len(items)):
            raise MedicalError("band.interval")
        object.__setattr__(self,"intervals",items)
        numeric(self.marker)
        if self.domain is not None:
            domain = tuple(numeric(x) for x in self.domain)
            if len(domain)!=2 or None in domain or domain[0]>=domain[1]:
                raise MedicalError("band.domain")
            object.__setattr__(self, "domain",domain)

    def location(self):
        match = all(v.unit==self.unit for v in self.intervals)
        usable = bool(self.intervals and match)
        point = self.marker
        status = "no_intervals" if not self.intervals else "unit_conflict" if not match else (
            "no_marker" if point is None else "positioned")
        checks = {v.key:v.includes(point) for v in self.intervals} if usable else {}
        return dict(ref=self.ref, key=self.ref.key, raw=self.raw, unit=self.unit, marker=point,
                    state=status, matches=tuple(k for k,v in checks.items() if v is True),
                    endpoints_unknown=tuple(k for k,v in checks.items() if v is None and point is not None))
