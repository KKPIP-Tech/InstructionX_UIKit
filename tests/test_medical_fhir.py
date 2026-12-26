# -*- coding: utf-8 -*-
"""本地 R4 资源与引用。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")



from unittest.mock import patch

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

with patch("socket.socket.connect",side_effect=AssertionError("network")):
    for fmt,raw in (("json",bundle(pt,obs,report)),("xml",xml)):
        doc=load(raw,fmt)
        assert len(doc.resources)==4 and len(doc.links)==2
        tree=doc.index
        seen = {r.resource_type:p for p,r in doc.resources.items()}
        dest=seen["Observation"]
        value=tree.one(dest,"valueQuantity")
        assert tree.value(value,"value")=="1.2000" and tree.value(value,"unit")=="U"
        assert tree.value(tree.one(dest,"code"),"text")=="Test"
        ext = tree.one(dest,"extension")
        assert tree.value(ext,"url")=="urn:local:unknown" and tree.value(ext,"valueString")=="未知𝄞"
        s=tree.one(ext,"valueString")
        span=doc.location(s).fields[-1]
        assert raw[slice(*span)].decode().strip('"')=="未知𝄞" and tree.locate(*span)==s
        for link in doc.links.values():
            assert link.state=="local" and link.target==seen[link.literal.split("/")[0]]
            assert link.path==tree.locate(raw.index(link.literal.encode()))
        assert doc.trace(seen["DiagnosticReport"])==(seen["DiagnosticReport"],dest,seen["Patient"])
        assert doc.location(tree.one(value,"value")).fields[:2]==(dest,tree.one(value,"value"))
    circular=load(bundle(dict(pt,link=[dict(other=dict(reference="Observation/a"))]),obs))
    assert len(circular.trace((0,2,0)))==2
    assert len(circular.trace((0,2,0),limit=1))==1
    missing=load(bundle(pt,pt,obs,dict(report,result=[dict(reference="https://else.test/Observation/a")])))
    assert {l.state for l in missing.links.values()}=={"ambiguous","external"}
    branch=load(bundle(pt,obs,base="https://one.test/"))
    assert next(iter(branch.links.values())).state=="local"
    ext=load(bundle(dict(obs,subject=dict(reference="Patient/no"))),targets={"Patient/no":ref})
    assert next(iter(ext.links.values())).host==ref
    nested=load(dumps(dict(obs,subject=dict(reference="#a"),contained=[pt])).encode())
    inner=next(iter(nested.links.values()))
    assert inner.state=="local" and nested.resources[inner.target].resource_type=="Patient"
    assert nested.resources[inner.target].container==(0,)
    rejects(lambda:load(xml.replace(b'http://hl7.org/fhir',b'urn:bad'),"xml"),"fhir.namespace")
    rejects(lambda:load(b"{}"),"fhir.resource")
    rejects(lambda:load(b"{}",version="R5"),"fhir.version")
    rejects(lambda:load(b'<!DOCTYPE Bundle><Bundle/>',"xml"),"xml.restricted")
print("FHIR R4 双格式、原始小数、单位、扩展、类型同名、内含资源、循环与外部引用通过")
