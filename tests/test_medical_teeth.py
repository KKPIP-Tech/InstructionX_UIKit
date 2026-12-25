# -*- coding: utf-8 -*-
"""牙列和患者原始编码的双向对应。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from InstructionX_UIKit.medical import MedicalError
from InstructionX_UIKit.medical._teeth import (
    FDI, UNIVERSAL, BY_FDI, Tooth, arrangement, convert, surfaces,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

assert len(set(FDI)) == len(UNIVERSAL) == 52
for expected, original in (("18","1"),("11","8"),("21","9"),("28","16"),("38","17"),("31","24"),
                           ("41","25"),("48","32"),("55","A"),("54","B"),("51","E"),("61","F"),
                           ("65","J"),("75","K"),("71","O"),("81","P"),("85","T")):
    assert convert(original, "Universal") == expected == convert(int(expected), "FDI")
    assert BY_FDI[expected] == original
for k in FDI:
    assert convert(BY_FDI[k], "Universal") == k
    a, b = surfaces(k), surfaces(k, True)
    assert a[1] == b[3] and a[3] == b[1] and set(a) == set(b)
assert surfaces("54") == ("B", "M", "P", "D", "O")
assert surfaces("31") == ("L", "D", "F", "M", "I")
rows = [Tooth.parse(k, "Universal") for k in ("A", "B", "12", "30", "F")]
data = {t.fdi:t for t in rows}
plain = arrangement(data)
assert plain[0][3:5] == ("55", "54")
assert plain[1][2] == "46"
assert arrangement(data, mirrored=True)[0] == plain[0][::-1]
assert arrangement(data, "primary")[0][0] == "55" and len(arrangement(data, "primary")[0]) == 10
data["14"] = Tooth.parse({"code":"U4", "fdi":"14"}, "local")
assert set(arrangement(data)[0]) >= {"14", "54"} and data["14"].code == "U4"
rejects(lambda: convert("56", "FDI"), "teeth.code")
rejects(lambda: convert("B", "Universal", "55"), "teeth.code")
rejects(lambda: Tooth.parse({"code":"55", "areas":{"I":"danger"}}, "FDI"), "teeth.surface")
rejects(lambda: Tooth.parse({"code":"Q"}, "local"), "teeth.code")
rejects(lambda: Tooth.parse({"code":"51", "state":"diagnosis"}, "FDI"), "teeth.state")
print("通过 两套编号 52 个双向映射、患者侧别、镜像、同位双牙、牙面和自定义原码")
