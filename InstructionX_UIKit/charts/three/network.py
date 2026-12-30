# -*- coding: utf-8 -*-
"""三维关系图。保留宿主给定的位置和节点 ID，分组收拢只改变可见几何。"""

from collections import defaultdict
from math import isfinite
import numpy as np

from ...theme import T
from ..primitives import ink
from .geometry import Batch, series_type, xyz


def _key(key):
    if not isinstance(key,(str,int,np.integer)) or key=="":
        raise ValueError("节点、组和边标识需要非空字符串或整数")
    return key


def _nonnegative(value):
    if not isfinite(value) or value<0:
        raise ValueError("权重需要非负有限值")
    return value


def _draw_path(start,end,center_a,center_b,bundle,loop_radius):
    if np.array_equal(start,end):
        t = np.linspace(0.,2.*np.pi,25)
        return start+loop_radius*np.column_stack((1-np.cos(t),np.zeros(len(t)),np.sin(t)))
    if bundle==0:
        return np.stack([start,end])
    u = np.linspace(0.,1.,13)[:,None]
    a = 1-u
    spine = a**3*start+3*a*a*u*center_a+3*a*u*u*center_b+u**3*end
    return bundle*spine+(1-bundle)*(a*start+u*end)


@series_type("network3D")
def network(obj,opt,data,palette):
    if not isinstance(data,dict):
        raise ValueError("关系图需要 nodes 和 edges")
    nodes,edges = data.get("nodes",[]),data.get("edges",[])
    lookup,groups,group_of,points = {},defaultdict(list),[],[]
    for i,record in enumerate(nodes):
        if not isinstance(record,dict):
            raise ValueError(f"nodes[{i}] 需要 id 和 position")
        key = _key(record["id"])
        if key in lookup:
            raise ValueError(f"nodes[{i}] 节点标识重复")
        lookup[key]=i
        group = _key(record.get("group",0))
        groups[group].append(i)
        group_of.append(group)
        point = record.get("position",record.get("xyz",[record.get(k) for k in "xyz"]))
        points.append(point)
    if not points and not len(edges):
        return
    p = xyz(points,"nodes")
    centers = {group:p[members].mean(axis=0) for group,members in groups.items()}
    collapsed = set(opt.get("collapsedGroups",()))
    bundle = opt.get("bundle",0.)
    loop_radius = opt.get("loopRadius",.08*max(1.,np.ptp(p,axis=0).max()))
    if not 0<=bundle<=1 or not isfinite(loop_radius) or loop_radius<=0:
        raise ValueError("bundle 需要在 [0,1] 内，loopRadius 为正")
    ids = np.asarray(list(lookup),dtype=object)
    adjacency = {k:set() for k in lookup}
    drawn,proxy,members,values,sizes,colors,labels,radii = [],[],[],[],[],[],[],[]
    group_ids = {k:i for i,k in enumerate(groups)}
    for i,record in enumerate(nodes):
        group = group_of[i]
        subset = groups[group] if group in collapsed else [i]
        if i!=subset[0]:
            continue
        position = centers[group] if group in collapsed else p[i]
        drawn.append(position)
        proxy.append(i)
        members.append(ids[subset].tolist())
        value = sum(_nonnegative(nodes[j].get("value",1.)) for j in subset)
        size = _nonnegative(record.get("size",opt.get("symbolSize",12.)))
        sizes.append(size*min(4.,len(subset)**.5))
        values.append(value)
        color = ink(record.get("color",(opt.get("groupColors") or {}).get(group)),
                    palette[group_ids[group]%len(palette)])
        colors.append(color.getRgbF())
        if opt.get("showLabel",False) or "label" in record:
            radii.append(sizes[-1]*.5)
            labels.append((position,str(group if group in collapsed else record.get("label",ids[i]))))
    edge_ids,origins,tracks,weights,connections,seen = [],[],[],[],[],set()
    for j,edge in enumerate(edges):
        if not isinstance(edge,dict):
            raise ValueError(f"edges[{j}] 需要 source 和 target")
        src,dst = edge["source"],edge["target"]
        key = _key(edge.get("id",j))
        if src not in lookup or dst not in lookup or key in seen:
            raise ValueError(f"edges[{j}] 端点缺失或边标识重复")
        seen.add(key)
        weight = _nonnegative(edge.get("weight",1.))
        a,b = lookup[src],lookup[dst]
        ga,gb = group_of[a],group_of[b]
        adjacency[src].add(dst)
        adjacency[dst].add(src)
        if ga==gb and ga in collapsed:
            continue
        start = centers[ga] if ga in collapsed else p[a]
        end = centers[gb] if gb in collapsed else p[b]
        path = _draw_path(start,end,centers[ga],centers[gb],bundle,loop_radius)
        segments = np.stack((path[:-1],path[1:]),axis=1)
        count = len(segments)
        tracks.append(segments)
        edge_ids.extend([key]*count)
        origins.extend([j]*count)
        weights.extend([weight]*count)
        connections.extend([(src,dst)]*count)
    if tracks:
        width = _nonnegative(opt.get("edgeWidth",1.5))
        widths = np.maximum(.5,width*np.sqrt(weights))
        color = ink(opt.get("edgeColor"),T("color.text.tertiary"),opt.get("edgeOpacity",.75))
        obj.batches.append(Batch("line",np.concatenate(tracks),np.tile(color.getRgbF(),(len(origins),1)),
                          np.array(edge_ids,dtype=object),widths,np.array(weights),
                          {"rows":np.array(origins),"constant":True,"attributes":{
                           "role":np.broadcast_to("edge",(len(origins),)),"endpoints":np.asarray(connections,dtype=object)}}))
    proxy = np.asarray(proxy,int)
    obj.batches.append(Batch("point",np.asarray(drawn)[:,None],np.array(colors),ids[proxy],
                      np.array(sizes),np.asarray(values),{"rows":proxy,"constant":True,"attributes":{
                      "role":np.broadcast_to("node",(len(proxy),)),"members":members,
                      "group":np.array(group_of,dtype=object)[proxy],
                      "fixed":np.array([bool(nodes[j].get("fixed")) for j in proxy])}}))
    obj.meta.update(adjacency=adjacency,labels=labels,labelRadii=radii,lookup=lookup,positions=p,
                    baseColors=[b.colors.copy() for b in obj.batches],
                    emphasize=opt.get("highlightAdjacent",True))
    if opt.get("focusId") in adjacency:
        emphasize(obj,"node",opt["focusId"])


