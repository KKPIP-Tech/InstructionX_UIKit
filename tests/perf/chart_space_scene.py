# -*- coding: utf-8 -*-
"""固定相机换数、纯旋转、低频和叠加输入。等值面的时间包含几何提取和上传。"""

import math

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
