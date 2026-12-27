# -*- coding: utf-8 -*-
"""GPU 调色常量和曲线、LUT 图集。图集内容只随曲线和资源变化，色轮与曝光不影响纹理。"""

from math import ceil
from struct import pack

import numpy as np
from PySide6.QtGui import QRhiTextureSubresourceUploadDescription, QRhiTextureUploadEntry, QRhiTextureUploadDescription


MAX_LAYERS = 16
PARAM_BYTES = 4*(8+MAX_LAYERS*20)


class GradeAtlas:
    def __init__(self, preview):
        self.constants = bytearray(PARAM_BYTES)
        self.key, self.layers, self.rows, self.width, self.height = (), (), [], 0, 0
        if not preview or not preview.enabled:
            return
        self.layers = tuple(g for g in preview.stack.layers if g.enabled and g.mix)
        if len(self.layers) > MAX_LAYERS:
            raise BufferError("调色层超过当前设备单通道容量，使用软件参考")
        self.key = tuple((g.points, g.lut) for g in self.layers)
        self.width = max([1024]+[g.lut.preset.size for g in self.layers if g.lut])
        self.height = 1
        transfer = {"linear": 0, "srgb": 1, "bt709": 2}
        ctx = preview.context
        for g in self.layers:
            row = self.height
            self.rows.append(row)
            self.height += 1
            if g.lut:
                n = g.lut.preset.size
                self.height += 1 if g.lut.preset.dimension == 1 else ceil(n/(self.width//n))*n
        if self.width*self.height*8 > 64*1024*1024:
            raise BufferError("调色图集超出预算，使用软件参考")
        values = [transfer[ctx.transfer], transfer[ctx.display_transfer], 0 if preview.bypass else len(self.layers),
                  1, self.width, self.height, preview.split, 0]
        for g, row in zip(self.layers, self.rows):
            values.extend((2.**g.exposure_ev, g.contrast, g.saturation, g.mix))
            for wheel in g.wheels:
                values.extend((*wheel.offsets(), 0))
            values.extend((row, g.lut.preset.size if g.lut else 0, g.lut.preset.dimension if g.lut else 0, g.lut_mix))
        self.constants[:len(values)*4] = pack(f"={len(values)}f", *values)

    def data(self):
        result = np.zeros((self.height, self.width, 4), np.float16)
        x = np.linspace(0, 1, self.width)
        for layer, row in zip(self.layers, self.rows):
            result[row, :, 0] = layer.curve(x)-x
            if not layer.lut:
                continue
            lut = layer.lut
            n = lut.preset.size
            if lut.preset.dimension == 1:
                result[row+1, :n, :3] = lut.values
            else:
                for k in range(n):
                    y, col = divmod(k, self.width//n)
                    y, col = y*n+row+1, col*n
                    result[y:y+n, col:col+n, :3] = lut.values[k]
        return result.tobytes()

    def upload(self, state, batch):
        if not self.width or state.atlas_key == self.key:
            return 0
        source = self.data()
        part = QRhiTextureSubresourceUploadDescription(source)
        part.setSourceSize(state.objects["atlas"].pixelSize())
        batch.uploadTexture(state.objects["atlas"],
                            QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, 0, part)))
        state.atlas_key = self.key
        return len(source)
