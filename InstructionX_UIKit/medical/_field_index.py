# -*- coding: utf-8 -*-
"""只读字段路径和原文字节索引，供资源及交换消息视图共享。"""

from bisect import bisect_right
from types import MappingProxyType

from .source import MedicalError


class FieldIndex:
    __slots__ = ("paths","nodes","row_ids","_by_byte","_starts","_children","_names")

    def __init__(self, root, cancel=None):
        nodes, children, names, locations = {}, {}, {}, []

        def visit(node, path):
            if cancel and not len(nodes)%512:
                cancel.check()
            nodes[path] = node
            children[path] = tuple(path+(i,) for i in range(len(node.children)))
            if node.span:
                locations.append((node.span[0],-node.span[1],path))
            for p,child in zip(children[path],node.children):
                names.setdefault((path,child.key),[]).append(p)
                visit(child,p)

        children[()] = ((0,),) if root is not None else ()
        if root is not None:
            visit(root,(0,))
        self.paths = tuple(nodes)
        self.nodes = MappingProxyType(nodes)
        self.row_ids = MappingProxyType({p:i for i,p in enumerate(nodes)})
        self._children = children
        self._names = names
        locations.sort()
        self._starts = tuple(v[0] for v in locations)
        self._by_byte = tuple(v[-1] for v in locations)

    def children(self, path=()):
        return self._children.get(path,())

    def named(self, path, name):
        return tuple(self._names.get((path,name),()))

    def one(self,path,name):
        paths = self._names.get((path,name))
        if not paths:
            return ()
        if len(paths)>1:
            raise MedicalError("field.ambiguous")
        return paths[0]

    def value(self,path,name):
        child = self.one(path,name)
        return self.nodes[child].value if child else ""

    def locate(self,start,end=None):
        right = start if end is None else end
        i = bisect_right(self._starts,start)-1
        if i<0 or right<start:
            return ()
        path = self._by_byte[i]
        while path:
            node = self.nodes[path]
            if node.span and node.span[0]<=start<node.span[1] and node.span[1]>=right:
                return path
            path = path[:-1]
        return ()

    def describe(self,path):
        keys = []
        while path:
            node = self.nodes[path]
            name = node.key
            choices = self._names.get((path[:-1],name))
            if choices and len(choices)>1:
                name += f"[{bisect_right(choices,path)-1}]"
            keys.append(name)
            path = path[:-1]
        return ".".join(reversed(keys))
