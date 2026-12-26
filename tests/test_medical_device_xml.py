# -*- coding: utf-8 -*-
"""设备 XML 按授权映射和原始范围与现有表格对照。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from dataclasses import replace
from InstructionX_UIKit.medical import (
    SourceToken, SourceSet, Channel, SignalMapping, SignalColumn, read_signal_csv, MedicalError,
    read_signal_json, SignalXmlMapping, read_signal_xml, signal_xml_fields, signal_reading,
    CancelToken, Limits,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


m = SignalMapping((SignalColumn("v", Channel("A", "mV", .01), (-999,), quality="q"),), 1000,
                  time="t", time_scale_ns=1_000_000, version="lab-map-3")
model = SignalXmlMapping("urn:lab", "Doc", ((("@fw",), "3"), (("Model",), "M1")),
                         ("Strip","Sample"), m, (("q", ("V","@bits")), ("v",("V",)), ("t",("@at",))))
token = SourceToken("signal", 4)
def source(value, *, limits=None):
    return SourceSet({"sample": value.encode()}, **({"limits":limits} if limits else {}))


xml = """<?xml version="1.0" encoding="UTF-8"?>
<Doc xmlns="urn:lab" fw="3" note="x > y"><Model>M1</Model><Other>保密</Other>
<Strip>
 <Sample at='0'><V bits="0">0</V></Sample>
 <Sample at='1'><V bits="0">1&#50;5</V></Sample>
 <Sample at='2'><V bits="0">-999</V></Sample>
 <Sample at='3'><V bits="8">12</V></Sample>
</Strip></Doc>"""
block = read_signal_xml(source(xml), token, model).blocks[0]
csv = read_signal_csv(source("t,v,q\n0,0,0\n1,125,0\n2,-999,0\n3,12,8"),token,m).blocks[0]
text = '[{"t":0,"v":0,"q":0},{"t":1,"v":125,"q":0},{"t":2,"v":-999,"q":0},{"t":3,"v":12,"q":8}]'
js = read_signal_json(source(text),token,m).blocks[0]
for b in block,csv,js:
    assert b.raw[:,0].tolist() == [0,125,-999,12]
    assert b.quality[:,0].tolist() == [0,0,1,8]
    assert b.timestamps().tolist() == [0,1000000,2000000,3000000]
    items = [signal_reading(b, i, "A", revision=i, mapping=m.version) for i in range(4)]
    assert [e.values["value"] for e in items] == [0,1.25,None,None]
    assert items[-1].values["quality_bits"] == 8 and items[0].values["unit"] == "mV"
tree = signal_xml_fields(source(xml), model, reveal=("v","t"))
def nodes(tree):
    yield tree
    for child in tree.children:
        yield from nodes(child)


fields = list(nodes(tree))
assert not any("保密" in f.value or f.value == "M1" for f in fields)
point = next(f for f in fields if f.value == "125")
assert point.mapped == "A" and point.metadata["row"] == 1
assert xml.encode()[slice(*point.metadata["content"])] == b"1&#50;5"
assert xml.encode()[slice(*point.span)] == b'<V bits="0">1&#50;5</V>'
attr = next(f for f in fields if f.key == "@at" and f.value == "2")
assert xml.encode()[slice(*attr.metadata["content"])] == b"2"
assert not any(f.value for f in nodes(signal_xml_fields(source(xml),model)))
for change,code in ((xml.replace("urn:lab","urn:other"),"xml.namespace"),
                    (xml.replace('fw="3"', 'fw="4"'),"xml.identity"),
                    (xml.replace("M1","M2"),"xml.identity"),
                    (xml.replace("</V>",'</V><V bits="0"/>',1),"xml.field")):
    rejects(lambda: read_signal_xml(source(change),token,model),code)
    assert not any(f.value or f.mapped for f in nodes(signal_xml_fields(source(change),model,reveal=("v",))))
rejects(lambda:read_signal_xml(source(xml),token,None),"mapping")
rejects(lambda:read_signal_xml(source(xml[:-4]),token,model),"xml.syntax")
rejects(lambda:read_signal_xml(source(xml,limits=Limits(max_depth=2)),token,model),"xml.depth")
rejects(lambda:read_signal_xml(source(xml,limits=Limits(max_elements=3)),token,model),"limit")
for payload in ('<!DOCTYPE Doc SYSTEM "urn:local"><Doc/>',
                '<!DOCTYPE Doc [<!ENTITY item "text">]><Doc>&item;</Doc>',
                '<?xml-stylesheet href="file.xml"?><Doc/>'):
    rejects(lambda:read_signal_xml(source(payload),token,model),"xml.restricted")
cancel = CancelToken()
cancel.cancel()
rejects(lambda:signal_xml_fields(source(xml),model,cancel=cancel),"cancelled")
print("设备 XML 版次、属性和元素定位、原始值与 CSV/JSON 一致、缺测和质量位、授权与受限输入通过")
