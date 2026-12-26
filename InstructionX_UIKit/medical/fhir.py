# -*- coding: utf-8 -*-
"""FHIR R4 的本地 JSON 与 XML 字段树，仅在已交付的资源集合中定位引用。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
import re
from types import MappingProxyType

from ._field_index import FieldIndex
from ._json import parse_json
from ._xml import parse_xml
from .documents import FieldTree
from .models import DocumentRef
from .source import CancelToken, MedicalError, SourceSet


_NS = "http://hl7.org/fhir"
_XHTML = "http://www.w3.org/1999/xhtml"
_KIND = re.compile("[A-Z][A-Za-z0-9]{0,63}")
_REL = re.compile(r"([A-Z][a-zA-Z0-9]*)/([A-Za-z0-9.-]+)(?:/_history/([A-Za-z0-9.-]+))?")


@dataclass(frozen=True, slots=True)
class FhirResource:
    """一项资源在原件中的位置，保留原始类型、逻辑 ID、版本和 Bundle 入口。"""

    path: tuple
    resource_type: str
    identifier: str
    version: str = ""
    full_url: str = ""
    container: tuple = ()


@dataclass(frozen=True, slots=True)
class FhirLink:
    """解析结果不持有目标子树，循环引用不会造成递归展开。"""

    path: tuple
    literal: str = field(repr=False)
    state: str
    target: tuple = ()
    host: DocumentRef | None = None


def _json_tree(root, cancel):
    def convert(node, name):
        children = []
        if node.kind=="object":
            for child in node.children:
                if not child.key:
                    raise MedicalError("fhir.field")
                if child.kind=="array":
                    for item in child.children:
                        children.append(convert(item,child.key))
                    if not child.children:
                        children.append(FieldTree(child.key,span=child.span,metadata={"empty":True}))
                else:
                    children.append(convert(child,child.key))
        elif node.kind=="array":
            raise MedicalError("fhir.array")
        meta = {"value_span":node.span,"kind":node.kind}
        if name in ("resource","contained","$"):
            kind = node.child("resourceType")
            if kind:
                if kind.kind!="string" or not _KIND.fullmatch(kind.value):
                    raise MedicalError("fhir.type")
                meta["type"] = kind.value
        if name=="$":
            if "type" not in meta:
                raise MedicalError("fhir.resource")
            name = meta["type"]
        if not len(children)%256:
            cancel.check()
        return FieldTree(name,node.value,tuple(children),(node.key_start,node.span[1]),"utf8",metadata=meta)
    return convert(root,"$")


def _xml_tree(root,cancel):
    def convert(node, name, *, resource=False):
        if node.space==_XHTML and node.name=="div":
            return FieldTree("div",span=node.span,encoding="utf8",metadata={"kind":"xhtml"})
        if node.space!=_NS:
            raise MedicalError("fhir.namespace")
        if not resource and name in ("resource","contained"):
            values = tuple(node.elements())
            if len(values)!=1:
                raise MedicalError("fhir.resource")
            return convert(values[0],name,resource=True)
        fields = []
        val,where = "",node.span
        meta = {}
        if resource:
            if not _KIND.fullmatch(node.name):
                raise MedicalError("fhir.type")
            meta["type"] = node.name
        for child in node.children:
            if child.attribute:
                if child.name=="value" and not child.space:
                    val,where = child.text,child.content
                else:
                    fields.append(FieldTree(child.name,child.text,span=child.span,encoding="utf8",
                                            metadata={"value_span":child.content,"kind":"attribute",
                                                      "namespace":child.space}))
            else:
                fields.append(convert(child,child.name))
        if not len(fields)%256:
            cancel.check()
        meta.update(value_span=where,kind="element")
        return FieldTree(name,val,tuple(fields),node.span,"utf8",metadata=meta)
    return convert(root,root.name,resource=True)


class FhirDocument:
    """同一份序列化原文中的资源、扩展与本地引用。不加载网络地址。"""

    def __init__(self,ref,raw,format,root,cancel,targets):
        self.ref, self.raw, self.format = ref,raw,format
        self.index = tree = FieldIndex(root,cancel)
        if tree.nodes[(0,)].metadata.get("type")=="Bundle":
            for entry in tree.named((0,),"entry"):
                tree.one(entry,"resource")
        by_url, by_id, contained = defaultdict(list),defaultdict(list),defaultdict(list)
        resources, owners, links = {},{},{}
        for i,(path,node) in enumerate(tree.nodes.items()):
            if not i%512:
                cancel.check()
            owner = owners.get(path[:-1],())
            kind = node.metadata.get("type")
            if kind:
                parent = tree.nodes.get(path[:-1])
                cid = owner if node.key=="contained" else ()
                full = tree.value(path[:-1],"fullUrl") if parent and parent.key=="entry" else ""
                rid = tree.value(path,"id")
                version = tree.value(tree.one(path,"meta"),"versionId")
                if rid and not re.fullmatch(r"[A-Za-z0-9.-]{1,64}",rid):
                    raise MedicalError("fhir.id")
                if len(full)>8192 or len(version)>64:
                    raise MedicalError("fhir.limit")
                resources[path] = FhirResource(path,kind,rid,version,full,cid)
                if cid and rid:
                    contained[cid,rid].append(path)
                elif not cid:
                    if full:
                        by_url[full].append(path)
                    if rid:
                        by_id[kind+"/"+rid].append(path)
                owner = path
            owners[path] = owner
        targets = dict(targets or {})
        if not all(isinstance(v,DocumentRef) for v in targets.values()):
            raise MedicalError("fhir.host")
        for i,(path,node) in enumerate(tree.nodes.items()):
            if not i%512:
                cancel.check()
            if node.key!="reference" or not node.value:
                continue
            value = node.value
            if len(value)>8192:
                raise MedicalError("fhir.limit")
            scope = resources.get(owners[path])
            local,version = (), ""
            if value.startswith("#") and scope:
                root_path = scope.container or scope.path
                local = (root_path,) if value=="#" else contained.get((root_path,value[1:]),())
            elif match := _REL.fullmatch(value):
                rel = match[1]+"/"+match[2]
                version = match[3] or ""
                src = resources.get(scope.container,scope) if scope else None
                if src and src.full_url and src.full_url.startswith(("https://","http://")):
                    pieces = src.full_url.rsplit("/",2)
                    if len(pieces)==3 and pieces[1]==src.resource_type and pieces[2]==src.identifier:
                        local = by_url.get(pieces[0]+"/"+rel,())
                else:
                    local = by_id.get(rel,())
            else:
                literal,sep,version = value.rpartition("/_history/")
                local = by_url.get(literal if sep else value,())
                if not sep:
                    version = ""
            if version:
                local = tuple(p for p in local if resources[p].version==version)
            if len(local)==1:
                link = FhirLink(path,value,"local",local[0])
            elif local:
                link = FhirLink(path,value,"ambiguous")
            elif value in targets:
                link = FhirLink(path,value,"host",host=targets[value])
            else:
                link = FhirLink(path,value,"external" if ":" in value else "missing")
            links[path] = link
        self.resources = MappingProxyType(resources)
        self.links = MappingProxyType(links)
        self._owners = owners

    def resource_at(self,path):
        """返回包含此字段的最近资源。"""
        return self.resources.get(self._owners.get(tuple(path)))

    def trace(self,path,*,limit=32):
        """有界遍历本地引用，循环或次数上限时停止。"""
        if type(limit) is not int or not 1<=limit<=4096:
            raise MedicalError("fhir.limit")
        current = self.resource_at(path)
        if current is None:
            return ()
        edges = defaultdict(list)
        for link in self.links.values():
            if link.target:
                edges[self._owners[link.path]].append(link.target)
        pending,seen = [current.path],{}
        while pending and len(seen)<limit:
            p = pending.pop()
            if p not in seen:
                seen[p] = None
                pending.extend(reversed(edges[p]))
        return tuple(seen)

    def location(self,path):
        """给出可关联 H03 结果或 A06 报告的原文位置，不生成检验解释。"""
        path = tuple(path)
        res = self.resource_at(path)
        if not res:
            raise MedicalError("fhir.path")
        node = self.index.nodes[path]
        return DocumentRef(self.ref.token,self.ref.key,self.ref.revision,"FHIR R4",
                           self.ref.mapping,(res.path,path,node.metadata.get("value_span",node.span)))


def read_fhir(source,ref,*,format,version="R4",targets=None,cancel=None):
    """读取显式 R4 JSON 或 XML，外部引用仅匹配宿主已交付的索引。"""
    if version not in ("R4","4.0.1") or not isinstance(ref,DocumentRef):
        raise MedicalError("fhir.version")
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    if format=="json":
        root,raw = parse_json(source,cancel)
        root = _json_tree(root,cancel)
    elif format=="xml":
        if source.size()>min(source.limits.decoded_bytes,128<<20):
            raise MedicalError("limit")
        raw = source.read(cancel=cancel)
        root = _xml_tree(parse_xml(SourceSet({"r":raw},limits=source.limits),cancel),cancel)
    else:
        raise MedicalError("fhir.format")
    result = FhirDocument(ref,raw,format,root,cancel,targets)
    cancel.check()
    return result
