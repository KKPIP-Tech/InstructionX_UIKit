# -*- coding: utf-8 -*-
"""只让两个线程在系统替换的前后交接，不拦截文件操作。所有文件都在临时目录。"""

from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
import json
import os
from pathlib import Path
from queue import Queue
import sys
from tempfile import TemporaryDirectory

from InstructionX_UIKit import LayoutPersistence, WorkspaceLayout


ACTIONS = ("nextA", "nextB")
NAMES = ("", "甲", "乙", "原件")
TIMEOUT = 8


def samples():
    """独立产生两个线程保持各自因果顺序的所有完整调度，包括首尾串行。"""
    orders = {}
    for steps in combinations(range(6), 3):
        order = [ACTIONS[0] if i in steps else ACTIONS[1] for i in range(6)]
        orders["调度" + "".join(e[-1] for e in order)] = order
    return orders


def observe(events):
    if any(e not in ACTIONS for e in events) or any(events.count(e) > 3 for e in ACTIONS):
        raise ValueError("每个保存调用只能执行三个阶段")
    with TemporaryDirectory() as folder:
        target = Path(folder) / "layout.json"
        target.write_text('{"workspace_id":"原件"}', encoding="utf-8")
        return _run(target, events)


def _run(target, events):
    gates = [Queue(), Queue()]
    results = Queue()

    def worker(index):
        gate = gates[index]

        def wait():
            gate.get(timeout=TIMEOUT)

        def pause(phase, result):
            results.put((index, phase, result))
            wait()

        def at_replace(frame, event, function):
            if function is os.replace and frame.f_code is LayoutPersistence.save.__code__:
                if event == "c_call":
                    pause(1, 0)
                elif event in ("c_return", "c_exception"):
                    pause(2, 1 if event == "c_return" else 2)

        try:
            wait()
            previous = sys.getprofile()
            sys.setprofile(at_replace)
            try:
                saved = LayoutPersistence.save(target, WorkspaceLayout(NAMES[index + 1]))
            finally:
                sys.setprofile(previous)
            if saved != target:
                raise AssertionError("保存未返回目标路径")
        except FileNotFoundError as exc:
            # 只记录真正的替换源缺失。如果是目录、读取或清理错误则让用例报错。
            if (exc.filename2 is None or Path(exc.filename2) != target
                    or Path(exc.filename).parent != target.parent):
                raise
            code = 2
        else:
            code = 1
        results.put((index, 3, code))

    phase = [0, 0]
    status = [0, 0]
    removed_other = False

    def contents(path):
        return NAMES.index(json.loads(path.read_bytes())["workspace_id"])

    def read():
        staged = [p for p in target.parent.iterdir() if p != target]
        owners = sorted(contents(p) for p in staged)
        if owners != [i+1 for i, state in enumerate(phase) if state == 1]:
            raise AssertionError(f"暂存内容与仍在等待替换的调用不符 {owners}，阶段 {phase}")
        # 甲、乙独占两位。两份同时存在时掩码为 3。
        return [*phase, sum(owners), contents(target),
                *status, int(removed_other)]

    states = [read()]
    def gated(index):
        try:
            worker(index)
        except BaseException:
            # 调度方若正在等待回执，立即唤醒。真正的异常由 job.result 传播。
            results.put((index, -1, -1))
            raise

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(gated, index) for index in range(2)]
        try:
            # 若候选在中途结束，则先固定该前缀。之后完成两个调用，单独记录最终副作用。
            drain = [e for e in ACTIONS for _ in range(3 - events.count(e))]
            for label in [*events, *drain]:
                index = ACTIONS.index(label)
                gates[index].put(None)
                which, boundary, code = results.get(timeout=TIMEOUT)
                if (which, boundary) != (index, phase[index] + 1):
                    raise AssertionError("调用未经过约定的单次系统替换边界")
                if boundary == 3 and status[index] != code:
                    raise AssertionError("系统替换与保存返回的结果不一致")
                phase[index], status[index] = boundary, code
                row = read()
                if boundary == 3 and states[-1][2] & (2 - index) and not row[2] & (2 - index):
                    removed_other = True
                    row[-1] = 1
                states.append(row)
        finally:
            for gate in gates:
                for _ in range(3):
                    gate.put(None)
            for job in jobs:
                job.result(timeout=TIMEOUT)

    if phase != [3, 3] or states[-1][2]:
        raise AssertionError("保存未正常结束或留下额外文件")
    return dict(states=states[:len(events)+1], drain=drain, tail=states[len(events)+1:],
                final=states[-1])


def violates(state):
    return state[-1] == 1
