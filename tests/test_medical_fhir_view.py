# -*- coding: utf-8 -*-
"""FHIR 资源定位与宿主提供的结果和报告。"""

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


from unittest.mock import patch
from InstructionX_UIKit.medical import (
    FhirResourceView, ResultTableModel, MeasurementReportView, MeasurementReport, ReportItem, DisplayEvent,
)

from InstructionX_UIKit.medical import SourceSet, SourceToken, DocumentRef, read_fhir, MedicalError
from json import dumps

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("bundle",3),"record",2)
pt = dict(resourceType="Patient",id="a",active=True)
obs = dict(resourceType="Observation",id="a",subject=dict(reference="Patient/a"),
           extension=[dict(url="urn:local:unknown",valueString="未知𝄞")],
           code=dict(text="Test"),valueQuantity=dict(value=1.20,unit="U"))
report = dict(resourceType="DiagnosticReport",id="r",result=[dict(reference="Observation/a")])
xml = """<Bundle xmlns="http://hl7.org/fhir">
 <type value="collection"/>
 <entry><resource><Patient><id value="a"/><active value="true"/></Patient></resource></entry>
 <entry><resource><Observation>
   <id value="a"/><extension url="urn:local:unknown"><valueString value="未知𝄞"/></extension>
   <code><text value="Test"/></code>
   <subject><reference value="Patient/a"/></subject>
   <valueQuantity><value value="1.2000"/><unit value="U"/></valueQuantity>
 </Observation></resource></entry>
 <entry><resource><DiagnosticReport><id value="r"/>
   <result><reference value="Observation/a"/></result>
 </DiagnosticReport></resource></entry>
</Bundle>""".replace("\n","\r\n").encode()


def bundle(*items,base=""):
    entries = [dict(resource=x) for x in items]
    if base:
        for entry,x in zip(entries,items):
            entry["fullUrl"]=base+x["resourceType"]+"/"+x["id"]
    return dumps(dict(resourceType="Bundle",type="collection",entry=entries),
                 ensure_ascii=False,indent=2).replace("1.2,","1.2000,").encode()


def load(raw,fmt="json",**kw):
    return read_fhir(SourceSet({"item":raw}),ref,format=fmt,**kw)

w = FhirResourceView()
expose(w,968,560)
targets, fields = [],[]
w.reference_requested.connect(targets.append)
w.field_selected.connect(fields.append)
with patch("socket.socket.connect",side_effect=AssertionError("network")):
    for fmt,raw in (("json",bundle(pt,obs,report)),("xml",xml)):
        d=load(raw,fmt)
        w.set_document(d)
        subject,report_link=d.links.values()
        assert w.select_path(subject.path,emit=True) and w.activate_reference()
        assert w.current_path==subject.target and targets[-1]["literal"]=="Patient/a"
        assert fields[-1]["location"]==d.location(subject.target)
        assert w.select_bytes(raw.index(b"Observation/a"),emit=True)
        assert w.current_path==report_link.path
        assert w.activate_reference() and w.current_path==report_link.target
        quantity=d.index.one(w.current_path,"valueQuantity")
        val=d.index.one(quantity,"value")
        w.select_path(val,emit=True)
        key=fields[-1]["location"]
        text=d.index.nodes[val].value
        model=ResultTableModel(w)
        model.set_columns([("value","原值")])
        model.set_document(ref.token,[DisplayEvent(key,{"value":text})])
        assert model.index_for(key.key,"value").data(Qt.UserRole).ref==key
        view=MeasurementReportView()
        r=MeasurementReport(d.location(report_link.path),[
            ReportItem((1,),"CONTAINER"),ReportItem((1,1),"NUM",value=text,original=key)])
        view.set_document(r,path=(1,1))
        w.select_path(r.items[(1,1)].original.fields[1])
        assert "1.2000" in w._raw.textCursor().selectedText()
        dispose(view)
    ext=load(bundle(dict(obs,subject=dict(reference="https://remote.test/Patient/a"))))
    w.set_document(ext,selected=next(iter(ext.links)))
    w.activate_reference()
    assert targets[-1]["state"]=="external" and w.current_path==targets[-1]["path"]
    many=load(bundle(*(dict(pt,id=str(k)) for k in range(5000))))
    w.set_document(many)
    for key in (1,5000,2627,1501,21):
        p=(0,1+key,0)
        assert w.select_path(p)
        settle(12)
        assert w._tree.rows.path(w._tree.currentIndex())==p and w._tree.visualRect(w._tree.currentIndex()).isValid()
    theme.set_mode("dark")
    w.resize(392,502)
    settle()
    w.clear()
    assert not w.current_path and not w._raw.toPlainText() and not w._preview.toPlainText()
dispose(w)
print("FHIR 双格式定位、H03 与 A06 关联、外部请求信号和五千条虚拟资源通过")
