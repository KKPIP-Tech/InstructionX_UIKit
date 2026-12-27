# -*- coding: utf-8 -*-
"""带跨度的 NV12 帧及软件回退。像素范围和矩阵由宿主指明。"""

from dataclasses import dataclass, field

from PySide6.QtGui import QImage


@dataclass(frozen=True, slots=True, eq=False)
class NV12:
    """8 位 4:2:0，两平面均从首行开始。按字节描述跨度，行尾填充不参与取样。"""

    width: int
    height: int
    y: bytes = field(repr=False)
    uv: bytes = field(repr=False)
    y_stride: int | None = None
    uv_stride: int | None = None
    limited: bool = True
    matrix: str = "bt709"

    def __post_init__(self):
        if any(type(n) is not int or n <= 0 or n % 2 for n in (self.width, self.height)):
            raise ValueError("NV12 宽高须为正偶数")
        if self.matrix not in ("bt601", "bt709", "bt2020"):
            raise ValueError("未知 YUV 矩阵")
        for name, rows in (("y", self.height), ("uv", self.height//2)):
            stride = getattr(self, name+"_stride")
            stride = self.width if stride is None else stride
            src = memoryview(getattr(self, name))
            if type(stride) is not int or stride < self.width or src.nbytes < stride*rows:
                raise ValueError("平面跨度或字节数不足")
            data = getattr(self, name)
            if type(data) is not bytes or len(data) != stride*rows:
                data = src.tobytes()[:stride*rows]
            object.__setattr__(self, name+"_stride", stride)
            object.__setattr__(self, name, data)

    def coefficients(self):
        kr, kb = {"bt601": (0.299, 0.114), "bt709": (0.2126, 0.0722),
                  "bt2020": (0.2627, 0.0593)}[self.matrix]
        kg = 1-kr-kb
        return 2*(1-kr), -2*kb*(1-kb)/kg, -2*kr*(1-kr)/kg, 2*(1-kb)

    def to_image(self):
        """仅用于无 GPU 的显式软件显示和数值对照，按块转换，避免整帧浮点副本。"""
        import numpy as np

        w, h = self.width, self.height
        out = QImage(w, h, QImage.Format_RGBA8888)
        pixels = np.frombuffer(out.bits(), np.uint8).reshape(h, w, 4)
        y = np.frombuffer(self.y, np.uint8).reshape(h, self.y_stride)
        uv = np.frombuffer(self.uv, np.uint8).reshape(h//2, self.uv_stride)
        r, gu, gv, b = self.coefficients()
        for i in range(0, h, 64):
            end = min(h, i+64)
            luma = y[i:end, :w].astype(np.float32)
            chroma = uv[i//2:end//2, :w].reshape(-1, w//2, 2).astype(np.float32)-128
            if self.limited:
                luma = (luma-16)*(255/219)
                chroma *= 255/224
            chroma = chroma.repeat(2, 0).repeat(2, 1)
            u, v = chroma[..., 0], chroma[..., 1]
            for channel, value in enumerate((luma+r*v, luma+gu*u+gv*v, luma+b*u)):
                pixels[i:end, :, channel] = np.clip(np.rint(value), 0, 255)
            pixels[i:end, :, 3] = 255
        return out
