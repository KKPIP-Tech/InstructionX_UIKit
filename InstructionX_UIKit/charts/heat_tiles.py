# -*- coding: utf-8 -*-
"""旧直角热图的设备色块与行号索引。保留原始间隙、色阶和后画优先。"""

import numpy as np

from .tile_rhi import TilePlane,Tiles
from .primitives import Geometry


def build(layer,plot,colors,ratio,alpha):
    boxes = np.asarray([cell["rect"].getRect() for cell in layer._cells])
    if (not boxes.size or (boxes[:,2:]<=0.).any() or not np.isfinite(boxes).all()
            or np.max(np.abs(boxes))>1.e5):
        return None
    left,top,w,h = boxes.T
    rgba = np.asarray(colors,dtype=np.uint8)
    rgba[:,3] = alpha
    t = Tiles(left+w*.5,top+h*.5,w*.5,h*.5,rgba,0,0.,0.)
    g = Geometry(plot)
    g.items.append(TilePlane(layer._series_index,t,plot,ratio))
    return g.canvas()


class Index:
    """候选集用包围盒筛选，最终边界继续使用 Qt 的调整矩形。"""

    def __init__(self,cells):
        boxes = np.asarray([c["rect"].adjusted(-1,-1,1,1).normalized().getCoords() for c in cells])
        self.left,self.top,self.right,self.bottom = boxes.T
        self.cells = cells

    def candidates(self,pos):
        x,y = pos.toTuple()
        ok = (self.left<=x)&(self.top<=y)&(self.right>=x)&(self.bottom>=y)
        return (self.cells[k] for k in np.flatnonzero(ok)[::-1])
