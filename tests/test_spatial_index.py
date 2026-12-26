# -*- coding: utf-8 -*-
"""索引不需载入点数组即可判断屏幕误差、热区和跨区请求。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from dataclasses import replace
from InstructionX_UIKit.spatial import BlockInfo, Camera, PagingPolicy, SceneIndex


def example():
    return SceneIndex((BlockInfo("root", ((-2, -2, 0), (2, 2, 1)), 2, error=1),
                       BlockInfo("a", ((-2, -2, 0), (0, 2, 1)), 4, parent="root"),
                       BlockInfo("b", ((0, -2, 0), (2, 2, 1)), 4, parent="root")))



def prefetch():
    camera = Camera(2560, 1440).view(1)
    index = SceneIndex(tuple(b for i in range(3) for b in (
        BlockInfo(f"r{i}", ((i*100, 0, 0), (i*100+2, 2, 1)), 2, error=1),
        BlockInfo(f"c{i}", ((i*100, 0, 0), (i*100+2, 2, 1)), 4, parent=f"r{i}"))))
    p = PagingPolicy(prefetch_bytes=112)
    plan = index.plan(camera, policy=p)
    assert plan.wanted == ("r0", "c0", "r1", "r2")
    assert plan.holes == ("c0",) and plan.prefetch == ("r1", "r2")
    remote = replace(camera, target=(201., 0., 0.))
    next_plan = index.plan(remote, plan.wanted, policy=p)
    assert next_plan.display == next_plan.coarse == ("r2",) and not next_plan.holes
    assert next_plan.wanted == ("c2",)
    assert index.plan(camera, policy=p, hidden=("cloud",)).wanted == ()
    assert not index.plan(camera, policy=p, realtime=True, pressure=1).prefetch
    assert index.plan(camera, policy=p, pressure=1).prefetch == plan.prefetch
    # 预算仅够当前可见精度和一个父块。没有父级的平面索引不可自动加载所有叶块。
    tight = replace(p, resident_bytes=224, dynamic_reserve=0)
    assert index.plan(camera, policy=tight).wanted == ("r0", "c0", "r1")
    dep = BlockInfo("table", ((300, 0, 0), (301, 1, 1)), 2)
    a, b, c, d = index.blocks[:4]
    linked = SceneIndex((a, b, replace(c, dependencies=("table",)), d, dep))
    assert linked.plan(camera, policy=tight).wanted == ("r0", "c0")
    assert linked.plan(camera, policy=p).wanted == ("r0", "c0", "table", "r1")
    # 递归依赖不得把整轮计划拖到下一次循环回收。此检查不改变进程回收策略。
    if sys.implementation.name == "cpython" and hasattr(sys, "getrefcount"):
        import gc
        gc.collect()
        before = sys.getrefcount(index)
        for _ in range(120):
            index.plan(camera, plan.wanted, policy=p)
        assert sys.getrefcount(index) == before
    for n in (-1, 1., True, p.available+1):
        try:
            replace(p, prefetch_bytes=n)
        except ValueError:
            pass
        else:
            raise AssertionError(n)


def main():
    prefetch()
    index = example()
    assert index.count == 8 and index.bounds() == ((-2, -2, 0), (2, 2, 1))
    c = Camera(200, 200).view(1)
    all_keys = tuple(index.by_id)
    plan = index.plan(c)
    assert plan.wanted == all_keys and plan.holes == ("a", "b")
    plan = index.plan(c, ("root", "a"))
    assert plan.coarse == plan.display == ("root",) and not plan.holes
    plan = index.plan(c, all_keys)
    assert plan.display == plan.target == ("a", "b") and "root" in plan.protected
    low = replace(c, zoom=2/c.base_scale)
    assert index.plan(low, all_keys).display == ("root",)
    assert index.plan(low, all_keys, refined=plan.refined).display == ("a", "b")
    assert index.plan(low, all_keys, dpr=2).display == ("a", "b")
    assert index.plan(low, all_keys, hotspots=((1, 1, .5),)).display == ("a", "b")
    assert index.plan(low, all_keys, pinned=("a",)).display == ("a", "b")
    assert index.plan(c, all_keys, hidden=("cloud",)).display == ()
    assert index.plan(c, all_keys, pressure=4).display == ("a", "b")
    assert index.plan(c, all_keys, pressure=4, realtime=True).display == ("root",)
    assert index.plan(low, all_keys, policy=PagingPolicy(error_px=0)).display == ("a", "b")
    r, a, b = index.blocks
    newer = SceneIndex((r, replace(a, revision=1), b), version=1)
    assert newer.invalidated(index) == {"a", "root"}
    for bad in ((r, r), (a,), (r, replace(a, kind="gaussian")), (r, replace(a, parent="a")),
                (r, replace(a, bounds=((0, 0, 0), (8, 9, 10)))),
                (r, replace(a, dependencies=("b",)), replace(b, dependencies=("a",)))):
        try:
            SceneIndex(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    pages = SceneIndex(tuple(BlockInfo(str(i), ((i*100, -3, 0), (i*100+6, 3, 1)), 50_000)
                             for i in range(1000)))
    assert pages.count == 50_000_000
    assert pages.plan(c).wanted == ("0",)
    other = replace(c, target=(99900., 0., 0.))
    assert pages.plan(other, ("0",)).wanted == ("999",)
    assert pages.plan(other, ("0",), pinned=("0",)).protected == {"0"}
    dep = SceneIndex((replace(r, dependencies=("lookup",)),
                      BlockInfo("lookup", ((60, 40, 0), (80, 90, 0)), 20)))
    assert dep.plan(c).wanted == ("lookup", "root")
    assert not dep.plan(c, ("root",)).display
    assert dep.plan(c, ("root", "lookup")).protected == {"lookup", "root"}
    print("[通过] 投影误差、热区、父子覆盖、依赖与五千万点索引跨区裁剪")


if __name__ == "__main__":
    main()
