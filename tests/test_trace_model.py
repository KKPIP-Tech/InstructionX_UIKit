# -*- coding: utf-8 -*-
"""调用区间树、并行区间、折叠与阶段统计。"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from InstructionX_UIKit.components._trace_model import TraceModel, TraceSpan, TraceStats


def samples():
    return [
        TraceSpan("first", "准备", 0, 2, parent_id="root", group="甲", cost=0.2, kind="tool"),
        TraceSpan("root", "总流程", 0, 10, kind="agent", group="甲", cost=12),
        TraceSpan("child", "处理", 1, 9, parent_id="root", kind="agent", group="乙"),
        TraceSpan("bad", "调用", 1, 5, parent_id="child", group="乙", kind="model",
                  status="failed", tokens_in=50, tokens_out=10, cost=4, note="操作失败"),
        TraceSpan("ok", "再次调用", 5, 8, parent_id="child", group="乙", kind="model",
                  status="retry", tokens_in=10, tokens_out=110, cost=3),
        {"span_id": "event", "name": "结束", "start": 10, "end": 10, "cost": 1},
    ]


def main():
    m = TraceModel(samples())
    assert [s.span_id for s in m.spans] == ["root", "first", "child", "bad", "ok", "event"]
    assert m.depth["bad"] == 2 and m.groups == ("甲", "乙") and m.end == 10
    assert [s.span_id for s in m.visible(4, {"child"})] == ["root", "first", "child"]
    assert [s.span_id for s in m.visible(10, {"root"})] == ["root", "event"]
    stats, costs = m.stats_at(3)
    assert stats == TraceStats(3, 2.2, 30, 1, 1, 0, "first")
    assert costs["root"] == 2.2 and costs["child"] == 2
    assert m.stats_at(5)[0].errors == 1
    stats, costs = m.stats_at(10)
    assert stats == TraceStats(10, 8.2, 180, 2, 1, 1, "bad")
    assert costs["event"] == 1
    assert m.stats_at(0)[0].tokens == 0
    assert TraceModel([]).stats_at(0)[0].slowest_id == ""
    print("[通过] 父子乱序、并发、折叠、瞬时事件、回放统计均符合预期")
    base = dict(span_id="a", name="甲", start=0, end=2)
    for patch in (dict(span_id=""), dict(name=None), dict(start=-1), dict(end=float("nan")),
                  dict(cost=float("inf")), dict(start=3), dict(kind="unknown"), dict(status="bad"),
                  dict(tokens_in=True), dict(tokens_out=-1), dict(parent_id="a"), dict(parent_id="b")):
        try:
            TraceModel([base | patch])
        except (ValueError, TypeError):
            pass
        else:
            raise AssertionError(patch)
    for other in (base, base | dict(span_id="b", end=3, parent_id="a")):
        try:
            TraceModel([base, other])
        except ValueError:
            pass
        else:
            raise AssertionError(other)
    deep = TraceModel(TraceSpan(str(i), str(i), 0, 1, str(i - 1) if i else "")
                      for i in reversed(range(1400)))
    assert deep.depth["1399"] == 1399 and deep.stats_at(1)[0].slowest_id == "1399"
    print("[通过] 拒绝无效数据，深层输入无递归溢出")


if __name__ == "__main__":
    main()
