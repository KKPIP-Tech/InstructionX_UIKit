# -*- coding: utf-8 -*-
"""固定相机换数、纯旋转、低频和叠加输入。等值面的时间包含几何提取和上传。"""

import math
from time import perf_counter_ns as now

from InstructionX_UIKit.charts.three import Chart3DWidget

from tests.perf.chart_replay import ReplayScene
from tests.perf.chart_space_inputs import SpaceInput


class SpaceScene(ReplayScene):
    def __init__(self, key, profile, *, labels=False, pick=False, patch=False):
        if patch and key!="J01":
            raise ValueError("位置局部修订只适用 J01")
        self.source = source = SpaceInput(key,labels=labels)
        self.patch, self.pick = patch,pick
        self.window = view = Chart3DWidget()
        self.targets = {key:view}
        self.settings = dict(source.settings,pick=pick,position_patch=patch,
                             transfer="完整浮点坐标，原始单通道体，无缩小目标")
        view.set_option(source.option())
        self.pose = view.camera.pose
        self.base = 0
        self.setup(profile)

    def write(self,number,stamp):
        source,view = self.source,self.window
        if source.sparse or self.patch:
            if source.sparse:
                delta = source.patches(number)
            else:
                row = source.snapshot(number)["vertices"][2400:3424].copy()
                row[:,:2] += .01*math.sin(number*.052)
                delta = dict(blocks=[dict(field="vertices",start=[2400,0],values=row)])
            ok = view.patch_frame({source.key:delta},base_revision=self.base,revision=number,
                                  sequence=number,timestamp_ns=stamp)
        else:
            ok = view.submit_frame({source.key:source.snapshot(number)},sequence=number,timestamp_ns=stamp)
        if not ok:
            raise RuntimeError(str(view.data_status()))
        self.base = number

    def move(self,number):
        self.window.camera.set_camera(dict(yaw=self.pose.yaw+number*.012,
                                      tilt=self.pose.tilt+.4*math.sin(number*.008)))

    def consume(self,sample):
        super().consume(sample)
        if self.pick:
            v = self.window
            probe = v.item_at(v.projection().plot.center())
            if probe is not None:
                sample["hit"] = (probe.get("seriesIndex"),int(probe["dataIndex"]),
                                 probe.get("geometryRevision"),probe.get("cameraRevision"))
                if (probe["geometryRevision"]!=v._geometry_version or
                        probe["cameraRevision"]!=v.camera.revision):
                    self.faults.append("命中过期版本")


class QueuedSurface(SpaceScene):
    """同一份体场回放走线程安全通道。只有 applied 对应的数据才允许标记在相机帧上。"""

    def __init__(self, key, profile):
        if key not in ("K02","K05") or profile == "view":
            raise ValueError("后台准备测试只适用于 K02 和 K05 的换数工况")
        super().__init__(key,profile)
        self.settings["queued_geometry"] = True
        self.packets = 0
        self.submitted = {}
        if self.source.sparse:
            self.channel = self.window.data_channel(0,mode="patch",first_sequence=1)
        else:
            self.channel = self.window.data_channel()
        self.connection = self.channel.applied.connect(self.ready)

    def ready(self, status):
        sequence = status["visible_sequence"]
        sample = self.submitted.get(sequence)
        if sample is None:
            self.faults.append("找不到异步结果对应的输入")
            return
        for p in self.probes.values():
            p.mark_data(sample["data"],sample["sample"],sample["received"])
        actual = self.window.data_status()["revisions"][0]
        if actual != sample["data"]:
            self.faults.append("异步结果和源版本不一致")
        sample.update(applied=now(),prepare_ns=status["last_prepare_ns"])
        self.submitted = {k:v for k,v in self.submitted.items() if k>sequence}

    def consume(self,sample):
        n = sample["data"]
        packet = self.packets+1 if self.source.sparse else n
        if self.source.sparse:
            data = dict(base_revision=self.base, revision=n, patch=self.source.patches(n))
        else:
            data = {self.source.key:self.source.snapshot(n)}
        sample["posted"] = now()
        if self.channel.post(data,sequence=packet,timestamp_ns=sample["sample"]):
            self.packets += 1
            self.base = n
            self.submitted[packet] = sample
        else:
            sample["rejected"] = True
            self.faults.append("后台计算通道拒收")
        if "view" in self.fields:
            sample["input"] = now()
            self.move(n)
            for p in self.probes.values():
                p.mark_view(n,sample["input"])

    def conclude(self):
        super().conclude()
        self.settings["channel"] = result = self.channel.status()
        if result["problem"] or result["resync"]:
            self.faults.append("后台计算失败或请求重发")
        self.channel.applied.disconnect(self.connection)
        self.channel.close()
        self.submitted.clear()
