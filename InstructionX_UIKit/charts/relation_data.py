# -*- coding: utf-8 -*-
"""显式关系快照。旧版分离的 data、nodes、links 与插件输入保持原路径。"""

from math import isfinite
from numbers import Integral, Real


def _ref(value):
    if isinstance(value,bool) or not isinstance(value,(str,Integral)) or value=="":
        raise ValueError("节点和边标识需要非空字符串或整数")
    return value


def relation(opt):
    raw = opt.get("data")
    if raw is None:
        return [],[]
    if not isinstance(raw,dict) or set(raw) != {"nodes","links"}:
        raise ValueError("关系快照需要同时提供 nodes 和 links")
    nodes,links = raw["nodes"],raw["links"]
    if not isinstance(nodes,(list,tuple)) or not isinstance(links,(list,tuple)):
        raise TypeError("节点与连接需要列表")
    positions,labels,normalized = {},set(),[]
    for i,item in enumerate(nodes):
        node = item if isinstance(item,dict) else {"name":item}
        ident = _ref(node.get("id",node.get("name")))
        name = str(node.get("name",ident))
        if ident in positions or not name or name in labels:
            raise ValueError(f"nodes[{i}] 标识或显示名称重复")
        size = node.get("symbolSize",1.)
        if not isinstance(size,Real) or not isfinite(size) or size<0:
            raise ValueError(f"nodes[{i}] 节点尺寸无效")
        positions[ident] = i
        labels.add(name)
        normalized.append(dict(node,name=name))
    result,seen = [],set()
    for i,link in enumerate(links):
        if not isinstance(link,dict):
            raise TypeError(f"links[{i}] 需要源和目标")
        source,target = _ref(link.get("source")),_ref(link.get("target"))
        if source not in positions or target not in positions or source==target:
            raise ValueError(f"links[{i}] 连接端点无效")
        ident = _ref(link.get("id",i))
        weight = link.get("value",1.)
        if ident in seen or not isinstance(weight,Real) or not isfinite(weight) or weight<0:
            raise ValueError(f"links[{i}] 标识或流量无效")
        seen.add(ident)
        result.append(dict(link,source=positions[source],target=positions[target],value=weight))
    return normalized,result


def revise_network(snapshot,patch):
    """节点删除一并清除悬空边，新增和已有 ID 的更新组成一个待校验快照。"""
    from .frames import owned, revise
    if not isinstance(snapshot,dict) or set(snapshot)!={"nodes","links"}:
        raise ValueError("编辑需要关系快照")
    removed = {}
    result = {}
    for name,key in (("nodes","Nodes"),("links","Links")):
        deletes = patch.get("remove"+key,())
        additions = patch.get("add"+key,())
        if not isinstance(deletes,(list,tuple)) or not isinstance(additions,(list,tuple)):
            raise TypeError("新增或移除需要按列表给出")
        ids = [_ref(v) for v in deletes]
        removed[name] = set(ids)
        current = snapshot[name]
        if ids or additions:
            if any(not isinstance(v,dict) or "id" not in v for v in current):
                raise ValueError("增删需要显式稳定 id")
            if len(ids)!=len(removed[name]) or removed[name]-{v["id"] for v in current}:
                raise ValueError("待移除标识重复或不存在")
            if any(not isinstance(v,dict) or "id" not in v for v in additions):
                raise ValueError("新增关系需要显式稳定 id")
        copy = revise(current,{"items":patch[name]}) if name in patch else current
        result[name] = [v for v in copy if not removed[name] or v["id"] not in removed[name]]
        if name=="links" and removed["nodes"]:
            result[name] = [v for v in result[name] if v["source"] not in removed["nodes"]
                            and v["target"] not in removed["nodes"]]
        result[name].extend(owned(additions))
    return result
