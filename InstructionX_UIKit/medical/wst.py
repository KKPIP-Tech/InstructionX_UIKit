# -*- coding: utf-8 -*-
"""WS/T 846—2024 分册结构索引，严格按宿主选择的模板和命名空间展开。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from ._field_index import FieldIndex
from ._xml import parse_xml
from .documents import FieldTree
from .models import DocumentRef
from .source import CancelToken, MedicalError, SourceSet


_REG = "subject/registrationRequest/subject1/"
_STANDARDS = {
    1: ("", "QUMT_IN020040UV01", "extension/component/observation/code/@code"),
    2: ("PatientInfoRegister","PRPA_IN201311UV02",_REG+"patient/id/item/@extension"),
    3: ("OrganizationInfoRegister","PRPM_IN401030UV01",_REG+"assignedEntity/id/item/@extension"),
    4: ("ProviderInfoRegister","PRPM_IN301010UV01",_REG+"healthCareProvider/id/item/@extension"),
    5: ("TerminologyRegister","PRVS_IN000001UV01",_REG+"valueSet/id/@extension"),
    6: ("DocumentRegister","RCMR_IN000002UV02","subject/clinicalDocument/id/item/@extension"),
    7: ("EncounterCardInfoAdd","PRPA_IN201311UV02",_REG+"patient/id/item/@extension"),
    8: ("OrderInfoAdd","POOR_IN200901UV","subject/placerGroup/author/time/@value"),
    9: ("ExamAppInfoAdd","POOR_IN200901UV","subject/observationRequest/id/item/@extension"),
    10: ("SourceAndScheduleInfoAdd","PRSC_IN030101UV","subject/schedule/resourceSlot/id/item/@extension"),
    11: ("OrderFillerStatusInfoUpdate","POOR_IN200901UV","subject/placerGroup/statusCode/@code"),
}
_SECTIONS = ("transport","control","body","extension")
_NS = "https://www.chiss.org.cn"


@dataclass(frozen=True, slots=True)
class WstTemplate:
    """宿主授权的单项服务结构。路径相对于消息根，属性段以 @ 开头。"""

    part: int
    edition: str
    service: str
    root: str
    namespace: str
    identity: str
    revision: str
    fields: object = field(default_factory=dict)

    def __post_init__(self):
        if (type(self.part) is not int or self.part not in _STANDARDS or self.edition!="2024"
                or not all(_identifier(x) for x in (self.namespace, self.root, self.revision))
                or not isinstance(self.identity, str) or not isinstance(self.service, str)
                or not isinstance(self.fields, Mapping) or len(self.fields) > 65536
                or not self.identity.startswith("controlActProcess/")
                or self.part!=1 and not _identifier(self.service)):
            raise MedicalError("wst.template")
        result = {}
        for path,fields in self.fields.items():
            if not isinstance(path,str) or not path or len(path)>8192 or not isinstance(fields,Mapping):
                raise MedicalError("wst.fields")
            if any(k not in ("label","type","constraint","cardinality","source","unit")
                   or not isinstance(v,str) or len(v)>1024 for k,v in fields.items()):
                raise MedicalError("wst.fields")
            result[path] = MappingProxyType(dict(fields))
        object.__setattr__(self,"fields",MappingProxyType(result))


class WstCatalog:
    """按机构、分册、版本、服务与修订精确选用宿主提供的模板快照。"""

    def __init__(self, entries):
        entries_by_key = {}
        for site, template in entries:
            if (not _identifier(site) or not isinstance(template, WstTemplate)
                    or len(entries_by_key) >= 4096):
                raise MedicalError("wst.template")
            key = (site, template.part, template.edition, template.service, template.revision)
            if key in entries_by_key:
                raise MedicalError("wst.duplicate")
            entries_by_key[key] = template
        self._templates = MappingProxyType(entries_by_key)

    def read(self, source, ref, *, site, part, edition, service, revision, cancel=None):
        """找不到精确匹配时仅保留原文。宿主须先允许读取该消息。"""
        if not all(isinstance(k, str) for k in (site, edition, service, revision)):
            raise MedicalError("wst.template")
        key = (site, part, edition, service, revision)
        template = self._templates.get(key) if type(part) is int else None
        doc = read_wst846(source, ref, part=part, edition=edition, service=service,
                         template=template if template is not None else False, cancel=cancel)
        return replace(doc, site=site)


def _identifier(value):
    return isinstance(value, str) and 0 < len(value) <= 1024 and value.strip() == value


def wst_template(part,*,revision="2024-A.1",fields=None):
    """按分册返回总则附录 A 扩展结构或第 2 至 11 册各一项 A.1.1 请求结构。"""
    if type(part) is not int or part not in _STANDARDS:
        raise MedicalError("wst.part")
    service,root,path = _STANDARDS[part]
    ns = {1:"urn:hl7-org:v3",7:"www.chiss.org.cn"}.get(part,_NS)
    return WstTemplate(part,"2024",service,root,ns,"controlActProcess/"+path,revision,{} if fields is None else fields)


@dataclass(frozen=True, slots=True)
class WstDocument:
    """消息结构与已授权的本地字段说明。不可识别时不沿用任何映射。"""

    ref: DocumentRef
    raw: bytes = field(repr=False)
    part: int
    edition: str
    template: WstTemplate | None
    index: FieldIndex
    issue: str = ""
    identity: tuple = ()
    extensions: tuple = ()
    unmapped_extensions: tuple = ()
    site: str = ""

    def location(self,path):
        """取得分册、实际 XML 字段路径、字节范围和字典修订。"""
        node = self.index.nodes.get(tuple(path))
        if not node or not self.template or node.span is None:
            raise MedicalError("wst.path")
        return replace(self.ref,parser=f"WS/T 846.{self.part}-{self.edition}",
                       mapping=self.template.revision,
                       fields=(tuple(path),node.metadata["path"],node.metadata["value_span"]))

    def paths(self,xml_path):
        """按相对消息根的字段路径获取全部重复位置。"""
        return tuple(p for p,n in self.index.nodes.items() if n.metadata.get("path")==xml_path)


def read_wst846(source,ref,*,part,edition,template=None,service=None,cancel=None):
    """分册、版本、模板、根、交互标识和必需路径全部匹配时才建立结构。"""
    if not isinstance(ref,DocumentRef):
        raise MedicalError("wst.ref")
    limits = source.limits
    cancel = cancel or CancelToken(limits.timeout_ms)
    if source.size()>min(limits.decoded_bytes,128<<20):
        raise MedicalError("limit")
    raw = source.read(cancel=cancel)

    def fallback(reason):
        return WstDocument(ref,raw,part,edition,None,FieldIndex(None),"wst."+reason)

    if type(part) is not int or part not in _STANDARDS or edition!="2024":
        return fallback("version")
    if template is None:
        template = wst_template(part)
    if (not isinstance(template,WstTemplate) or template.part!=part or template.edition!=edition
            or service is not None and service!=template.service):
        return fallback("template")
    root = parse_xml(SourceSet({"xml":raw},limits=limits),cancel)
    if root.name!=template.root or root.space!=template.namespace or root.attr("ITSVersion")!="XML_1.0":
        return fallback("root")
    controls = [n for n in root.elements("controlActProcess") if n.space==root.space]
    ids = [n for n in root.elements("interactionId") if n.space==root.space]
    if len(controls)!=1 or len(ids)!=1 or ids[0].attr("extension")!=template.root:
        return fallback("identity")
    groups = {k:[] for k in _SECTIONS}
    serial = 0

    def field_node(node,parent,section):
        nonlocal serial
        serial += 1
        if serial%256==1:
            cancel.check()
        foreign = bool(node.space) if node.attribute else node.space != root.space
        local = ("{"+node.space+"}" if foreign else "")+node.name
        key = ("@" if node.attribute else "")+local
        path = parent+"/"+key if parent else key
        if (foreign or not node.attribute and node.name=="extension") and node.space!="http://www.w3.org/2001/XMLSchema-instance":
            section = "extension"
        info = template.fields.get(path,{})
        meta = dict(path=path,namespace=node.space,section=section,attribute=node.attribute,
                    value_span=node.content if node.attribute or not node.children and node.text else node.span,
                    **info)
        return FieldTree(key,node.text.strip() if not node.attribute else node.text,
                         tuple(field_node(child,path,section) for child in node.children),
                         node.span,"utf8",info.get("label",""),meta)

    for child in root.children:
        if child is not controls[0]:
            groups["transport"].append(field_node(child,"","transport"))
    for node in controls[0].children:
        if not node.attribute and (node.name=="extension" or node.space!=root.space):
            section = "extension"
        elif not node.attribute and node.name in ("subject","queryByParameter"):
            section = "body"
        else:
            section = "control"
        groups[section].append(field_node(node,"controlActProcess",section))
    nodes = tuple(FieldTree(section,children=tuple(groups[section]),metadata={"section":section})
                  for section in _SECTIONS)
    tree = FieldIndex(FieldTree(root.name,children=nodes),cancel)
    selected = ()
    extensions = []
    unmapped = []
    # 三种服务的消息根和交互标识相同，拒绝混合多个标准载荷的请求。
    others = {"controlActProcess/"+p for _,name,p in _STANDARDS.values()
              if name==root.name and part in (8,9,11)}
    if template.identity not in others:
        others.clear()
    others.discard(template.identity)
    for path,node in tree.nodes.items():
        name = node.metadata.get("path")
        if name in others:
            return fallback("payload")
        if name==template.identity and not selected and node.value.strip():
            selected = path
        if node.span and node.metadata["section"]=="extension" and (node.metadata["attribute"]
                or node.value or not node.children):
            extensions.append(path)
            if name not in template.fields:
                unmapped.append(path)
    if not selected:
        return fallback("payload")
    cancel.check()
    return WstDocument(ref,raw,part,edition,template,tree,identity=selected,
                       extensions=tuple(extensions),unmapped_extensions=tuple(unmapped))
