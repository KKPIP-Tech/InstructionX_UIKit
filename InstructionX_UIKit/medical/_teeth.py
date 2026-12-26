# -*- coding: utf-8 -*-
"""牙位身份、显示编号和显示侧相互独立。牙面按患者方位定义。"""

from dataclasses import dataclass, field
from collections.abc import Mapping

from .models import frozen
from .source import MedicalError


def _walk():
    for group, n in ((0, 8), (4, 5)):
        for quadrant in (1, 2, 3, 4):
            for i in (range(n, 0, -1) if quadrant in (1, 3) else range(1, n+1)):
                yield str((group+quadrant)*10+i)


FDI = tuple(_walk())
UNIVERSAL = {str(i+1) if i < 32 else chr(ord("A")+i-32): code for i, code in enumerate(FDI)}
BY_FDI = {v: k for k, v in UNIVERSAL.items()}
SETS = ("permanent", "mixed", "primary")
STATES = ("present", "unknown", "unerupted", "missing", "implant", "fragment", "restored", "marked")


def convert(code, system, fdi=None):
    value = str(code)
    if system == "FDI":
        mapped = value
    elif system == "Universal":
        mapped = UNIVERSAL.get(value.upper())
    else:
        mapped = str(fdi)
    if (not isinstance(system, str) or not system.strip() or not value.strip() or mapped not in BY_FDI or
            fdi is not None and str(fdi) != mapped):
        raise MedicalError("teeth.code")
    return mapped


def quadrant(fdi):
    return (int(fdi[0])-1)%4+1


def is_primary(fdi):
    return int(fdi[0]) > 4


def surfaces(fdi, mirrored=False):
    """固定返回屏幕上、右、下、左、中央五区对应的表面键。"""
    q = quadrant(fdi)
    front = int(fdi[1]) < 4
    outside = "F" if front else "B"
    inside = "P" if q <= 2 else "L"
    upper, lower = (outside, inside) if q <= 2 else (inside, outside)
    right, left = ("M", "D") if (q in (1, 4)) != mirrored else ("D", "M")
    return upper, right, lower, left, "I" if front else "O"


@dataclass(frozen=True, slots=True)
class Tooth:
    code: str
    system: str
    fdi: str
    state: str = "present"
    label: str = ""
    areas: Mapping = field(default_factory=dict)
    role: str = ""

    @classmethod
    def parse(cls, row, system):
        args = dict(row) if isinstance(row, Mapping) else dict(code=row)
        number = args.pop("code", None)
        style = args.pop("system", system)
        fdi = convert(number, style, args.pop("fdi", None))
        if number is None or isinstance(number, bool) or not isinstance(number, (int, str)):
            raise MedicalError("teeth.code")
        if set(args)-{"label", "state", "areas", "role"}:
            raise MedicalError("teeth.field")
        areas = args.pop("areas", {})
        if (not isinstance(areas, Mapping) or set(areas).difference(surfaces(fdi)) or
                not all(isinstance(c, str) for c in areas.values())):
            raise MedicalError("teeth.surface")
        if (args.get("state", "present") not in STATES or not isinstance(args.get("label", ""), str)
                or not isinstance(args.get("role", ""), str)):
            raise MedicalError("teeth.state")
        return cls(str(number), style, fdi, areas=frozen(areas), **args)

    def selected(self, faces):
        return dict(code=self.code, system=self.system, fdi=self.fdi, state=self.state,
                    surfaces=tuple(s for s in surfaces(self.fdi) if s in faces))


def arrangement(teeth, dentition="mixed", mirrored=False):
    """每行始终维持牙列位置。混合牙列同位的乳恒牙均有输入时同时保留。"""
    if dentition not in SETS:
        raise MedicalError("teeth.dentition")
    result = []
    for one, two in ((1, 2), (4, 3)):
        row = []
        n = 5 if dentition == "primary" else 8
        for q, values in ((one, range(n, 0, -1)), (two, range(1, n+1))):
            for position in values:
                normal = f"{q}{position}"
                deciduous = f"{q+4}{position}"
                if dentition == "mixed" and deciduous in teeth:
                    if normal in teeth:
                        row.append(normal)
                    row.append(deciduous)
                else:
                    row.append(deciduous if dentition == "primary" else normal)
        result.append(tuple(reversed(row)) if mirrored else tuple(row))
    return tuple(result)
