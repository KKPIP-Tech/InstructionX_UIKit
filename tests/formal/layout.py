# -*- coding: utf-8 -*-
"""以实际文件和迁移函数测试非整数版本、跨版返回和单个面板损坏后的恢复范围。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from InstructionX_UIKit import LayoutPersistence, WorkspaceLayout
from tests.formal.protocol import Scenario


def samples():
    for name, event, issue in (
        ("布尔标志不能冒充当前版本", [1, 1], "boolean_version"),
        ("带小数的版本不能截断", [2, 1], "fractional_version"),
        ("迁移回调不能把未来版本写成当前版本", [4, 2], "migration_future"),
        ("极大指数版本由诊断报告", [3, 0], "overflow_version"),
        ("异常浮动面板不应丢失相邻有效面板", [6, 0], "overflow_panel"),
    ):
        yield Scenario(name, [[0, 1], event, [0, 1]], issue)
    yield Scenario("当前、未来、过旧与无效输入后重试", [[0, 1], [0, 5], [0, 0], [7, 0], [4, 1]])
    yield Scenario("合法面板和破损项并存", [[5, 48], [5, 0], [5, 630]])


def document(kind, n):
    if kind == 0:
        return json.dumps({"layout_version": n})
    if kind == 1 and n in (0, 1):
        return json.dumps({"layout_version": bool(n)})
    if kind == 2:
        return json.dumps({"layout_version": n + 0.5})
    if kind == 3 and n == 0:
        return '{"layout_version":1e999}'
    if kind == 4:
        return '{"layout_version":0}'
    if kind in (5, 6):
        width = str(n) if kind == 5 else "1e999"
        return ('{"panels":[{"panel_id":"先前"},{"panel_id":"浮窗","area":"float",'
                '"floating_geometry":[-10,20,' + width + ',240]}]}')
    if kind == 7 and n == 0:
        return '{"layout_version":null}'
    raise ValueError(f"未知布局输入 {kind, n}")


def observe(events):
    assert WorkspaceLayout.CURRENT_VERSION == 1, "布局版本改变，须重新校对读写基准"
    result = []
    with TemporaryDirectory() as folder:
        path = Path(folder) / "工作区.json"
        for kind, n in events:
            original = document(kind, n).encode("utf8")
            path.write_bytes(original)
            calls = []
            def migrate(old):
                calls.append(old["layout_version"])
                return dict(old, layout_version=n)
            try:
                layout, notes = LayoutPersistence.load(path, migrations={0: migrate} if kind == 4 else None)
            except OverflowError:
                if kind not in (3, 6):
                    raise
                outcome = [0, 0, 0, 1]
            else:
                ids = layout.panel_ids if layout is not None else ()
                if kind in (5, 6):
                    assert ids == (("先前", "浮窗") if kind == 5 and n else ("先前",))
                assert all(isinstance(note, str) and note.strip() for note in notes)
                outcome = [layout.layout_version if layout is not None else 0, int(bool(notes)), len(ids), 0]
            assert calls == ([0] if kind == 4 else [])
            assert path.read_bytes() == original
            result.append([kind, n, *outcome])
    return result


def violation(observed):
    found = []
    for kind, n, version, notes, count, overflow in observed:
        if overflow:
            found.append({3: "overflow_version", 6: "overflow_panel"}[kind])
        elif kind in (5, 6):
            valid = kind == 5 and n > 0
            assert (version, notes, count) == (1, int(not valid), 1 + int(valid))
        elif kind in (0, 4) and n == 1:
            assert (version, notes, count) == (1, 0, 0)
        elif (version, notes, count) != (0, 1, 0):
            assert version == 1 and not notes and not count
            found.append({1: "boolean_version", 2: "fractional_version", 4: "migration_future"}[kind])
    assert len(found) <= 1
    return found[0] if found else ""
