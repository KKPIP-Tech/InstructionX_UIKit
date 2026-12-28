# -*- coding: utf-8 -*-
"""同级 ID 路径和祖先修订。目录按叶值合计，显式总量模式把剩余容量留给父级。"""

from collections.abc import Mapping
from math import fsum, isfinite

from ..theme import T
from .axes import format_value
from .extensions import Layer
from .frames import owned
from .primitives import ink
from .styles import _number, _color


def _key(item):
    key = item.get("id",item.get("name"))
    if type(key) not in (int,str) or key=="":
        raise ValueError("节点需要非空 id 或名称")
    return key


def _path(path):
    if not isinstance(path,(list,tuple)) or any(type(k) not in (int,str) for k in path):
        raise ValueError("节点路径需要按层级排列的标识列表")
    return tuple(path)


def forest(opt):
    """同名节点可以位于不同父级。树图使用节点自身的度量，容量图保留汇总口径。"""
    mode = "node" if opt["type"]=="tree" else opt.get("valueMode","leaves")
    if mode not in ("leaves","total","node") or mode=="node" and opt["type"]!="tree":
        raise ValueError("valueMode 需要 leaves 或 total")
    nodes = {}
    def walk(items,parent=(),ancestors=(),origin=None):
        if not isinstance(items,(list,tuple)) or len(parent)>128:
            raise ValueError("节点需要有限的 children 列表")
        result = []
        for i,item in enumerate(items):
            if not isinstance(item,dict) or id(item) in ancestors:
                raise ValueError("层级包含循环引用或无效节点")
            key = _key(item)
            path = parent+(key,)
            if path in nodes:
                raise ValueError(f"同级节点标识重复 {key}")
            root = i if origin is None else origin
            node = dict(path=path,id=key,source=root,index=i,name=str(item.get("name",key)),
                        color=item.get("color"),raw=item.get("value"),size=item.get("symbolSize"))
            nodes[path] = node
            if node["color"] is not None:
                _color(node["color"], "data[].color")
            if node["size"] is not None:
                _number(node["size"],"symbolSize")
            children = walk(item["children"],path,ancestors+(id(item),),root) if item.get("children") is not None else []
            total = fsum(child["value"] for child in children)
            raw = item.get("value",total)
            if not isfinite(raw) or mode!="node" and raw<0:
                raise ValueError("节点值需要有限数，容量不得为负数")
            if mode=="total" and raw+abs(raw)*1e-12<total:
                raise ValueError("父级总量小于子级容量之和")
            value = total if mode=="leaves" and "children" in item else raw
            node.update(children=children,value=value,childTotal=total)
            result.append(node)
        return result

    data = opt.get("data",[])
    roots = walk([data] if isinstance(data,dict) else data)
    return roots,nodes


def revise(data,changes):
    """按路径复制涉及的祖先。节点 set、添加孩子和删除节点在同一版本一起生效。"""
    one = isinstance(data,dict)
    if not isinstance(changes,(tuple,list)) or not changes:
        raise ValueError("paths 需要非空修订列表")
    result = [data] if one else data
    def apply(items,path,change):
        copied = list(items)
        if not path:
            if "append" not in change or len(change)!=2 or not isinstance(change["append"],dict):
                raise ValueError("根列表只支持添加节点")
            copied.append(owned(change["append"]))
            return copied
        j = next((i for i,item in enumerate(items) if _key(item)==path[0]),None)
        if j is None:
            raise ValueError("修订路径不存在")
        node = dict(items[j])
        if len(path)>1:
            node["children"] = apply(node.get("children",[]),path[1:],change)
        elif change.get("remove") is True:
            del copied[j]
            return copied
        elif "append" in change:
            node["children"] = apply(node.get("children",[]),(),change)
        else:
            patch = change.get("set")
            if not isinstance(patch,Mapping) or not patch:
                raise ValueError("set 需要非空节点字段")
            node.update(owned(patch))
            if _key(node)!=path[0]:
                raise ValueError("不能直接更改节点标识")
        copied[j] = node
        return copied

    for change in changes:
        if (not isinstance(change,Mapping) or len(change)!=2 or "path" not in change
                or not set(change)<={"path","append","remove","set"}):
            raise ValueError("请按 path 指定单个 set、append 或 remove")
        path = _path(change["path"])
        if len(path)>128:
            raise ValueError("修订路径过长")
        result = apply(result,path,change)
    return result[0] if one and len(result)==1 else result


