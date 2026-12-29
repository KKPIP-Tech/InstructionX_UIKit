# -*- coding: utf-8 -*-
"""在临时目录内经由 LayoutPersistence 真实保存。只注入目标拒绝，或改变两次替换的先后。"""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from InstructionX_UIKit import LayoutPersistence, WorkspaceLayout
from tests._layout_interleaving import overlapping_writes
from tests.formal.protocol import Scenario

IDS = {None: 0, "原件": 1, "甲": 2, "乙": 3}


def samples():
    yield Scenario("目标原先不存在，首次替换失败后可重试", [[0, 0, 0], [6, 12], [5, 13]])
    yield Scenario("原件已在，连续失败后另存", [[0, 11, 0], [6, 2], [6, 5], [5, 9], [5, 9]])
    yield Scenario("恰好存在同名相邻文件", [[0, 0, 7], [5, 2]], "adjacent_file")
    yield Scenario("目标替换失败也不能删掉相邻文件", [[0, 5, 7], [6, 9]], "adjacent_file")
    yield Scenario("两个工作区写入不同文件", [[1, 0], [2], [3], [4]])
    yield Scenario("自动保存与手动保存重叠", [[1, 1], [2], [3], [4]], "overlapping_saves")


def current(path):
    if not path.exists():
        return 0
    return int(json.loads(path.read_bytes())["workspace_id"])


def observe(events):
    if events[0][0] == 1:
        flag, same = events[0]
        assert flag == 1 and same in (0, 1) and events[1:] == [[2], [3], [4]]
        reads = []
        first, status, second = overlapping_writes(same_path=bool(same), observations=reads)
        assert len(reads) == 4 and first == reads[2][0] and second == reads[3][1]
        returns = [0, 0, 1, {"成功": 1, "源文件已消失": 2}[status]]
        return [[1, *(IDS[value] for value in row), result]
                for row, result in zip(reads, returns, strict=True)]

    flag, start, neighbor = events[0]
    assert flag == 0
    with TemporaryDirectory() as directory:
        target = Path(directory) / "布局.json"
        other = target.with_name(target.name + ".tmp")
        for path, ident in ((target, start), (other, neighbor)):
            if ident:
                path.write_text(json.dumps({"workspace_id": str(ident)}), encoding="utf8")
        trace = [[0, current(target), current(other), 0]]
        for mode, value in events[1:]:
            layout = WorkspaceLayout(str(value))
            prior = target.read_bytes() if target.is_file() else None
            if mode == 5:
                assert LayoutPersistence.save(target, layout) == target
                assert current(target) == value
                result = 1
            elif mode == 6:
                def refuse(src, dst):
                    assert Path(dst) == target and current(Path(src)) == value
                    raise PermissionError("暂时只读")
                with patch.object(os, "replace", side_effect=refuse) as attempt:
                    try:
                        LayoutPersistence.save(target, layout)
                    except PermissionError as exc:
                        assert str(exc) == "暂时只读"
                    else:
                        raise AssertionError("替换被拒绝后不应报告成功")
                    attempt.assert_called_once()
                assert (target.read_bytes() if target.is_file() else None) == prior
                result = 2
            else:
                raise ValueError(f"未知存盘步骤 {mode}")
            trace.append([0, current(target), current(other), result])
        return trace


def violation(observed):
    if observed[0][0] == 1:
        if (observed[2][1], observed[2][-1], observed[3][2], observed[3][-1]) != (2, 1, 3, 1):
            assert (observed[2][1], observed[2][-1], observed[3][2], observed[3][-1]) == (3, 1, 3, 2)
            return "overlapping_saves"
    elif any(row[2] != observed[0][2] for row in observed[1:]):
        assert observed[0][2] and not observed[-1][2]
        return "adjacent_file"
    return ""
