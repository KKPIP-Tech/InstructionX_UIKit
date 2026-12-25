# -*- coding: utf-8 -*-
"""WS/T 846 原文字节和分册修订定位。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()



from xml.etree import ElementTree as ET
from InstructionX_UIKit.medical import (
    SourceToken, SourceSet, DocumentRef, MedicalError, wst_template, read_wst846,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

# 按各册附录独立列出根和身份路径，不从被测模板生成预期。
fixtures = (
    ("QUMT_IN020040UV01","extension/component/observation/code","code"),
    ("PRPA_IN201311UV02","subject/registrationRequest/subject1/patient/id/item","extension"),
    ("PRPM_IN401030UV01","subject/registrationRequest/subject1/assignedEntity/id/item","extension"),
    ("PRPM_IN301010UV01","subject/registrationRequest/subject1/healthCareProvider/id/item","extension"),
    ("PRVS_IN000001UV01","subject/registrationRequest/subject1/valueSet/id","extension"),
    ("RCMR_IN000002UV02","subject/clinicalDocument/id/item","extension"),
    ("PRPA_IN201311UV02","subject/registrationRequest/subject1/patient/id/item","extension"),
    ("POOR_IN200901UV","subject/placerGroup/author/time","value"),
    ("POOR_IN200901UV","subject/observationRequest/id/item","extension"),
    ("PRSC_IN030101UV","subject/schedule/resourceSlot/id/item","extension"),
    ("POOR_IN200901UV","subject/placerGroup/statusCode","code"),
)
ref = DocumentRef(SourceToken("ws",1),"quoted")
ext = "controlActProcess/extension/component/observation/value/@value"


def sample(n, local=0):
    name,p,key = fixtures[n-1]
    ns = {1:"urn:hl7-org:v3",7:"www.chiss.org.cn"}.get(n,"https://www.chiss.org.cn")
    root=ET.Element(name,ITSVersion="XML_1.0",xmlns=ns)
    ET.SubElement(root,"id",extension="local")
    ET.SubElement(root,"creationTime",value="20241201000000")
    ET.SubElement(root,"interactionId",extension=name)
    for tag in ("processingCode","processingModeCode","acceptAckCode","receiver","sender"):
        ET.SubElement(root,tag)
    act=ET.SubElement(root,"controlActProcess",classCode="CACT")
    node=act
    for k in p.split("/"):
        node=ET.SubElement(node,k)
    node.set(key,{8:"20241201100000",11:"active"}.get(n,f"id{n}"))
    if local:
        extension=ET.SubElement(act,"extension")
        for i in range(local):
            obs=ET.SubElement(ET.SubElement(extension,"component"),"observation")
            ET.SubElement(obs,"code",code="X")
            ET.SubElement(obs,"value",value="示例𝄞"+str(i),unit="unit")
    ET.indent(root)
    return ET.tostring(root,encoding="utf-8")


def load(raw,n,**kw):
    return read_wst846(SourceSet({"m":raw}),ref,part=n,edition=kw.pop("edition","2024"),**kw)

from InstructionX_UIKit.medical import Wst846MessageView
w = Wst846MessageView()
events=[]
w.path_selected.connect(events.append)
doc=load(sample(3,2000),3,template=wst_template(3,revision="r1",
         fields={ext:{"type":"ST","label":"扩展字段","source":"实验"}}))
assert len(doc.index.nodes)>10000
w.set_document(doc)
expose(w,950,573)
items=doc.paths(ext)
for i in (0,1734,7,41,1999,999):
    assert w.select_path(items[i],emit=True)
    assert w._raw.textCursor().selectedText()=="示例𝄞"+str(i)
    assert events[-1]["location"].mapping=="r1"
    assert events[-1]["location"].fields[1]==ext
    assert w.select_bytes(*doc.location(doc.identity).fields[-1],emit=True)
    assert w.current_path==doc.identity and w._tree.rows.path(w._tree.currentIndex())==doc.identity
    settle(10)
theme.set_mode("dark")
w.resize(390,540)
w.set_read_only(True)
for mode in (0,1,2):
    w.set_mode(mode)
    settle(15)
w.set_document(load(sample(3),3,edition="unknown"))
settle()
assert w._issue.isVisible() and w._raw.isVisible() and not w._bottom.isVisible()
assert not w.current_path and not w._tree.rows.fields.nodes
assert not w.select_path(doc.identity)
assert all(not k.text() and not k.accessibleName() for _,k in w._items)
w.clear()
assert not w._raw.toPlainText()
dispose(w)
print("WS/T 846 超万节点、分册映射修订、选区反查、换版清除与主题通过")