class Branches(Layer):
    """下钻、回退和选择使用路径，鼠标悬停独立于键盘焦点。"""

    grid = False
    view_state = (("current_path","rootPath"),("active","selectedPath"),
                  ("_branches","branchPalette"))

    @staticmethod
    def validate(opt,option):
        forest(opt)
        for key in ("rootPath","selectedPath"):
            if key in opt:
                _path(opt[key])
        _number(opt.get("depthFade",.22),"depthFade",1.)
        for key in ("minLabelArea","minAngle","gap","ringWidth","symbolSize"):
            if key in opt:
                _number(opt[key],key)
        for key in ("breadcrumb","label"):
            if key in opt and not isinstance(opt[key],dict):
                raise TypeError(f"{key} 需要映射")

    def __init__(self,chart,opt):
        super().__init__(chart,opt)
        self.current_path = _path(opt.get("rootPath",()))
        self.active = _path(opt.get("selectedPath",()))
        self._hover = ()
        self._branches = {}
        self._data = None

    def _resolve(self):
        data = self.opt.get("data",[])
        if self._data is not data:
            self.roots,self.nodes = forest(self.opt)
            self._data = data
            while self.current_path and self.current_path not in self.nodes:
                self.current_path = self.current_path[:-1]
            if self.active not in self.nodes:
                self.active = ()
            keys = {r["id"] for r in self.roots}
            known = {k:j for k,j in self._branches.items() if k in keys}
            taken = set(known.values())
            slots = (j for j in range(len(keys)) if j not in taken)
            for r in self.roots:
                if r["id"] not in known:
                    known[r["id"]] = next(slots)
            self._branches = known

    def build(self,g):
        self._resolve()
        branch = self.nodes.get(self.current_path)
        items = branch["children"] if branch else self.roots
        if branch and not items:
            items = [branch]
        self.draw(g,items,branch)

    def _changed(self):
        self.chart.invalidate_layout()
        self.chart.invalidate_series_layer()
        self.chart.update()
        self.chart.selection_changed.emit(dict(kind="branch",series=self.name,
            seriesIndex=self._series_index,path=list(self.current_path),selectedPath=list(self.active)))

    def drill(self,path):
        self._resolve()
        path = _path(path)
        if path and path not in self.nodes:
            return False
        self._hover = ()
        self.current_path = path
        self._changed()
        return True

    def activate_item(self,info):
        path = tuple(info["path"])
        if info.get("kind")=="breadcrumb":
            self.drill(path)
            return
        self.active = path if path!=self.active else ()
        if self.opt.get("drillDown",True) and info["hasChildren"]:
            self.drill(path)
        else:
            self._changed()

    def hover_item(self,pos):
        item = self.hit_test(pos) if pos is not None else None
        path = tuple(item["path"]) if item else ()
        changed = path!=self._hover
        self._hover = path
        return changed

    def _fill(self,node,level=0):
        path = node["path"]
        palette = self.chart.palette()
        base = palette[self._branches[path[0]]%len(palette)]
        c = ink(node.get("color"),base)
        focus = self._hover or self.active
        depth = self.opt.get("depthFade",.22)
        fade = 1.-(1.-depth)**level
        if len(path)>1:
            fade = min(.74,fade+depth*((node["index"]%4)*.26))
        if focus and focus[:len(path)]!=path and path[:len(focus)]!=focus:
            fade = 1.-(1.-fade)*.39
        bg = ink(T("color.bg.base"))
        c.setRgbF(*[a+(b-a)*fade for a,b in zip(c.getRgbF()[:3],bg.getRgbF()[:3])],c.alphaF())
        return c

    def _register(self,node,shape,pos,**extra):
        path = node["path"]
        count = node["value"]
        names = [self.nodes[path[:j+1]]["name"] for j in range(len(path))]
        self.hit(shape,node["source"],count,pos,name=node["name"],path=path,
                 nodeId=node["id"],breadcrumb=names,hasChildren=bool(node["children"]),
                 childTotal=node["childTotal"],rawValue=node["raw"] if node["raw"] is not None else count,
                 selected=path==self.active,kind="node",**extra)

    def tooltip_value(self,hit):
        return " / ".join(hit.get("breadcrumb",()))+"    "+format_value(hit["value"])
