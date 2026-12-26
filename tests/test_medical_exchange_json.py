# -*- coding: utf-8 -*-
"""本地交换数据的 JSON 原文字节位置、数值词法及限额。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")



from InstructionX_UIKit.medical import SourceSet, Limits, MedicalError
from InstructionX_UIKit.medical._json import parse_json

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def parse(raw, **limits):
    return parse_json(SourceSet({"j":raw},limits=Limits(**limits)))[0]

raw = '\ufeff{"键": [false, null, "𝄞\\u4E00\\\"\\\\", 0.03000e+1, {}]}'.encode()
node = parse(raw).child("键")
assert node.kind=="array" and node.children[2].value=="𝄞一\"\\"
v = node.children[3]
assert raw[slice(*v.span)]==b"0.03000e+1" and v.value=="0.03000e+1"
assert raw[node.key_start:node.span[0]].decode()=='"键": '
for data,code in ((b'{"a":0,"\\u0061":1}',"duplicate"),(b'[]null',"trailing"),
                  (b'NaN',"syntax"),(b'[01]',"syntax"),(b'["\\ud800"]',"string"),
                  (b'[1,]',"syntax"),(b'["\xff"]',"string"),(b'"',"string")):
    rejects(lambda:parse(data),"json."+code)
for limit in [dict(max_depth=1),dict(max_elements=2),dict(decoded_bytes=2)]:
    rejects(lambda:parse(raw,**limit),"json.limit")
print("JSON 词法、中文与补充平面、转义、重复键和资源上限均通过")
