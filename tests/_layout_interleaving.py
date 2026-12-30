# -*- coding: utf-8 -*-
"""只在独立测试进程中控制两个写入者的次序，文件读写和两次替换均由系统执行。"""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, get_ident
from unittest.mock import patch

from InstructionX_UIKit import LayoutPersistence, WorkspaceLayout


def overlapping_writes(same_path, *, observations=None):
    """只安排替换顺序。第二份还没有调用系统替换时，先独立重读第一份。"""
    with TemporaryDirectory() as folder:
        first = Path(folder) / "A.json"
        second = first if same_path else first.with_name("B.json")
        for path in {first, second}:
            path.write_text('{"workspace_id":"原件"}', encoding="utf-8")
        first_ready, second_ready, committed = Event(), Event(), Event()
        owner = get_ident()
        replace = os.replace
        sources = [None, None]

        def record():
            # 两个屏障之间才读回磁盘，避免读取正在写入的临时文件。旁观者只收标识。
            if observations is not None:
                paths = first, second, *sources
                observations.append(tuple(json.loads(p.read_bytes())["workspace_id"]
                                          if p is not None and p.exists() else None for p in paths))

        def ordered(src, dst):
            main = get_ident() == owner
            sources[0 if main else 1] = Path(src)
            if main:
                record()
                first_ready.set()
                if not second_ready.wait(8):
                    raise AssertionError("第二份没有到达替换边界")
                return replace(src, dst)
            record()
            second_ready.set()
            if not committed.wait(8):
                raise AssertionError("第一份未在期限内完成")
            return replace(src, dst)

        def later():
            if not first_ready.wait(8):
                raise AssertionError("第一份没有到达替换边界")
            try:
                LayoutPersistence.save(second, WorkspaceLayout("乙"))
            except FileNotFoundError as exc:
                # 只识别第二次替换的来源被移走。夹具和其它文件错误仍直接抛出。
                if exc.filename2 is None or Path(exc.filename2) != second or Path(exc.filename).exists():
                    raise
                return "源文件已消失"
            return "成功"

        with patch.object(os, "replace", ordered), ThreadPoolExecutor(max_workers=1) as pool:
            post = pool.submit(later)
            try:
                if LayoutPersistence.save(first, WorkspaceLayout("甲")) != first:
                    raise AssertionError("成功写入未返回目标路径")
                # 第一份保存已返回，但第二份仍未进入系统调用。
                first_result = json.loads(first.read_bytes())["workspace_id"]
                record()
            finally:
                committed.set()
            status = post.result(timeout=8)
            record()
        if set(first.parent.iterdir()) != {first, second}:
            raise AssertionError("写入留下多余文件或删除了目标")
        return first_result, status, json.loads(second.read_bytes())["workspace_id"]
