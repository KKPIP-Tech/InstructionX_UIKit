# -*- coding: utf-8 -*-
"""固定源像素轨迹。八条闭合路径保持可编辑状态，在同一次提交中更新节点和视图。"""

from dataclasses import replace
from math import cos, dist, sin, tau
from time import perf_counter_ns as now

from InstructionX_UIKit.media import MaskNode, MediaMask
from tests.perf.media_video import Pace, Scroll, Video
from tests.perf.medical_display import NS, UHD
from InstructionX_UIKit.components import VideoViewer


def rings(size=UHD):
    w, h = size
    paths = []
    for k in range(8):
        x, y = (.176 + .216*(k % 4))*w, (.32+.36*(k//4))*h
        nodes = []
        for j in range(128):
            a = tau*j/128
            radius = 1+.12*sin(5*a+.31*k)
            pos = x+.078*w*radius*cos(a), y+.107*h*radius*sin(a)
            nodes.append(MaskNode(pos, id=f"{k}-{j}"))
        paths.append(MediaMask(tuple(nodes), id=f"path{k}", feather_px=12))
    return tuple(paths)


class MaskScene(Video):
    target = "masks"

    def __init__(self, app):
        self.app = app
        self.window = self.viewer = VideoViewer(controls=False)
        self.source = Scroll(False)
        self.viewer.set_frame(self.source.frame(0), source_id="B", frame_id=0)
        self.viewer.set_tool("mask")
        self.paths = rings()
        self.viewer.set_masks(self.paths)
        self.viewer.select_node("path1", "1-0")
        self.rate = 60
        self.timer = Pace(self.window, self.motion, self.advance)
        self.viewer._picture.surface.frameSubmitted.connect(self.submitted)
        self.samples = []
        self.version = self.origin = None
        self.error = 0.

    def motion(self, n):
        base = self.paths[1]
        node = base.nodes[0]
        a = tau*n/120
        point = node.point[0]+58*sin(a), node.point[1]+26*cos(2*a)
        path = base.with_node(0, replace(node, point=point))
        return (self.paths[0], path, *self.paths[2:]), 1.08-.08*cos(a/2)

    def advance(self, n, data, arrival):
        paths, zoom = data
        begin = now()
        self.version, self.arrival = n, arrival
        if not self.viewer.set_masks(paths, revision=n+1):
            self.app.errors.append("路径更新被拒绝")
        self.viewer.set_view(zoom=zoom)
        self.samples.append((n, arrival, begin, now(), paths[1].nodes[0].point, zoom))

    def submitted(self):
        if self.version is None or self.origin is None:
            return
        point = self.viewer.masks()[1].nodes[0].point
        mapping = self.viewer._shown
        if not mapping or mapping.view != self.viewer.view:
            self.app.errors.append("提交时视图版本错误")
            return
        screen = mapping.project(*point)
        error = dist(point, mapping.source_at(*screen))
        self.error = max(self.error, error)
        self.app.submit(self.target, self.version, arrival=self.arrival, xy=screen, error=error,
                        uploaded=self.viewer._picture.surface.stats["upload_bytes"],
                        pts_ns=self.origin+self.version*NS//self.rate)

    def result(self):
        return dict(rate=self.rate, nodes=[len(p.nodes) for p in self.viewer.masks()], feather=12,
                    transform_error_px=self.error, arrivals=len(self.samples), replaced=self.timer.replaced,
                    stats=self.viewer.render_stats(), device=self.devices())