def emphasize(obj,role,key):
    """仅调整可见批次的颜色，选中对象位置信息用于换数后保留选择。"""
    if not obj.batches:
        return None
    adjacent = obj.meta["adjacency"]
    active,selected = set(),set()
    found = None
    for b in obj.batches:
        ids = np.flatnonzero(b.ids==key)
        if not len(ids) or (role=="node")!=(b.kind=="point"):
            continue
        index = ids[len(ids)//2]
        fields = b.meta["attributes"]
        if role=="node":
            selected.update(fields["members"][index])
            for k in selected:
                active.update((k,*adjacent[k]))
        else:
            active.update(fields["endpoints"][index])
        found = (b,index)
    for b,base in zip(obj.batches,obj.meta["baseColors"]):
        b.colors = base.copy()
        if found is None or not obj.meta["emphasize"]:
            continue
        if b.kind=="point":
            keep = np.array([bool(active.intersection(row)) for row in b.meta["attributes"]["members"]])
        elif role=="node":
            keep = np.array([bool(selected.intersection(pair)) for pair in b.meta["attributes"]["endpoints"]])
        else:
            keep = b.ids==key
        b.colors[~keep,3] *= .18
        if b is found[0]:
            b.colors[b.ids==key] = ink(T("color.primary")).getRgbF()
    from dataclasses import replace
    obj.batches[:] = [replace(b) for b in obj.batches]
    if found is not None:
        b,i = found
        return dict(value=float(b.values[i]),dataIndex=int(b.meta["rows"][i]),
                    world=b.vertices[i].mean(axis=0).tolist(),
                    **{k:np.asarray(v[i]).tolist() for k,v in b.meta["attributes"].items()})
