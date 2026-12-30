# -*- coding: utf-8 -*-
"""在 Qt 自带的空设备上核对资源代次。只查退役包装的有效性，不解引用其 C++ 指针。"""

from PySide6.QtGui import QRhi, QRhiNullInitParams, QRhiShaderResourceBinding as Binding
from shiboken6 import delete, isValid

from InstructionX_UIKit.spatial.bins_gpu import Bins
from InstructionX_UIKit.spatial.gaussian import GaussianBlock


ACTIONS = ("uploadA", "uploadB", "bindA", "bindB", "resize", "dropA", "dropB", "release")


def samples():
    return {
        "空释放再建": ["release", "resize", "uploadB", "bindB"],
        "丢弃未驻留块": ["dropA", "dropB", "resize", "release"],
        "重复上传和绑定": ["uploadA", "uploadA", "bindA", "bindA", "dropB"],
        "重建分桶保留原件": ["uploadA", "bindA", "resize", "bindA", "resize", "release"],
        "逐个退出": ["uploadB", "uploadA", "bindB", "bindA", "dropA", "dropB"],
        "交错更新": ["uploadA", "uploadB", "bindB", "dropA", "uploadA", "bindA", "dropB"],
        "释放后再驻留": ["uploadB", "bindB", "release", "release", "uploadB", "bindB", "release"],
        "双块同时重绑": ["uploadA", "uploadB", "bindA", "bindB", "resize", "bindB", "bindA", "release"],
    }


def observe(events):
    device = QRhi.create(QRhi.Implementation.Null, QRhiNullInitParams())
    if device is None:
        raise RuntimeError("缺少 QRhi 空设备")
    try:
        return _run(device, events)
    finally:
        # 仅清理本测试创建的独立设备。实际窗口的设备由 Qt 托管。
        delete(device)


def _run(device, events):
    bins = Bins()
    blocks = {key: GaussianBlock.from_rgb(key, [[0., 0., i]], [[.1, .2, .3]],
              [[0., 0., 0., 1.]], [.25], [[.25, .5, .75]]) for i, key in enumerate("AB")}
    retired, states = [], []

    def record():
        sources, bindings = [], []
        for block in blocks.values():
            handle = bins.sources.get(block)
            if handle is None:
                sources.append(0)
                bindings.append(0)
                continue
            if not isValid(handle.raw) or not isValid(handle.projection):
                raise AssertionError("当前代次的缓冲提前失效")
            if handle.srb is not None and not isValid(handle.srb):
                raise AssertionError("当前绑定已失效")
            sources.append(1)
            bindings.append(int(handle.srb is not None))
        states.append(sources + bindings + [int(any(map(isValid, retired)))])

    def keep(handle, *, all_resources):
        if all_resources:
            retired.extend([handle.raw, handle.projection])
        if handle.srb is not None:
            retired.append(handle.srb)

    record()
    try:
        for event in events:
            if event not in ACTIONS:
                raise ValueError(f"未知资源事件 {event}")
            if event in ("resize", "release"):
                for handle in bins.sources.values():
                    keep(handle, all_resources=event == "release")
                if event == "resize":
                    bins._release_stages()
                else:
                    bins.release()
            else:
                block = blocks[event[-1]]
                handle = bins.sources.get(block)
                if event.startswith("upload"):
                    batch = device.nextResourceUpdateBatch()
                    try:
                        # 只核对创建和记账，未提交的更新显式归还，不声称已绘图。
                        _, done = bins.upload(device, batch, block)
                        if not done:
                            raise AssertionError("小型块上传未完成")
                    finally:
                        batch.release()
                elif event.startswith("bind"):
                    if handle is None:
                        raise ValueError("没有驻留块，无法绑定")
                    if handle.srb is None:
                        srb = device.newShaderResourceBindings()
                        srb.setBindings([Binding.uniformBuffer(0, Binding.StageFlag.ComputeStage, handle.projection),
                                         Binding.bufferLoad(1, Binding.StageFlag.ComputeStage, handle.raw)])
                        handle.srb = srb
                        if not srb.create():
                            raise AssertionError("创建资源绑定失败")
                else:
                    if handle is not None:
                        keep(handle, all_resources=True)
                    bins.retain(set(bins.sources) - {block})
            record()
        return dict(states=states, retired=len(retired))
    finally:
        bins.release()


def violates(state):
    a, b, bound_a, bound_b, stale = state
    return bool(stale or bound_a > a or bound_b > b)
