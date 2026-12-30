# -*- coding: utf-8 -*-
"""关系层共享稳定节点和边、邻接追踪与选择。几何复用限于当前拓扑。"""

from collections import deque

from .axes import format_value
from .extensions import Layer
from .primitives import ink
from .relation_data import relation
from .styles import _number, _check, _color


def _key(node):
    return node.get("id",node["name"])


def _order(nodes,links):
    """桑基图需要无环流向。无入边节点按输入顺序保持稳定。"""
    n = len(nodes)
    children = [[] for _ in range(n)]
    indegree = [0]*n
    ranks = [0]*n
    for edge in links:
        a,b = edge["source"],edge["target"]
        indegree[b]+=1
        children[a].append(b)
    waiting = deque(i for i,c in enumerate(indegree) if not c)
    while waiting:
        a = waiting.popleft()
        for b in children[a]:
            indegree[b]-=1
            ranks[b] = max(ranks[b],ranks[a]+1)
            if not indegree[b]:
                waiting.append(b)
    if any(indegree):
        raise ValueError("桑基图需要无环流向")
    return ranks


class Network(Layer):
    grid = False
    view_state = (("active","activeId"),)

    @staticmethod
    def validate(opt,option):
        if opt.get("relationFrame") is not True:
            raise ValueError("关系图的 network 模式需要 relationFrame=True")
        nodes,links = relation(opt)
        if opt["type"]=="sankey":
            _order(nodes,links)
        for k in ("symbolSize","nodeWidth","nodeGap"):
            if k in opt:
                _number(opt[k],k)
        _number(opt.get("inactiveOpacity",.13),"inactiveOpacity",1.)
        for k,row in enumerate(nodes+links):
            if "color" in row:
                _color(row["color"],f"data[{k}].color")
            if "lineStyle" in row:
                _check(row["lineStyle"],f"data[{k}].lineStyle",opt["type"])
        if not isinstance(opt.get("label",{}),dict):
            raise ValueError("label 需要映射")

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        self.active = self._over = None
        self._data = None
        self._topology = None
        self._positions = {}
        self._geometry_cache = {}

    def _load(self):
        data = self.opt.get("data")
        if self._data is not None and self._data is data:
            return
        self.nodes,self.links = relation(self.opt)
        self._data = data
        self._keys = tuple(map(_key,self.nodes))
        self._edges = tuple(e.get("id",k) for k,e in enumerate(self.links))
        signature = self._keys,tuple((i,v["source"],v["target"]) for i,v in zip(self._edges,self.links))
        if signature!=self._topology:
            self._topology = signature
            self.indices = {("node",key):i for i,key in enumerate(self._keys)}
            self.indices.update({("link",key):i for i,key in enumerate(self._edges)})
            self.up = [[] for _ in self.nodes]
            self.down = [[] for _ in self.nodes]
            for j,edge in enumerate(self.links):
                self.up[edge["target"]].append(j)
                self.down[edge["source"]].append(j)
            if self.active not in self.indices:
                self.active = None
            if self._over not in self.indices:
                self._over = None
            self._geometry_cache.clear()
            self._arrange()
        self.income = [sum((self.links[j]["value"] for j in indices),0.) for indices in self.up]
        self.outcome = [sum((self.links[j]["value"] for j in indices),0.) for indices in self.down]

    def _focus(self):
        target = self._over or self.active
        j = self.indices.get(target)
        if j is None:
            return None,None
        track = self.opt["type"]=="sankey" or self.opt.get("focus")=="paths"
        linked = set()
        if target[0]=="node":
            a = b = j
        else:
            a,b = self.links[j]["source"],self.links[j]["target"]
            linked.add(j)
        known = {a,b}
        for start,adjacent,endpoint in ((a,self.up,"source"),(b,self.down,"target")):
            todo,seen = [start],{start}
            if not track and target[0]=="link":
                break
            while todo:
                root = todo.pop()
                for i in adjacent[root]:
                    linked.add(i)
                    index = self.links[i][endpoint]
                    known.add(index)
                    if track and index not in seen:
                        seen.add(index)
                        todo.append(index)
        return known,linked

    def _tone(self,i,focus):
        style = self.opt.get("itemStyle") or {}
        palette = self.chart.palette()
        rgb = self.nodes[i].get("color",style.get("color",palette[i%len(palette)]))
        a = style.get("opacity",1.)
        if focus is not None and i not in focus:
            a*=self.opt.get("inactiveOpacity",.13)
        return ink(rgb,opacity=a)

    def _edge_style(self,j,focus,source):
        edge = self.links[j]
        style = {**self.opt.get("lineStyle",{}),**edge.get("lineStyle",{})}
        alpha = style.get("opacity",.43)
        if focus is not None:
            alpha = max(.77,alpha) if j in focus else alpha*self.opt.get("inactiveOpacity",.13)
        c = ink(edge.get("color",style.get("color")),source)
        c.setAlphaF(alpha)
        return c,style.get("width",1.5)

    def _identify(self,j,shape,pos,color):
        item = self.links[j]
        a,b = item["source"],item["target"]
        value = item["value"]
        source,dest = self.nodes[a]["name"],self.nodes[b]["name"]
        self.hit(shape,j,value,pos,kind="link",color=color,id=("link",self._edges[j]),edgeId=self._edges[j],
                 source=self._keys[a],target=self._keys[b],sourceName=source,targetName=dest,
                 name=source+" → "+dest,rawValue=value,weight=value,
                 sourceShare=value/self.outcome[a] if self.outcome[a] else None,
                 targetShare=value/self.income[b] if self.income[b] else None,
                 selected=self.active==("link",self._edges[j]))

    def _node_hit(self,i,shape,pos,**meta):
        key = self._keys[i]
        v = self.nodes[i].get("value",max(self.income[i],self.outcome[i]))
        self.hit(shape,i,v,pos,kind="node",id=("node",key),nodeId=key,name=self.nodes[i]["name"],
                 rawValue=v,incoming=self.income[i],outgoing=self.outcome[i],
                 balance=self.income[i]-self.outcome[i],
                 upstream=[self._keys[self.links[j]["source"]] for j in self.up[i]],
                 downstream=[self._keys[self.links[j]["target"]] for j in self.down[i]],
                 selected=self.active==("node",key),**meta)

    def tooltip_value(self,hit):
        if hit["kind"]=="node":
            return f'{hit["name"]}   ·   ↘ {format_value(hit["incoming"])}   ↗ {format_value(hit["outgoing"])}'
        values = [hit["name"],format_value(hit["value"])]
        for k in ("sourceShare","targetShare"):
            values.append("—" if hit[k] is None else f'{hit[k]:.1%}')
        return "   ·   ".join(values)

    def hover_item(self,pos):
        info = self.hit_test(pos) if pos is not None else None
        key = tuple(info["id"]) if info else None
        changed = self._over!=key
        self._over = key
        return changed

    def _dirty(self):
        self.chart.invalidate_layout()
        self.chart.invalidate_series_layer()
        self.chart.update()

    def activate_item(self,info):
        key = tuple(info["id"])
        self.active = key if self.active!=key else None
        self._dirty()
        self.chart.selection_changed.emit(dict(kind="network",seriesIndex=self._series_index,
                                               series=self.name,selected=self.active))
