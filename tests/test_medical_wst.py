# -*- coding: utf-8 -*-
"""WS/T 846 各册代表结构及本地变体。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")



from unittest.mock import patch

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

with patch("socket.socket.connect",side_effect=AssertionError("network")):
    for n in range(1,12):
        r = load(sample(n),n)
        assert not r.issue and r.identity and r.part==n,(n,r.issue)
        value = r.index.nodes[r.identity]
        assert value.metadata["path"]=="controlActProcess/"+fixtures[n-1][1]+"/@"+fixtures[n-1][2]
        assert r.raw[slice(*r.location(r.identity).fields[-1])].decode()==value.value
        variant=sample(n,2)
        cfg=wst_template(n,revision="site-7",fields={ext:{"label":"值","type":"ST","unit":"unit"}})
        d=load(variant,n,template=cfg)
        assert len(d.paths(ext))==2 and d.location(d.paths(ext)[1]).mapping=="site-7"
        assert d.index.nodes[d.paths(ext)[0]].mapped=="值"
        assert d.index.nodes[d.paths(ext)[1]].value=="示例𝄞1"
        assert d.index.nodes[d.paths(ext[:-5]+"unit")[0]].value=="unit"
        assert d.paths(ext)[1] in d.extensions
        u=load(variant,n)
        assert u.index.nodes[u.paths(ext)[1]].mapped=="" and u.template.revision!="site-7"
        bad=load(variant,n,edition="2025")
        assert not bad.index.nodes and bad.template is None and bad.raw==variant and bad.issue=="wst.version"
        print("分册",n,"独立消息与本地变体通过")
    assert load(sample(8),9).issue=="wst.payload"
    assert load(sample(9),11).issue=="wst.payload"
    assert load(sample(7),2).issue=="wst.root"
    assert load(sample(3),3,template=wst_template(2)).issue=="wst.template"
    assert load(sample(3),3,service="Unlisted").issue=="wst.template"
    assert load(sample(3).replace(b'XML_1.0',b'old'),3).issue=="wst.root"
    assert load(sample(3).replace(b'extension="PRPM',b'extension="WRONG'),3).issue=="wst.identity"
    rejects(lambda:load(b'<!DOCTYPE x><x/>',5),"xml.restricted")
print("WS/T 846 分册、扩展原文、字典修订、根和版本隔离通过")
