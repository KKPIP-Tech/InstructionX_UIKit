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
