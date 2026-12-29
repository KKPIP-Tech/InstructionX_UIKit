# -*- coding: utf-8 -*-
"""WS/T 846 分册结构与机构字典隔离。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from dataclasses import replace
from InstructionX_UIKit.medical import WstCatalog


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


def catalog_read(catalog,raw,n,*,site="A",edition="2024",revision="r3",service=None):
    service = wst_template(n).service if service is None else service
    return catalog.read(SourceSet({"xm":raw}),ref,site=site,part=n,
                        edition=edition,service=service,revision=revision)

for n in range(1,12):
    raw=sample(n,1).replace(b"</controlActProcess>",
        b'<v:detail xmlns:v="urn:site">raw</v:detail></controlActProcess>')
    vendor="controlActProcess/{urn:site}detail"
    fields={ext:{"label":"A","unit":"u"}}
    tmpl=wst_template(n,revision="r3",fields=fields)
    catalog=WstCatalog([("A",tmpl),("A",replace(tmpl,revision="r2",fields={ext:{"label":"old"}})),
                        ("B",replace(tmpl,fields={vendor:{"label":"other"}}))])
    fields[ext]["label"]="changed"
    a=catalog_read(catalog,raw,n)
    assert a.site=="A" and not a.issue
    data=a.paths(ext)[0]
    path=a.paths(vendor)[0]
    assert a.index.nodes[data].mapped=="A" and data not in a.unmapped_extensions
    assert path in a.unmapped_extensions and a.index.nodes[path].value=="raw"
    assert a.index.nodes[path].metadata["namespace"]=="urn:site"
    assert raw[slice(*a.location(path).fields[-1])]==b"raw"
    b=catalog_read(catalog,raw,n,site="B")
    assert b.index.nodes[data].mapped=="" and data in b.unmapped_extensions
    assert b.index.nodes[path].mapped=="other" and path not in b.unmapped_extensions
    assert catalog_read(catalog,raw,n,revision="r2").index.nodes[data].mapped=="old"
    for k in [dict(site="C"),dict(service="wrong"),dict(revision="r1"),dict(edition="2025")]:
        bad=catalog_read(catalog,raw,n,**k)
        assert bad.issue==("wst.version" if "edition" in k else "wst.template")
        assert bad.raw==raw and not bad.index.nodes and not bad.identity and bad.template is None
    assert catalog_read(WstCatalog([]),raw,n).issue=="wst.template"
    rejects(lambda:WstCatalog([("A",tmpl),("A",tmpl)]),"wst.duplicate")
    rejects(lambda:replace(tmpl,fields=1),"wst.template")
mix=sample(8).replace(b'</placerGroup>',b'<statusCode code="active"/></placerGroup>')
assert load(mix,8).issue==load(mix,11).issue=="wst.payload"
assert load(sample(5).replace(b'extension="id5"',b'extension=""'),5).issue=="wst.payload"
spoof=sample(2).replace(b'extension="id2"',b'xmlns:other="https://www.chiss.org.cn" other:extension="id2"')
assert load(spoof,2).issue=="wst.payload"
print("11 册机构、修订、字段、命名空间和未映射扩展隔离通过")

# 可选本机样本。由宿主提供已脱敏的 XML，测试日志只含分册、类型和核对数量。
if os.environ.get("UIKIT_WST_REFERENCES"):
    import hashlib
    import json
    from InstructionX_UIKit.medical import WstTemplate
    folder=Path(os.environ["UIKIT_WST_REFERENCES"]).resolve(strict=True)
    entries=json.loads((folder/"references.json").read_text(encoding="utf8"))
    covered=set()
    for row in entries:
        n=row["part"]
        kind=row["kind"]
        assert 1<=n<=11 and kind in ("local","appendix")
        xml=(folder/row["file"]).resolve(strict=True)
        assert xml.is_relative_to(folder) and xml.stat().st_size<=128 << 20
        raw=xml.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==row["sha256"]
        tmpl=WstTemplate(**row["template"]) if kind=="local" else wst_template(n)
        assert tmpl.part==n
        doc=catalog_read(WstCatalog([(row["site"],tmpl)]),raw,n,site=row["site"],
                         service=tmpl.service,revision=tmpl.revision)
        assert not doc.issue and doc.identity and row["checks"]
        for item in row["checks"]:
            positions=doc.paths(item["path"])
            assert len(positions)==item["count"]
            path=positions[item["index"]]
            node=doc.index.nodes[path]
            assert node.metadata["namespace"]==item["namespace"]
            assert node.value==item["value"] and node.metadata.get("unit","")==item.get("unit","")
            assert (path in doc.unmapped_extensions)==item.get("unmapped",False)
            a,b=doc.location(path).fields[-1]
            assert raw[a:b].decode("utf8")==item.get("raw",item["value"])
        covered.add((n,kind))
        print("核对完成",n,kind,len(row["checks"]))
    required=set(range(1,12))
    assert {n for n,k in covered if k=="appendix"}==required
    local = {n for n, kind in covered if kind == "local"}
    if os.environ.get("UIKIT_WST_REQUIRE_LOCAL") == "1":
        assert local == required, ("缺少本地变体的分册", sorted(required-local))
    elif local != required:
        print("[跳过] 机构本地变体未覆盖的分册", sorted(required-local))
elif os.environ.get("UIKIT_WST_REQUIRE_LOCAL") == "1":
    raise AssertionError("要求本地变体时须配置 UIKIT_WST_REFERENCES")
else:
    print("[跳过] 未配置 UIKIT_WST_REFERENCES，未核对外部附录与机构变体")
